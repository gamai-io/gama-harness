"""Offline characterization tests for gama_fs_ok.fs_ok and harness wrapper g._fs_ok."""
import os
import types

import gama_fs_ok as mod


class _Var:
    def __init__(self, v=""):
        self.v = v

    def get(self):
        return self.v


def _ns(tmp_path, **over):
    real = os.path.realpath(str(tmp_path))
    work = os.path.join(real, "work")
    data = os.path.join(real, "data")
    root = os.path.join(real, "root")
    for d in (work, data, root):
        os.makedirs(d, exist_ok=True)
    flags = {"no_limit": False, "super": False, "tenant": False, "desktop": False,
             "owner": False, "external": False, "token_admin": False, "sess_ok": False}
    flags.update(over.pop("flags", {}))
    calls = {"sess": []}

    def sess_can(sid, tok, write=False):
        calls["sess"].append((sid, tok, write))
        return flags["sess_ok"]

    ns = types.SimpleNamespace(
        DATA_DIR=data, WORKDIR=work,
        _CUR_SID_V=_Var("sid1"), _CUR_TOKEN_V=_Var("tok1"),
        _FS_DENY=[], _FS_DENY_ABS=[], _FS_ROOTS=[root],
        _external_profile=lambda: flags["external"],
        _fs_deny_name=lambda p: os.path.basename(str(p)).startswith(".env") or "secret" in str(p),
        _no_limit=lambda: flags["no_limit"],
        _nt_real=lambda p: os.path.realpath(p) if p else "",
        _owner_active=lambda: flags["owner"],
        _product_desktop=lambda: flags["desktop"],
        _sess_can_access=sess_can,
        _superadmin=lambda sid: flags["super"],
        _tenant_fs_enabled=lambda: flags["tenant"],
        _tenant_fs_roots=lambda: list(flags.get("troots", [])),
        _token_admin_ok=lambda t: flags["token_admin"],
        os=os,
    )
    for k, v in over.items():
        setattr(ns, k, v)
    ns.flags, ns.calls = flags, calls
    ns.root, ns.work, ns.data = root, work, data
    return ns


def test_empty_and_none(tmp_path):
    ns = _ns(tmp_path)
    assert mod.fs_ok(ns, "") is None
    assert mod.fs_ok(ns, None) is None


def test_allowed_root(tmp_path):
    ns = _ns(tmp_path)
    p = os.path.join(ns.root, "a", "b.txt")
    assert mod.fs_ok(ns, p) == p
    assert mod.fs_ok(ns, ns.root) == ns.root


def test_outside_root_denied(tmp_path):
    ns = _ns(tmp_path)
    assert mod.fs_ok(ns, os.path.join(str(tmp_path), "elsewhere.txt")) is None
    # prefix sibling must not match
    sib = ns.root + "x"
    os.makedirs(sib, exist_ok=True)
    assert mod.fs_ok(ns, os.path.join(sib, "f")) is None


def test_traversal_resolved(tmp_path):
    ns = _ns(tmp_path)
    p = os.path.join(ns.root, "..", "outside.txt")
    assert mod.fs_ok(ns, p) is None
    p2 = os.path.join(ns.root, "sub", "..", "ok.txt")
    assert mod.fs_ok(ns, p2) == os.path.join(ns.root, "ok.txt")


def test_symlink_escape_denied(tmp_path):
    ns = _ns(tmp_path)
    outside = os.path.join(str(tmp_path), "outside")
    os.makedirs(outside)
    link = os.path.join(ns.root, "lnk")
    os.symlink(outside, link)
    assert mod.fs_ok(ns, os.path.join(link, "f.txt")) is None


def test_symlink_inside_root_ok(tmp_path):
    ns = _ns(tmp_path)
    tgt = os.path.join(ns.root, "real")
    os.makedirs(tgt)
    link = os.path.join(ns.root, "lnk")
    os.symlink(tgt, link)
    assert mod.fs_ok(ns, os.path.join(link, "f")) == os.path.join(tgt, "f")


def test_deny_abs(tmp_path):
    ns = _ns(tmp_path)
    d = os.path.join(ns.root, "vault")
    ns._FS_DENY_ABS = [d]
    assert mod.fs_ok(ns, d) is None
    assert mod.fs_ok(ns, os.path.join(d, "x")) is None
    assert mod.fs_ok(ns, os.path.join(ns.root, "vault2", "x")) is not None


def test_deny_abs_applies_to_superadmin_and_owner(tmp_path):
    ns = _ns(tmp_path, flags={"super": True, "owner": True, "no_limit": True})
    d = os.path.join(ns.root, "vault")
    ns._FS_DENY_ABS = [d]
    assert mod.fs_ok(ns, os.path.join(d, "x")) is None


def test_tmp_opencode_denied(tmp_path):
    ns = _ns(tmp_path, flags={"super": True})
    assert mod.fs_ok(ns, "/tmp/opencode/x") is None


