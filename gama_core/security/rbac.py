#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_rbac — RBAC role mapping + OIDC/JWT bearer bridge za GAMA.

Minimalan, praktičan sloj (stdlib-first):
  - role -> scope-ovi dolaze iz gama_auth (viewer/developer/approver/admin),
  - verify_bearer_jwt(token, config) verifikuje HS256 (stdlib hmac) ili
    RS256 (opciono, ako je `cryptography` instaliran) i tek POSLIJE
    verifikovane signature provjerava exp/nbf/iss/aud claim-ove,
  - claims `groups`/`roles` (ili GAMA_OIDC_ROLE_CLAIM) mapiraju se na GAMU rolu.

NEMA mrežnih poziva: RS256 ključevi se čitaju iz lokalnog JWKS fajla
(GAMA_OIDC_JWKS_FILE). Nikad se ne prihvata nepotpisan ili neprovjeren token
(alg=none i nepodržani algoritmi se odbijaju). Tajne se ne vraćaju u greškama.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import math
import os
import time

from gama_auth import (  # noqa: F401 (re-export: jedan ulaz za role/scope-ove)
    KNOWN_SCOPES,
    ROLE_ALIASES,
    ROLE_SCOPES,
    normalize_role,
    role_scopes,
)

ENV_ISSUER = "GAMA_OIDC_ISSUER"
ENV_AUDIENCE = "GAMA_OIDC_AUDIENCE"
ENV_SECRET = "GAMA_OIDC_SECRET"
ENV_JWKS_FILE = "GAMA_OIDC_JWKS_FILE"
ENV_HMAC_SECRET = "GAMA_OIDC_HMAC_SECRET"
ENV_ROLE_CLAIM = "GAMA_OIDC_ROLE_CLAIM"
ENV_ROLE_MAP = "GAMA_OIDC_ROLE_MAP"
ENV_DEFAULT_ROLE = "GAMA_OIDC_DEFAULT_ROLE"
ENV_LEEWAY = "GAMA_OIDC_LEEWAY"

# Podržani JWT algovi; "none" i sve ostalo -> odbij (fail-closed).
ALLOWED_ALGS = ("HS256", "RS256")

# Deterministički prioritet kad claims daju više rola (npr. i developer i admin).
ROLE_PRIORITY = ("admin", "developer", "approver", "viewer")

# Heuristika za česte nazive grupa/rola iz IdP-a (može se preklopiti role_map-om).
_DEFAULT_GROUP_ROLES = {
    "admin": {
        "admin", "admins", "administrator", "administrators", "owner", "owners",
        "superadmin", "superuser", "gama-admin", "gama-admins",
    },
    "developer": {
        "developer", "developers", "dev", "devs", "engineer", "engineers",
        "write", "writer", "writers", "editor", "editors", "gama-developer",
        "gama-developers",
    },
    "approver": {
        "approver", "approvers", "approval", "approvals", "reviewer",
        "reviewers", "gama-approver", "gama-approvers",
    },
    "viewer": {
        "viewer", "viewers", "read", "reader", "readers", "readonly",
        "read-only", "user", "users", "member", "members", "guest", "guests",
        "gama-viewer", "gama-viewers",
    },
}

_SUFFIX_ROLES = (
    ("-administrator", "admin"), ("-administrators", "admin"),
    ("-admin", "admin"), ("-admins", "admin"),
    ("-developer", "developer"), ("-developers", "developer"),
    ("-dev", "developer"), ("-devs", "developer"), ("-write", "developer"),
    ("-approver", "approver"), ("-approvers", "approver"),
    ("-approval", "approver"), ("-approvals", "approver"),
    ("-viewer", "viewer"), ("-viewers", "viewer"),
    ("-read", "viewer"), ("-reader", "viewer"),
)


def _parse_role_map(raw):
    """GAMA_OIDC_ROLE_MAP -> dict(group_lower -> kanonska rola) ili None.

    Prihvata JSON objekat ({"grupa":"admin"}) ili comma listu "grupa:admin,dev2:developer".
    Nepoznate role se ignorišu (fail-closed za to mapiranje).
    """
    if not raw:
        return None
    if isinstance(raw, dict):
        items = raw.items()
    else:
        txt = str(raw).strip()
        if not txt:
            return None
        parsed = None
        if txt.startswith("{"):
            try:
                parsed = json.loads(txt)
            except Exception:
                parsed = None
        if isinstance(parsed, dict):
            items = parsed.items()
        else:
            items = []
            for pair in txt.split(","):
                if ":" in pair:
                    k, v = pair.split(":", 1)
                    items.append((k, v))
    out = {}
    for k, v in items:
        g = str(k or "").strip().lower()
        r = normalize_role(v)
        if g and r:
            out[g] = r
    return out or None


