# -*- coding: utf-8 -*-
"""Offline tests for OIDC/JWT verification, RBAC role mapping and harness auth wiring.

No network access: JWT tokens are signed locally with stdlib hmac (HS256) or
`cryptography` (RS256, skipped when the optional package is missing), and the
HTTP handler is exercised directly through a tiny fake request object.
"""
import base64
import hashlib
import hmac
import json
import time

import pytest

import gama_auth as ga
import gama_harness as g
import gama_rbac as rbac

ISSUER = "https://idp.example.test"
AUDIENCE = "gama-harness-test"
SECRET = "test-oidc-hs256-secret-not-real"


def _b64u(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def make_jwt(claims, secret=SECRET, header=None):
    """Build a compact JWT. `alg=none` gets a dummy signature so decode succeeds."""
    hdr = dict(header or {"alg": "HS256", "typ": "JWT"})
    h = _b64u(json.dumps(hdr, separators=(",", ":")).encode("utf-8"))
    p = _b64u(json.dumps(claims, separators=(",", ":")).encode("utf-8"))
    signing_input = (h + "." + p).encode("ascii")
    if str(hdr.get("alg") or "").lower() == "none":
        return h + "." + p + ".AAAA"
    sig = hmac.new(str(secret).encode("utf-8"), signing_input, hashlib.sha256).digest()
    return h + "." + p + "." + _b64u(sig)


def base_claims(**overrides):
    claims = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "exp": int(time.time()) + 3600,
        "sub": "user-1",
    }
    claims.update(overrides)
    return claims


def role_token(groups=None, roles=None, role=None, secret=SECRET, **overrides):
    claims = base_claims(**overrides)
    if groups is not None:
        claims["groups"] = groups
    if roles is not None:
        claims["roles"] = roles
    if role is not None:
        claims["role"] = role
    return make_jwt(claims, secret=secret)


def rbac_cfg(**overrides):
    cfg = {
        "issuer": ISSUER,
        "audience": AUDIENCE,
        "secret": SECRET,
        "default_role": "viewer",
        "leeway": 0.0,
    }
    cfg.update(overrides)
    return cfg


class FakeHandler:
    """Minimal HarnessHandler stand-in for calling `_auth_ok` without sockets."""

    def __init__(self, token="", path="/memory/list", method="GET", header="Authorization"):
        self.headers = {}
        if token:
            if header == "Authorization":
                self.headers["Authorization"] = "Bearer " + token
            else:
                self.headers["X-Token"] = token
        self.client_address = ("127.0.0.1", 12345)
        self.command = method
        self.path = path

    def _bearer_token(self):
        return g.HarnessHandler._bearer_token(self)

    def _loopback_host_ok(self):
        return True


@pytest.fixture
def oidc_env(monkeypatch, tmp_path):
    monkeypatch.setenv("GAMA_OIDC_ISSUER", ISSUER)
    monkeypatch.setenv("GAMA_OIDC_AUDIENCE", AUDIENCE)
    monkeypatch.setenv("GAMA_OIDC_SECRET", SECRET)
    monkeypatch.setenv("GAMA_REQUIRE_TOKEN_LOOPBACK", "1")
    monkeypatch.setenv("GAMA_AUTH_TOKENS", "1")
    monkeypatch.setenv("GAMA_AUTH_TOKENS_PATH", str(tmp_path / "tokens.json"))
    monkeypatch.delenv("GAMA_AUTH_TOKENS_FILE", raising=False)
    monkeypatch.delenv("GAMA_OIDC_HMAC_SECRET", raising=False)
    monkeypatch.delenv("GAMA_OIDC_JWKS_FILE", raising=False)
    monkeypatch.delenv("GAMA_OIDC_ROLE_CLAIM", raising=False)
    monkeypatch.delenv("GAMA_OIDC_ROLE_MAP", raising=False)
    monkeypatch.delenv("GAMA_OIDC_DEFAULT_ROLE", raising=False)
    monkeypatch.delenv("GAMA_OIDC_LEEWAY", raising=False)
    monkeypatch.delenv("GAMA_OWNER_TOKEN", raising=False)
    monkeypatch.setitem(g.CONFIG, "token", "static-master-token")
    monkeypatch.setitem(g.CONFIG, "token_old", "")
    return {"issuer": ISSUER, "audience": AUDIENCE, "secret": SECRET}