def test_deny_name(tmp_path):
    ns = _ns(tmp_path)
    assert mod.fs_ok(ns, os.path.join(ns.root, ".env")) is None
    assert mod.fs_ok(ns, os.path.join(ns.root, "my_secret.txt")) is None


def test_deny_name_py_in_workdir_for_superadmin(tmp_path):
    ns = _ns(tmp_path, flags={"super": True})
    py = os.path.join(ns.work, "secret_mod.py")
    assert mod.fs_ok(ns, py) == py
    assert mod.fs_ok(ns, os.path.join(ns.work, "secret.txt")) is None


def test_deny_name_exception_ignored(tmp_path):
    def boom(p):
        raise RuntimeError("x")
    ns = _ns(tmp_path, _fs_deny_name=boom)
    # first try swallowed; later check (not in try) raises
    try:
        mod.fs_ok(ns, os.path.join(ns.root, "a"))
    except RuntimeError:
        pass
    else:
        raise AssertionError("expected RuntimeError from later _fs_deny_name")


def test_fs_deny_prefix(tmp_path):
    ns = _ns(tmp_path)
    d = os.path.join(ns.root, "blocked")
    ns._FS_DENY = [d]
    assert mod.fs_ok(ns, d) is None
    assert mod.fs_ok(ns, os.path.join(d, "f")) is None
    assert mod.fs_ok(ns, os.path.join(ns.root, "blockedx")) is not None


def test_create_makes_parent(tmp_path):
    ns = _ns(tmp_path)
    p = os.path.join(ns.root, "n1", "n2", "f.txt")
    assert mod.fs_ok(ns, p) == p
    assert not os.path.exists(os.path.dirname(p))
    assert mod.fs_ok(ns, p, create=True) == p
    assert os.path.isdir(os.path.dirname(p))
    assert not os.path.exists(p)


def test_create_denied_does_not_make_dirs(tmp_path):
    ns = _ns(tmp_path)
    p = os.path.join(str(tmp_path), "nope", "f")
    assert mod.fs_ok(ns, p, create=True) is None
    assert not os.path.exists(os.path.dirname(p))


def test_create_makedirs_error_swallowed(tmp_path, monkeypatch):
    ns = _ns(tmp_path)
    fake_os = types.SimpleNamespace(**{k: getattr(os, k) for k in ("environ", "sep")})
    fake_os.path = os.path
    fake_os.makedirs = lambda *a, **k: (_ for _ in ()).throw(OSError("ro"))
    ns.os = fake_os
    p = os.path.join(ns.root, "d", "f")
    assert mod.fs_ok(ns, p, create=True) == p


def test_superadmin_full_access(tmp_path):
    ns = _ns(tmp_path, flags={"super": True})
    p = os.path.join(str(tmp_path), "anywhere", "f.txt")
    assert mod.fs_ok(ns, p) == p
    assert mod.fs_ok(ns, p, create=True) == p
    assert os.path.isdir(os.path.dirname(p))


def test_no_limit_full_access(tmp_path):
    ns = _ns(tmp_path, flags={"no_limit": True})
    p = os.path.join(str(tmp_path), "free.txt")
    assert mod.fs_ok(ns, p) == p


def test_superadmin_blocked_in_tenant_mode(tmp_path):
    ns = _ns(tmp_path, flags={"super": True, "tenant": True})
    p = os.path.join(str(tmp_path), "anywhere.txt")
    assert mod.fs_ok(ns, p) is None


def test_superadmin_check_exception_falls_through(tmp_path):
    def boom():
        raise RuntimeError("x")
    ns = _ns(tmp_path, _no_limit=boom)
    assert mod.fs_ok(ns, os.path.join(ns.root, "a")) == os.path.join(ns.root, "a")
    assert mod.fs_ok(ns, os.path.join(str(tmp_path), "out")) is None


def test_tenant_roots(tmp_path):
    ns = _ns(tmp_path, flags={"tenant": True})
    troot = os.path.join(str(tmp_path), "tenant")
    os.makedirs(troot)
    ns.flags["troots"] = [troot]
    # inside tenant root but not in _FS_ROOTS -> denied by final allowlist
    assert mod.fs_ok(ns, os.path.join(troot, "f")) is None
    # outside tenant roots -> denied even though in FS_ROOTS
    assert mod.fs_ok(ns, os.path.join(ns.root, "f")) is None
    # in both
    ns._FS_ROOTS = [ns.root, troot]
    assert mod.fs_ok(ns, os.path.join(troot, "f")) == os.path.join(troot, "f")


def test_external_profile_adds_tenant_roots(tmp_path):
    ns = _ns(tmp_path, flags={"external": True})
    troot = os.path.join(str(tmp_path), "ext")
    os.makedirs(troot)
    ns.flags["troots"] = [troot]
    assert mod.fs_ok(ns, os.path.join(troot, "f")) == os.path.join(troot, "f")
    ns.flags["external"] = False
    assert mod.fs_ok(ns, os.path.join(troot, "f")) is None