def config_from_env(env=None):
    """Sastavi OIDC config iz env varijabli (bez mreže, bez čitanja fajla)."""
    e = os.environ if env is None else env
    cfg = {
        "issuer": str(e.get(ENV_ISSUER) or "").strip(),
        "audience": str(e.get(ENV_AUDIENCE) or "").strip(),
        "secret": str(e.get(ENV_SECRET) or ""),
        "hmac_secret": str(e.get(ENV_HMAC_SECRET) or ""),
        "jwks_file": str(e.get(ENV_JWKS_FILE) or "").strip(),
        "role_claim": str(e.get(ENV_ROLE_CLAIM) or "").strip(),
        "default_role": str(e.get(ENV_DEFAULT_ROLE) if e.get(ENV_DEFAULT_ROLE) is not None else "viewer").strip(),
        "leeway": 0.0,
    }
    try:
        cfg["leeway"] = max(0.0, min(300.0, float(e.get(ENV_LEEWAY) or 0.0)))
    except (TypeError, ValueError):
        cfg["leeway"] = 0.0
    rmap = _parse_role_map(e.get(ENV_ROLE_MAP))
    if rmap:
        cfg["role_map"] = rmap
    return cfg


def _b64url_decode(seg):
    """Strogi base64url decode (baca ValueError na neispravan unos)."""
    if not isinstance(seg, str) or not seg:
        raise ValueError("bad b64")
    try:
        raw = seg.encode("ascii")
        return base64.b64decode(raw + b"=" * (-len(raw) % 4), altchars=b"-_", validate=True)
    except Exception:
        raise ValueError("bad b64")


def _heuristic_role(name):
    """Mapiraj naziv grupe/role na GAMU rolu po ugrađenoj heuristiki."""
    s = str(name or "").strip().lower()
    if not s:
        return None
    # namespace prefiks (npr. "gama/admins" ili "gama:admin") -> zadnji segment
    for sep in ("/", ":"):
        if sep in s:
            s = s.rsplit(sep, 1)[1].strip()
    if not s:
        return None
    for role in ROLE_PRIORITY:
        if s in _DEFAULT_GROUP_ROLES[role]:
            return role
    for suf, role in _SUFFIX_ROLES:
        if s.endswith(suf):
            return role
    return None


def role_for_groups(groups, role_map=None):
    """Vrati najvišu GAMU rolu za listu/string grupa ili None.

    role_map (opciono): dict grupa(lower) -> rola; ima prednost nad heuristikom.
    """
    if isinstance(groups, str):
        names = [p.strip() for p in groups.replace(",", " ").split() if p.strip()]
    elif isinstance(groups, (list, tuple, set)):
        names = [it.strip() for it in groups if isinstance(it, str) and it.strip()]
    else:
        names = []
    norm_map = {}
    if isinstance(role_map, dict):
        for k, v in role_map.items():
            rr = normalize_role(v)
            if rr and str(k).strip():
                norm_map[str(k).strip().lower()] = rr
    matched = set()
    for name in names:
        low = name.strip().lower()
        rr = norm_map.get(low)
        if rr is None:
            rr = _heuristic_role(low)
        if rr:
            matched.add(rr)
    for role in ROLE_PRIORITY:
        if role in matched:
            return role
    return None


def role_from_claims(claims, config=None):
    """Mapiraj claims (`roles`/`groups` ili role_claim) na GAMU rolu.

    Ako nijedna grupa/rola ne odgovara, vraća default_role (default "viewer";
    prazno u configu -> None = odbij). Nepoznata rola -> None.
    """
    if not isinstance(claims, dict):
        return None
    cfg = config if isinstance(config, dict) else {}
    role_claim = str(cfg.get("role_claim") or "").strip()
    claim_names = [role_claim] if role_claim else ["roles", "groups", "role"]
    values = []
    for cname in claim_names:
        v = claims.get(cname)
        if isinstance(v, str):
            values.append(v)
        elif isinstance(v, (list, tuple, set)):
            for it in v:
                if isinstance(it, str):
                    values.append(it)
    role = role_for_groups(values, cfg.get("role_map"))
    if role:
        return role
    if "default_role" in cfg:
        d = cfg.get("default_role")
        return normalize_role(d) if d else None
    return "viewer"