# ---------------------------------------------------------------------------
# gama_rbac: signature + claim verification
# ---------------------------------------------------------------------------

def test_verify_bearer_jwt_hs256_accepts_valid_and_maps_roles():
    tok = role_token(groups=["admins"], sub="alice")
    res = rbac.verify_bearer_jwt(tok, rbac_cfg())
    assert res["ok"] is True
    assert res["role"] == "admin"
    assert res["sub"] == "alice"
    assert res["alg"] == "HS256"
    assert set(res["scopes"]) == {"read", "chat", "write", "admin", "approvals"}
    assert res["claims"]["iss"] == ISSUER


@pytest.mark.parametrize("groups,expected", [
    (["admins"], "admin"),
    (["administrators"], "admin"),
    (["gama/admins"], "admin"),
    (["gama:superadmin"], "admin"),
    (["developers"], "developer"),
    (["engineers"], "developer"),
    (["approvers"], "approver"),
    (["reviewers"], "approver"),
    (["viewers"], "viewer"),
    (["read-only"], "viewer"),
    (["users"], "viewer"),
    (["no-such-group"], "viewer"),  # default_role=viewer
])
def test_role_mapping_groups_heuristics_and_default(groups, expected):
    res = rbac.verify_bearer_jwt(role_token(groups=groups), rbac_cfg())
    assert res["ok"] is True
    assert res["role"] == expected


def test_role_mapping_roles_claim_and_priority():
    # explicit `roles` claim is honoured
    res = rbac.verify_bearer_jwt(role_token(roles=["approver"]), rbac_cfg())
    assert res["ok"] is True and res["role"] == "approver"
    # single `role` string
    res = rbac.verify_bearer_jwt(role_token(role="owner"), rbac_cfg())
    assert res["ok"] is True and res["role"] == "admin"
    # highest role wins
    res = rbac.verify_bearer_jwt(role_token(groups=["viewers", "approvers", "developers"]), rbac_cfg())
    assert res["ok"] is True and res["role"] == "developer"
    res = rbac.verify_bearer_jwt(role_token(groups=["developers", "admins"]), rbac_cfg())
    assert res["ok"] is True and res["role"] == "admin"


def test_role_map_override_and_formats():
    cfg = rbac_cfg(role_map={"eng": "developer", "admins": "viewer"})
    res = rbac.verify_bearer_jwt(role_token(groups=["eng"]), cfg)
    assert res["ok"] is True and res["role"] == "developer"
    # role_map takes precedence over the built-in heuristic for that group
    res = rbac.verify_bearer_jwt(role_token(groups=["admins"]), cfg)
    assert res["ok"] is True and res["role"] == "viewer"
    # env parsing: comma and JSON formats
    assert rbac._parse_role_map("eng:developer,bosses:admin") == {"eng": "developer", "bosses": "admin"}
    assert rbac._parse_role_map('{"eng":"developer"}') == {"eng": "developer"}
    assert rbac._parse_role_map("eng:not-a-role") is None


def test_custom_role_claim_ignores_default_claims():
    cfg = rbac_cfg(role_claim="department")
    # roles=admin is ignored because the configured role claim is `department`
    res = rbac.verify_bearer_jwt(role_token(roles=["admin"]), cfg)
    assert res["ok"] is True and res["role"] == "viewer"
    res = rbac.verify_bearer_jwt(
        role_token(roles=["admin"], department=["gama-developers"]), cfg)
    assert res["ok"] is True and res["role"] == "developer"


def test_empty_default_role_rejects_unmapped_token():
    cfg = rbac_cfg(default_role="")
    res = rbac.verify_bearer_jwt(role_token(), cfg)
    assert res == {"ok": False, "err": "no role mapped"}
    # configured default_role is honoured when no group matches
    res = rbac.verify_bearer_jwt(role_token(), rbac_cfg(default_role="approver"))
    assert res["ok"] is True and res["role"] == "approver"