def test_product_desktop_open(tmp_path):
    ns = _ns(tmp_path, flags={"desktop": True})
    p = os.path.join(str(tmp_path), "home", "f.txt")
    assert mod.fs_ok(ns, p) == p
    assert mod.fs_ok(ns, p, create=True) == p
    assert os.path.isdir(os.path.dirname(p))
    assert mod.fs_ok(ns, os.path.join(str(tmp_path), ".env")) is None
    py = os.path.join(ns.work, "secret_x.py")
    assert mod.fs_ok(ns, py) == py


def test_product_desktop_tenant_falls_to_tenant(tmp_path):
    ns = _ns(tmp_path, flags={"desktop": True, "tenant": True})
    assert mod.fs_ok(ns, os.path.join(str(tmp_path), "x")) is None


def test_owner_bypass(tmp_path):
    ns = _ns(tmp_path, flags={"owner": True})
    p = os.path.join(str(tmp_path), "own", "f.txt")
    assert mod.fs_ok(ns, p) == p
    assert mod.fs_ok(ns, p, create=True) == p
    assert os.path.isdir(os.path.dirname(p))


def test_owner_still_denied_by_name_and_fs_deny(tmp_path):
    ns = _ns(tmp_path, flags={"owner": True})
    assert mod.fs_ok(ns, os.path.join(str(tmp_path), ".env")) is None
    d = os.path.join(str(tmp_path), "blk")
    ns._FS_DENY = [d]
    assert mod.fs_ok(ns, os.path.join(d, "f")) is None


def test_owner_may_edit_workdir_py(tmp_path):
    ns = _ns(tmp_path, flags={"owner": True})
    py = os.path.join(ns.work, "secret_mod.py")
    assert mod.fs_ok(ns, py) == py
    assert mod.fs_ok(ns, py[:-3] + ".txt") is None


def test_uploads_scope(tmp_path):
    ns = _ns(tmp_path, flags={"owner": True})
    up = os.path.join(ns.data, "uploads", "sidA", "f.bin")
    assert mod.fs_ok(ns, up) is None
    assert ns.calls["sess"] == [("sidA", "tok1", False)]
    ns.flags["sess_ok"] = True
    assert mod.fs_ok(ns, up) == up
    ns.flags["sess_ok"] = False
    ns.flags["token_admin"] = True
    assert mod.fs_ok(ns, up) == up


def test_uploads_no_token_denied(tmp_path):
    ns = _ns(tmp_path, flags={"owner": True, "sess_ok": True})
    ns._CUR_TOKEN_V = _Var("")
    assert mod.fs_ok(ns, os.path.join(ns.data, "uploads", "s", "f")) is None


def test_uploads_not_checked_for_superadmin(tmp_path):
    ns = _ns(tmp_path, flags={"super": True})
    up = os.path.join(ns.data, "uploads", "s", "f")
    assert mod.fs_ok(ns, up) == up
    assert ns.calls["sess"] == []


def test_bench_env_dirs(tmp_path, monkeypatch):
    ns = _ns(tmp_path)
    base = os.path.join(str(tmp_path), "base")
    proj = os.path.join(str(tmp_path), "proj")
    os.makedirs(base)
    os.makedirs(proj)
    monkeypatch.setenv("GAMA_SWE_BASE", base)
    monkeypatch.setenv("GAMA_PROJECT_DIR", proj)
    monkeypatch.setenv("GAMA_SWE_GUARD", "0")
    assert mod.fs_ok(ns, os.path.join(base, "f")) is None
    monkeypatch.setenv("GAMA_SWE_GUARD", "1")
    assert mod.fs_ok(ns, os.path.join(base, "f")) == os.path.join(base, "f")
    assert mod.fs_ok(ns, os.path.join(proj, "f")) == os.path.join(proj, "f")
    monkeypatch.setenv("GAMA_SWE_BASE", os.path.join(str(tmp_path), "missing"))
    assert mod.fs_ok(ns, os.path.join(str(tmp_path), "missing", "f")) is None


def test_null_byte_path_raises_valueerror(tmp_path):
    ns = _ns(tmp_path)
    try:
        r = mod.fs_ok(ns, os.path.join(ns.root, "a\x00b"))
    except ValueError:
        return
    assert r is None


def test_nt_real_empty_result(tmp_path):
    ns = _ns(tmp_path, _nt_real=lambda p: "")
    assert mod.fs_ok(ns, "/anything") is None


def test_wrapper_forwards_create(monkeypatch):
    import gama_harness as g
    seen = {}

    def fake(h, p, create=False):
        seen["h"], seen["p"], seen["create"] = h, p, create
        return "sentinel"

    monkeypatch.setattr(g, "_fs_ok_core", fake)
    assert g._fs_ok("/x") == "sentinel"
    assert seen["h"] is g and seen["p"] == "/x" and seen["create"] is False
    assert g._fs_ok("/y", create=True) == "sentinel"
    assert seen["p"] == "/y" and seen["create"] is True