def _verify_hs256(signing_input, signature, secret):
    """HS256 verifikacija preko stdlib hmac.compare_digest."""
    if isinstance(secret, str):
        key = secret.encode("utf-8")
    elif isinstance(secret, (bytes, bytearray)):
        key = bytes(secret)
    else:
        key = b""
    if not key:
        return False, "hmac secret not configured"
    expected = hmac.new(key, signing_input, hashlib.sha256).digest()
    if len(signature) != len(expected) or not hmac.compare_digest(expected, signature):
        return False, "bad signature"
    return True, ""


def _load_jwks_keys(jwks_file):
    """Učitaj RSA javne ključeve iz lokalnog JWKS JSON-a ili PEM fajla."""
    # cryptography se uvozi tek ovdje da HS256 radi bez njega.
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    with open(jwks_file, encoding="utf-8") as fh:
        text = fh.read()
    if text.lstrip().startswith("-----BEGIN"):
        key = serialization.load_pem_public_key(text.encode("utf-8"))
        # PEM nema kid; jedan ključ važi bez obzira na kid iz headera.
        return [{"kid": None, "key": key, "pem": True}]
    data = json.loads(text)
    keys = data.get("keys") if isinstance(data, dict) else data
    if not isinstance(keys, list):
        raise ValueError("bad jwks")
    out = []
    for jwk in keys:
        if not isinstance(jwk, dict):
            continue
        if str(jwk.get("kty") or "").upper() != "RSA":
            continue
        if str(jwk.get("use") or "sig").lower() != "sig":
            continue
        jalg = jwk.get("alg")
        if jalg and str(jalg).upper() != "RS256":
            continue
        n_s, e_s = jwk.get("n"), jwk.get("e")
        if not isinstance(n_s, str) or not isinstance(e_s, str):
            continue
        n = int.from_bytes(_b64url_decode(n_s), "big")
        e = int.from_bytes(_b64url_decode(e_s), "big")
        if n <= 0 or e <= 0:
            continue
        pub = rsa.RSAPublicNumbers(e, n).public_key()
        out.append({"kid": jwk.get("kid"), "key": pub})
    return out


def _verify_rs256(signing_input, signature, header, jwks_file):
    """RS256 verifikacija (opciono; traži cryptography + lokalni JWKS/PEM)."""
    if not jwks_file:
        return False, "jwks not configured"
    try:
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import padding
    except Exception:
        return False, "rs256 unavailable"
    if not os.path.isfile(str(jwks_file)):
        return False, "jwks file missing"
    try:
        keys = _load_jwks_keys(str(jwks_file))
    except Exception:
        return False, "jwks invalid"
    if not keys:
        return False, "jwks empty"
    kid = header.get("kid")
    if kid is not None:
        candidates = [k for k in keys if k.get("kid") == kid or k.get("pem")]
        if not candidates:
            return False, "bad kid"
    else:
        candidates = keys
    for k in candidates:
        try:
            k["key"].verify(signature, signing_input, padding.PKCS1v15(), hashes.SHA256())
            return True, ""
        except Exception:
            # pogrešan ključ ili potpis -> probaj sljedeći kandidat
            continue
    return False, "bad signature"


def _decode_jwt(token):
    """Podijeli i dekodiraj JWT dijelove. Vraća (header, claims, sig, signing_input, err)."""
    if not isinstance(token, str):
        return None, None, None, None, "missing token"
    t = token.strip()
    if t.lower().startswith("bearer "):
        t = t[7:].strip()
    if not t:
        return None, None, None, None, "missing token"
    parts = t.split(".")
    if len(parts) != 3:
        return None, None, None, None, "malformed jwt"
    try:
        header = json.loads(_b64url_decode(parts[0]).decode("utf-8"))
        claims = json.loads(_b64url_decode(parts[1]).decode("utf-8"))
        sig = _b64url_decode(parts[2])
    except Exception:
        return None, None, None, None, "malformed jwt"
    if not isinstance(header, dict) or not isinstance(claims, dict):
        return None, None, None, None, "malformed jwt"
    signing_input = (parts[0] + "." + parts[1]).encode("ascii")
    return header, claims, sig, signing_input, None