def test_alg_none_unsupported_and_bad_signature_fail_closed():
    claims = base_claims(groups=["admins"])
    for tok in (
        make_jwt(claims, header={"alg": "none"}),
        make_jwt(claims, header={"alg": "None"}),
        make_jwt(claims, header={"alg": "HS512"}),
        make_jwt(claims, header={"alg": "RS256"}),  # no jwks configured
        make_jwt(claims, secret="wrong-secret"),
        role_token(groups=["admins"], secret="wrong-secret"),
    ):
        res = rbac.verify_bearer_jwt(tok, rbac_cfg())
        assert res["ok"] is False, res
        assert SECRET not in json.dumps(res)
    # malformed tokens
    for tok in ("", "a.b", "a.b.c.d", "not-a-jwt", "...", "a.b."):
        res = rbac.verify_bearer_jwt(tok, rbac_cfg())
        assert res["ok"] is False, tok


def test_missing_secret_fails_closed():
    tok = role_token(groups=["admins"])
    for cfg in (
        rbac_cfg(secret=""),
        rbac_cfg(secret="", hmac_secret=""),
        {"issuer": ISSUER, "audience": AUDIENCE, "default_role": "viewer"},
    ):
        res = rbac.verify_bearer_jwt(tok, cfg)
        assert res["ok"] is False
        assert res["err"] == "hmac secret not configured"


def test_exp_nbf_and_leeway():
    now = 1_000_000
    tok = make_jwt({"iss": ISSUER, "aud": AUDIENCE, "exp": now + 100, "groups": ["viewer"]})
    cfg = rbac_cfg()
    assert rbac.verify_bearer_jwt(tok, cfg, now=now)["ok"] is True
    assert rbac.verify_bearer_jwt(tok, cfg, now=now + 100)["ok"] is True
    assert rbac.verify_bearer_jwt(tok, cfg, now=now + 101) == {"ok": False, "err": "token expired"}
    assert rbac.verify_bearer_jwt(tok, rbac_cfg(leeway=10), now=now + 105)["ok"] is True
    assert rbac.verify_bearer_jwt(tok, rbac_cfg(leeway=10), now=now + 111)["ok"] is False

    nbf_tok = make_jwt({"iss": ISSUER, "aud": AUDIENCE, "exp": now + 100,
                        "nbf": now + 50, "groups": ["viewer"]})
    assert rbac.verify_bearer_jwt(nbf_tok, cfg, now=now) == {"ok": False, "err": "not yet valid"}
    assert rbac.verify_bearer_jwt(nbf_tok, cfg, now=now + 50)["ok"] is True
    assert rbac.verify_bearer_jwt(nbf_tok, rbac_cfg(leeway=10), now=now + 45)["ok"] is True

    for bad in (
        {"iss": ISSUER, "aud": AUDIENCE, "groups": ["viewer"]},  # missing exp
        {"iss": ISSUER, "aud": AUDIENCE, "exp": "soon", "groups": ["viewer"]},
        {"iss": ISSUER, "aud": AUDIENCE, "exp": float("inf"), "groups": ["viewer"]},
        {"iss": ISSUER, "aud": AUDIENCE, "exp": "nan", "groups": ["viewer"]},
        {"iss": ISSUER, "aud": AUDIENCE, "exp": now + 100, "nbf": "later", "groups": ["viewer"]},
        {"iss": ISSUER, "aud": AUDIENCE, "exp": now + 100, "nbf": float("inf"), "groups": ["viewer"]},
    ):
        res = rbac.verify_bearer_jwt(make_jwt(bad), cfg, now=now)
        assert res["ok"] is False, bad


def test_issuer_and_audience_fail_closed():
    tok = role_token(groups=["admin"])
    cfg = rbac_cfg()
    assert rbac.verify_bearer_jwt(role_token(groups=["admin"], iss="https://evil.test"), cfg) == {
        "ok": False, "err": "bad issuer"}
    assert rbac.verify_bearer_jwt(role_token(groups=["admin"], iss=None), cfg)["ok"] is False
    assert rbac.verify_bearer_jwt(tok, rbac_cfg(issuer="")) == {"ok": False, "err": "issuer not configured"}
    assert rbac.verify_bearer_jwt(role_token(groups=["admin"], aud="other"), cfg) == {
        "ok": False, "err": "bad audience"}
    assert rbac.verify_bearer_jwt(role_token(groups=["admin"], aud=None), cfg)["ok"] is False
    assert rbac.verify_bearer_jwt(tok, rbac_cfg(audience="")) == {
        "ok": False, "err": "audience not configured"}
    assert rbac.verify_bearer_jwt(role_token(groups=["admin"], aud=["other", AUDIENCE]), cfg)["ok"] is True
    assert rbac.verify_bearer_jwt(tok, rbac_cfg(audience=[AUDIENCE, "second"]))["ok"] is True


def test_config_from_env_and_hs256_secret_precedence(monkeypatch):
    monkeypatch.setenv("GAMA_OIDC_ISSUER", ISSUR := ISSUER)
    monkeypatch.setenv("GAMA_OIDC_AUDIENCE", AUDIENCE)
    monkeypatch.setenv("GAMA_OIDC_SECRET", "fallback-secret")
    monkeypatch.setenv("GAMA_OIDC_HMAC_SECRET", "primary-secret")
    monkeypatch.setenv("GAMA_OIDC_ROLE_MAP", "eng:developer,bosses:admin")
    monkeypatch.setenv("GAMA_OIDC_LEEWAY", "9999")
    monkeypatch.setenv("GAMA_OIDC_DEFAULT_ROLE", "")
    cfg = rbac.config_from_env()
    assert cfg["issuer"] == ISSUR and cfg["audience"] == AUDIENCE
    assert cfg["hmac_secret"] == "primary-secret" and cfg["secret"] == "fallback-secret"
    assert cfg["role_map"] == {"eng": "developer", "bosses": "admin"}
    assert cfg["leeway"] == 300.0
    assert cfg["default_role"] == ""

    ok_tok = role_token(groups=["eng"], secret="primary-secret")
    assert rbac.verify_bearer_jwt(ok_tok)["ok"] is True
    # the fallback GAMA_OIDC_SECRET is NOT used when HMAC_SECRET is configured
    assert rbac.verify_bearer_jwt(role_token(groups=["eng"], secret="fallback-secret"))["ok"] is False
    # empty default role rejects tokens without a mapped group
    assert rbac.verify_bearer_jwt(role_token(secret="primary-secret"))["ok"] is False