def verify_bearer_jwt(token, config=None, now=None):
    """Verifikuj OIDC bearer JWT i mapiraj claims na GAMU rolu.

    config: dict sa ključevima issuer, audience, secret/hmac_secret, jwks_file,
            role_claim, role_map, default_role, leeway; None -> config_from_env().
    Vraća {ok: True, role, scopes, sub, alg, claims} ili {ok: False, err}.
    Redoslijed: (1) parsiranje, (2) verifikacija signature (HS256/RS256),
    (3) tek onda exp/nbf/iss/aud, (4) mapiranje role. Greške nikad ne sadrže
    tajnu, token ni potpis.
    """
    cfg = dict(config_from_env() if config is None else config)
    if not cfg.get("audience") and cfg.get("aud"):
        cfg["audience"] = cfg.get("aud")
    header, claims, sig, signing_input, err = _decode_jwt(token)
    if err:
        return {"ok": False, "err": err}
    alg = header.get("alg")
    if not isinstance(alg, str) or not alg.strip():
        return {"ok": False, "err": "missing alg"}
    if alg.lower() == "none" or alg not in ALLOWED_ALGS:
        return {"ok": False, "err": "unsupported alg"}
    if alg == "HS256":
        # HMAC_SECRET ima prednost; SECRET je fallback za jednostavne deployment-e.
        secret = cfg.get("hmac_secret") or cfg.get("secret")
        ok, verr = _verify_hs256(signing_input, sig, secret)
    else:
        ok, verr = _verify_rs256(signing_input, sig, header, str(cfg.get("jwks_file") or ""))
    if not ok:
        return {"ok": False, "err": verr}

    # Claim-ovi se provjeravaju SAMO poslije uspješne verifikacije signature.
    wall = time.time() if now is None else float(now)
    try:
        leeway = float(cfg.get("leeway") or 0.0)
        if not math.isfinite(leeway) or leeway < 0.0:
            leeway = 0.0
    except (TypeError, ValueError):
        leeway = 0.0
    if "exp" not in claims:
        return {"ok": False, "err": "missing exp"}
    try:
        exp = float(claims.get("exp"))
    except (TypeError, ValueError):
        return {"ok": False, "err": "bad exp"}
    if not math.isfinite(exp):
        return {"ok": False, "err": "bad exp"}
    if wall > exp + leeway:
        return {"ok": False, "err": "token expired"}
    if "nbf" in claims:
        try:
            nbf = float(claims.get("nbf"))
        except (TypeError, ValueError):
            return {"ok": False, "err": "bad nbf"}
        if not math.isfinite(nbf):
            return {"ok": False, "err": "bad nbf"}
        if wall + leeway < nbf:
            return {"ok": False, "err": "not yet valid"}

    exp_iss = str(cfg.get("issuer") or "").strip()
    if not exp_iss:
        return {"ok": False, "err": "issuer not configured"}
    iss = claims.get("iss")
    if not isinstance(iss, str) or iss != exp_iss:
        return {"ok": False, "err": "bad issuer"}

    exp_aud = cfg.get("audience")
    if isinstance(exp_aud, (list, tuple, set)):
        exp_aud_list = [str(a) for a in exp_aud if str(a)]
    elif exp_aud:
        exp_aud_list = [str(exp_aud)]
    else:
        exp_aud_list = []
    if not exp_aud_list:
        return {"ok": False, "err": "audience not configured"}
    aud = claims.get("aud")
    if isinstance(aud, str):
        aud_list = [aud]
    elif isinstance(aud, (list, tuple)):
        aud_list = [str(a) for a in aud]
    else:
        aud_list = []
    if not any(a in aud_list for a in exp_aud_list):
        return {"ok": False, "err": "bad audience"}

    role = role_from_claims(claims, cfg)
    if not role:
        return {"ok": False, "err": "no role mapped"}
    return {
        "ok": True,
        "role": role,
        "scopes": role_scopes(role),
        "sub": str(claims.get("sub") or ""),
        "alg": alg,
        "claims": claims,
    }