def test_rs256_jwks_and_pem_when_cryptography_available(tmp_path):
    pytest.importorskip("cryptography")
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding, rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    numbers = key.public_key().public_numbers()
    n = _b64u(numbers.n.to_bytes((numbers.n.bit_length() + 7) // 8, "big"))
    e = _b64u(numbers.e.to_bytes((numbers.e.bit_length() + 7) // 8, "big"))
    jwks_path = tmp_path / "jwks.json"
    jwks_path.write_text(json.dumps({"keys": [
        {"kty": "RSA", "kid": "k1", "use": "sig", "alg": "RS256", "n": n, "e": e},
    ]}), encoding="utf-8")
    pem_path = tmp_path / "pub.pem"
    pem_path.write_bytes(key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))

    def rs_jwt(claims, signer=key, kid="k1"):
        hdr = {"alg": "RS256", "typ": "JWT"}
        if kid is not None:
            hdr["kid"] = kid
        h = _b64u(json.dumps(hdr, separators=(",", ":")).encode())
        p = _b64u(json.dumps(claims, separators=(",", ":")).encode())
        sig = signer.sign((h + "." + p).encode("ascii"), padding.PKCS1v15(), hashes.SHA256())
        return h + "." + p + "." + _b64u(sig)

    cfg = {"issuer": ISSUER, "audience": AUDIENCE, "jwks_file": str(jwks_path),
           "default_role": "viewer"}
    res = rbac.verify_bearer_jwt(rs_jwt(base_claims(groups=["admins"])), cfg)
    assert res["ok"] is True and res["role"] == "admin" and res["alg"] == "RS256"
    # wrong signer -> bad signature
    assert rbac.verify_bearer_jwt(rs_jwt(base_claims(groups=["admins"]), signer=other), cfg)["ok"] is False
    # unknown kid -> rejected
    assert rbac.verify_bearer_jwt(rs_jwt(base_claims(groups=["admins"]), kid="unknown"), cfg) == {
        "ok": False, "err": "bad kid"}
    # PEM public key works as a local JWKS source
    res = rbac.verify_bearer_jwt(rs_jwt(base_claims(groups=["viewer"]), kid=None),
                                 dict(cfg, jwks_file=str(pem_path)))
    assert res["ok"] is True and res["role"] == "viewer"
    # missing JWKS file fails closed
    assert rbac.verify_bearer_jwt(rs_jwt(base_claims(groups=["admins"])),
                                  dict(cfg, jwks_file=str(tmp_path / "missing.json"))) == {
        "ok": False, "err": "jwks file missing"}


# ---------------------------------------------------------------------------
# harness helpers: _oidc_token_ok, _route_scope, _token_admin_ok, sessions
# ---------------------------------------------------------------------------

def test_oidc_token_ok_requires_env_and_maps_scopes(monkeypatch):
    tok = role_token(groups=["admins"])
    # OIDC disabled in env -> fail closed even for a well-formed token
    for var in ("GAMA_OIDC_ISSUER", "GAMA_OIDC_AUDIENCE"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.delenv("GAMA_OIDC_SECRET", raising=False)
    assert g._oidc_token_ok(tok, "read") is False

    monkeypatch.setenv("GAMA_OIDC_ISSUER", ISSUER)
    monkeypatch.setenv("GAMA_OIDC_AUDIENCE", AUDIENCE)
    monkeypatch.setenv("GAMA_OIDC_SECRET", SECRET)
    assert g._oidc_token_ok(tok, "read") is True
    assert g._oidc_token_ok(tok, "admin") is True
    assert g._oidc_token_ok(role_token(groups=["developers"]), "write") is True
    assert g._oidc_token_ok(role_token(groups=["developers"]), "admin") is False
    assert g._oidc_token_ok(role_token(groups=["approvers"]), "approvals") is True
    assert g._oidc_token_ok(role_token(groups=["approvers"]), "write") is False
    assert g._oidc_token_ok(role_token(groups=["viewers"]), "read") is True
    assert g._oidc_token_ok(role_token(groups=["viewers"]), "write") is False
    assert g._oidc_token_ok(role_token(groups=["viewers"]), "chat") is True
    # expired / wrong signature / wrong issuer / alg=none
    now = int(time.time())
    assert g._oidc_token_ok(role_token(groups=["admins"], exp=now - 60), "read") is False
    assert g._oidc_token_ok(role_token(groups=["admins"], secret="wrong"), "read") is False
    assert g._oidc_token_ok(role_token(groups=["admins"], iss="https://evil.example"), "read") is False
    assert g._oidc_token_ok(make_jwt(base_claims(groups=["admins"]), header={"alg": "none"}), "read") is False


def test_route_scope_mapping():
    assert g._route_scope("/memory/list", "GET") == "read"
    assert g._route_scope("/chat", "POST") == "chat"
    assert g._route_scope("/chat_stream", "POST") == "chat"
    assert g._route_scope("/v1/chat/completions", "POST") == "chat"
    assert g._route_scope("/btw", "POST") == "chat"
    assert g._route_scope("/stream/ticket", "POST") == "chat"
    assert g._route_scope("/job", "POST") == "write"
    assert g._route_scope("/session/rename", "POST") == "write"
    assert g._route_scope("/approve", "POST") == "approvals"
    assert g._route_scope("/approve_edit", "POST") == "approvals"
    assert g._route_scope("/pending_edits", "POST") == "approvals"
    assert g._route_scope("/stats", "GET") == "admin"
    assert g._route_scope("/metrics", "GET") == "admin"
    assert g._route_scope("/admin/panel", "GET") == "admin"
    assert g._route_scope("/admin/system", "POST") == "admin"
    assert g._route_scope("/fleet/grid", "GET") == "admin"
    assert g._route_scope("/admin/system", "POST") == "admin"


def test_auth_ok_multi_token_oidc_scoped_routes(oidc_env):
    admin = role_token(groups=["admins"])
    dev = role_token(groups=["developers"])
    approver = role_token(groups=["approvers"])
    viewer = role_token(groups=["viewers"])

    cases = [
        (admin, "/stats", "GET", True),
        (admin, "/job", "POST", True),
        (admin, "/approve", "POST", True),
        (admin, "/memory/list", "GET", True),
        (dev, "/memory/list", "GET", True),
        (dev, "/chat", "POST", True),
        (dev, "/chat_stream", "POST", True),
        (dev, "/v1/chat/completions", "POST", True),
        (dev, "/btw", "POST", True),
        (dev, "/job", "POST", True),
        (dev, "/approve", "POST", False),
        (dev, "/stats", "GET", False),
        (dev, "/admin/system", "POST", False),
        (approver, "/memory/list", "GET", True),
        (approver, "/chat", "POST", True),
        (approver, "/approve", "POST", True),
        (approver, "/pending_edits", "POST", True),
        (approver, "/job", "POST", False),
        (approver, "/stats", "GET", False),
        (viewer, "/memory/list", "GET", True),
        (viewer, "/chat", "POST", True),
        (viewer, "/chat_stream", "POST", True),
        (viewer, "/v1/chat/completions", "POST", True),
        (viewer, "/job", "POST", False),
        (viewer, "/approve", "POST", False),
        (viewer, "/stats", "GET", False),
    ]
    for tok, path, method, expected in cases:
        h = FakeHandler(tok, path, method)
        assert g.HarnessHandler._auth_ok(h) is expected, (path, method, expected)

    # Authorization: Bearer and X-Token are both accepted
    assert g.HarnessHandler._auth_ok(FakeHandler(admin, "/memory/list", "GET", "Authorization")) is True
    assert g.HarnessHandler._auth_ok(FakeHandler(admin, "/memory/list", "GET", "X-Token")) is True


def test_auth_ok_multi_token_rejects_bad_jwts(oidc_env):
    now = int(time.time())
    bad_tokens = [
        "",
        "not-a-token",
        make_jwt(base_claims(groups=["admins"]), secret="wrong"),
        role_token(groups=["admins"], exp=now - 60),
        role_token(groups=["admins"], iss="https://evil.example"),
        role_token(groups=["admins"], aud="wrong-aud"),
        make_jwt(base_claims(groups=["admins"]), header={"alg": "none"}),
        make_jwt({k: v for k, v in base_claims(groups=["admins"]).items() if k != "exp"}),
    ]
    for tok in bad_tokens:
        h = FakeHandler(tok, "/memory/list", "GET")
        assert g.HarnessHandler._auth_ok(h) is False, tok


def test_auth_ok_oidc_works_without_multi_token_flag(oidc_env, monkeypatch):
    # Single-token deployment: GAMA_AUTH_TOKENS unset, static CONFIG token still works.
    monkeypatch.delenv("GAMA_AUTH_TOKENS", raising=False)
    viewer = role_token(groups=["viewers"])
    dev = role_token(groups=["developers"])
    admin = role_token(groups=["admins"])

    assert g.HarnessHandler._auth_ok(FakeHandler("static-master-token", "/memory/list", "GET")) is True
    assert g.HarnessHandler._auth_ok(FakeHandler("wrong-static", "/memory/list", "GET")) is False
    assert g.HarnessHandler._auth_ok(FakeHandler(viewer, "/memory/list", "GET")) is True
    assert g.HarnessHandler._auth_ok(FakeHandler(dev, "/job", "POST")) is True
    assert g.HarnessHandler._auth_ok(FakeHandler(viewer, "/job", "POST")) is False
    assert g.HarnessHandler._auth_ok(FakeHandler(admin, "/stats", "GET")) is True
    assert g.HarnessHandler._auth_ok(FakeHandler(dev, "/stats", "GET")) is False

    # OIDC-only deployment (no static master token configured) still authenticates JWTs.
    monkeypatch.setitem(g.CONFIG, "token", "")
    assert g.HarnessHandler._auth_ok(FakeHandler(admin, "/memory/list", "GET")) is True
    assert g.HarnessHandler._auth_ok(FakeHandler(role_token(groups=["admins"], secret="bad"), "/memory/list", "GET")) is False
    assert g.HarnessHandler._auth_ok(FakeHandler("", "/memory/list", "GET")) is False

    # With OIDC env disabled, all JWTs are rejected and static token still works.
    monkeypatch.setitem(g.CONFIG, "token", "static-master-token")
    monkeypatch.delenv("GAMA_OIDC_ISSUER", raising=False)
    monkeypatch.delenv("GAMA_OIDC_AUDIENCE", raising=False)
    assert g.HarnessHandler._auth_ok(FakeHandler(admin, "/memory/list", "GET")) is False
    assert g.HarnessHandler._auth_ok(FakeHandler("static-master-token", "/memory/list", "GET")) is True


def test_oidc_admin_scope_cannot_be_claimed_without_config(oidc_env, monkeypatch):
    admin = role_token(groups=["admins"])
    dev = role_token(groups=["developers"])
    assert g._token_admin_ok(admin) is True
    assert g._token_admin_ok(dev) is False
    assert g._is_owner_token(admin) is True
    assert g._is_owner_token(dev) is False

    # Claims that look privileged but are not the configured role claim are ignored.
    monkeypatch.setenv("GAMA_OIDC_ROLE_CLAIM", "groups")
    forged = make_jwt(base_claims(roles=["admin"], role="owner", scope="admin",
                                  scopes=["admin"], groups=None))
    assert g._oidc_token_ok(forged, "admin") is False
    assert g._token_admin_ok(forged) is False
    assert g._is_owner_token(forged) is False

    # Without valid OIDC config (missing issuer) even a correctly signed admin JWT is inert.
    monkeypatch.delenv("GAMA_OIDC_ISSUER", raising=False)
    assert g._token_admin_ok(admin) is False
    assert g._is_owner_token(admin) is False
    assert g._oidc_token_ok(admin, "admin") is False


def test_session_owner_checks_apply_to_oidc_tokens(oidc_env, monkeypatch):
    monkeypatch.setenv("GAMA_SESS_ISOLATION", "1")
    monkeypatch.setattr(g, "SESS_OWNERS", {})
    sid = "sid-oidc-owner-test"
    owner = role_token(groups=["developers"], sub="alice")
    other_user = role_token(groups=["developers"], sub="bob")
    admin = role_token(groups=["admins"], sub="root")

    # owner hash transform stays the existing anchor (sha256 of "gama-sid|sid|token")
    assert g._sid_owner_hash("tok", "sid") == hashlib.sha256(b"gama-sid|sid|tok").hexdigest()
    g.SESS_OWNERS[sid] = {"h": g._sid_owner_hash(owner, sid), "ts": int(time.time())}

    assert g._sess_owner_ok(sid, owner) is True
    assert g._sess_owner_ok(sid, other_user) is False
    assert g._sess_guard(sid, owner) is True
    assert g._sess_guard(sid, other_user) is False
    assert g._sess_guard(sid, admin) is True  # admin role bypasses session isolation
    assert g._sess_can_access(sid, owner, False) is True
    assert g._sess_can_access(sid, other_user, False) is False
    assert g._sess_can_access(sid, admin, False) is True

    # no owner record and non-loopback -> fail closed
    g.SESS_OWNERS.pop(sid, None)
    assert g._sess_can_access(sid, owner, False) is False
    assert g._sess_can_access(sid, owner, True) is True


def test_oidc_token_accepted_through_actual_handler_http(oidc_env, monkeypatch):
    """Representative end-to-end HTTP request via the real HarnessHandler (loopback only)."""
    import threading
    import urllib.error
    import urllib.request
    from http.server import ThreadingHTTPServer

    monkeypatch.setenv("GAMA_PROFILE", "external")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), g.HarnessHandler)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        url = "http://127.0.0.1:%d/memory/list" % port

        def call(tok):
            req = urllib.request.Request(url, headers={"Authorization": "Bearer " + tok})
            try:
                with urllib.request.urlopen(req, timeout=10) as resp:
                    return resp.status
            except urllib.error.HTTPError as exc:
                return exc.code

        assert call(role_token(groups=["viewers"])) == 200
        assert call(role_token(groups=["viewers"], secret="bad")) == 401
        assert call(role_token(groups=["viewers"], exp=int(time.time()) - 60)) == 401
    finally:
        srv.shutdown()
        srv.server_close()
        th.join(timeout=3)
