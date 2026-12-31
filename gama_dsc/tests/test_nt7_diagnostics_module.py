"""Offline characterization tests for gama_nt7_diagnostics.nt7_diagnostics and harness wrapper g._nt7_diagnostics."""
import os
import types

import pytest

import gama_harness as g
import gama_nt7_diagnostics as mod


def _ns(tmp_path, have=(), kind="python", rrv=None, npx_has=(), bins=None, diags=None, missing=False, **over):
    calls = {"run": [], "parse": []}
    rrv = rrv if rrv is not None else {"rc": 0, "out": "", "cmd": "cmd", "ms": 5}

    def _run(argv, cwd, to):
        calls["run"].append((list(argv), cwd, to))
        return dict(rrv)

    def _parse(out, tool):
        calls["parse"].append((out, tool))
        return list(diags or [])

    h = types.SimpleNamespace(
        _default_tool_cwd=lambda: str(tmp_path),
        _dev_bin=lambda cwd, name: list(bins) if bins is not None else [],
        _dev_have=lambda n: n in have,
        _dev_kind=lambda cwd: kind,
        _dev_missing=lambda out: missing,
        _dev_npx_has=lambda n: n in npx_has,
        _dev_parse_diags=_parse,
        _dev_root=lambda p: os.path.realpath(p) if str(p).startswith(str(tmp_path)) else "",
        _nt_run=_run,
        os=os,
        calls=calls,
    )
    for k, v in over.items():
        setattr(h, k, v)
    return h


def test_bad_cwd(tmp_path):
    h = _ns(tmp_path)
    r = mod.nt7_diagnostics(h, {"cwd": "/etc"})
    assert r["ok"] is False and r["code"] == 403 and "/etc" in r["err"]
    r = mod.nt7_diagnostics(h, {"cwd": str(tmp_path / "nope")})
    assert r["code"] == 403


def test_non_dict_args_use_default_cwd(tmp_path):
    h = _ns(tmp_path, have=("pyright",))
    r = mod.nt7_diagnostics(h, "junk")
    assert r["ok"] is True and r["cwd"] == os.path.realpath(str(tmp_path))
    assert h.calls["run"][0][1] == r["cwd"]


def test_bad_file(tmp_path):
    h = _ns(tmp_path, have=("pyright",))
    r = mod.nt7_diagnostics(h, {"file": "missing.py"})
    assert r["ok"] is False and r["code"] == 403 and "missing.py" in r["err"]
    (tmp_path / "d").mkdir()
    assert mod.nt7_diagnostics(h, {"file": "d"})["code"] == 403
    assert mod.nt7_diagnostics(h, {"file": "/etc/passwd"})["code"] == 403


def test_pyright_cmd_and_clean(tmp_path):
    h = _ns(tmp_path, have=("pyright", "mypy", "ruff"))
    r = mod.nt7_diagnostics(h, {})
    cwd = os.path.realpath(str(tmp_path))
    assert h.calls["run"] == [(["pyright", cwd], cwd, 120)]
    assert r == {"ok": True, "kind": "python", "tool": "pyright", "count": 0, "clean": True,
                 "diagnostics": [], "cmd": "cmd", "rc": 0, "ms": 5, "cwd": cwd, "target": cwd}
    assert h.calls["parse"] == [("", "pyright")]


def test_mypy_and_ruff_fallbacks(tmp_path):
    h = _ns(tmp_path, have=("mypy", "ruff"))
    r = mod.nt7_diagnostics(h, {})
    assert h.calls["run"][0][0][:2] == ["mypy", "--no-error-summary"] and r["tool"] == "mypy"
    h = _ns(tmp_path, have=("ruff",))
    r = mod.nt7_diagnostics(h, {})
    assert h.calls["run"][0][0][:3] == ["ruff", "check", "--output-format=concise"] and r["tool"] == "ruff"


def test_npx_pyright_fallback_and_missing(tmp_path):
    h = _ns(tmp_path, have=("npx",), npx_has=("pyright",))
    r = mod.nt7_diagnostics(h, {})
    assert h.calls["run"][0][0][:3] == ["npx", "--no-install", "pyright"] and r["tool"] == "pyright"
    h = _ns(tmp_path, have=("npx",), npx_has=())
    r = mod.nt7_diagnostics(h, {})
    assert r == {"ok": False, "kind": "python", "err": "no pyright/mypy/ruff for diagnostics"}
    assert h.calls["run"] == []


def test_file_target_and_ext_kind_override(tmp_path):
    f = tmp_path / "a.py"
    f.write_text("x=1")
    h = _ns(tmp_path, have=("pyright",), kind="go")
    r = mod.nt7_diagnostics(h, {"file": "a.py"})
    assert r["kind"] == "python" and r["target"] == os.path.realpath(str(f))
    assert h.calls["run"][0][0] == ["pyright", r["target"]]
    h = _ns(tmp_path, have=("pyright",))
    assert mod.nt7_diagnostics(h, {"file": str(f)})["target"] == os.path.realpath(str(f))


@pytest.mark.parametrize("ext,kind,have,first", [
    (".ts", "node", (), "tsc"), (".tsx", "python", (), "tsc"), (".js", "go", (), "tsc"),
    (".jsx", "go", (), "tsc"), (".rs", "python", ("cargo",), "cargo"), (".go", "python", ("go",), "go"),
    (".txt", "go", ("go",), "go"),
])
def test_ext_mapping(tmp_path, ext, kind, have, first):
    f = tmp_path / ("x" + ext)
    f.write_text("")
    h = _ns(tmp_path, have=have, kind=kind, bins=["tsc"])
    r = mod.nt7_diagnostics(h, {"file": f.name})
    assert r["ok"] is True and h.calls["run"][0][0][0] == first


def test_tsc_cmd_with_and_without_file(tmp_path):
    h = _ns(tmp_path, kind="node", bins=["node_modules/.bin/tsc"])
    r = mod.nt7_diagnostics(h, {})
    assert h.calls["run"][0][0] == ["node_modules/.bin/tsc", "--noEmit", "--pretty", "false"]
    assert r["tool"] == "tsc"
    f = tmp_path / "a.ts"
    f.write_text("")
    h = _ns(tmp_path, kind="node", bins=["tsc"])
    mod.nt7_diagnostics(h, {"file": "a.ts"})
    assert h.calls["run"][0][0] == ["tsc", "--noEmit", "--pretty", "false", os.path.realpath(str(f))]


def test_tsc_npx_fallback_and_missing(tmp_path):
    h = _ns(tmp_path, kind="node", bins=["npx", "--no-install", "tsc"], npx_has=("tsc",))
    assert mod.nt7_diagnostics(h, {})["ok"] is True
    assert h.calls["run"][0][0][:3] == ["npx", "--no-install", "tsc"]
    h = _ns(tmp_path, kind="node", bins=["npx", "--no-install", "tsc"], npx_has=())
    assert mod.nt7_diagnostics(h, {}) == {"ok": False, "kind": "node", "err": "tsc is not available (npx --no-install)"}
    h = _ns(tmp_path, kind="node", bins=[])
    assert mod.nt7_diagnostics(h, {})["ok"] is False


def test_cargo(tmp_path):
    h = _ns(tmp_path, kind="rust", have=("cargo",))
    r = mod.nt7_diagnostics(h, {})
    assert h.calls["run"][0][0] == ["cargo", "check", "--message-format=short", "--quiet"] and r["tool"] == "cargo"
    h = _ns(tmp_path, kind="rust")
    assert mod.nt7_diagnostics(h, {}) == {"ok": False, "kind": "rust", "err": "cargo is not installed"}


def test_go_default_branch(tmp_path):
    h = _ns(tmp_path, kind="other", have=("go",))
    r = mod.nt7_diagnostics(h, {})
    assert h.calls["run"][0][0] == ["go", "vet", "./..."] and r["tool"] == "go" and r["kind"] == "other"
    h = _ns(tmp_path, kind="other")
    assert mod.nt7_diagnostics(h, {}) == {"ok": False, "kind": "other", "err": "go is not installed"}


def test_run_error_rc_none(tmp_path):
    h = _ns(tmp_path, have=("pyright",), rrv={"rc": None, "err": "E" * 300, "cmd": "c"})
    r = mod.nt7_diagnostics(h, {})
    assert r == {"ok": False, "kind": "python", "err": "E" * 200, "cmd": "c"}
    h = _ns(tmp_path, have=("pyright",), rrv={"rc": None})
    r = mod.nt7_diagnostics(h, {})
    assert r["err"] == "dijagnostika nije pokrenuta" and r["cmd"] == ""


def test_diagnostics_found(tmp_path):
    d = [{"file": "a.py", "line": 1}, {"file": "b.py", "line": 2}]
    h = _ns(tmp_path, have=("ruff",), diags=d, rrv={"rc": 1, "out": "x", "cmd": "c", "ms": 7.9})
    r = mod.nt7_diagnostics(h, {})
    assert r["ok"] is True and r["count"] == 2 and r["clean"] is False
    assert r["diagnostics"] == d and r["rc"] == 1 and r["ms"] == 7
    assert h.calls["parse"] == [("x", "ruff")]


def test_clean_false_when_rc_nonzero_without_diags(tmp_path):
    h = _ns(tmp_path, have=("pyright",), rrv={"rc": 1, "out": "", "cmd": "c"})
    r = mod.nt7_diagnostics(h, {})
    assert r["ok"] is True and r["clean"] is False and r["ms"] == 0


def test_unavailable_and_truncation(tmp_path):
    out = "A" * 700 + "TAIL"
    h = _ns(tmp_path, have=("pyright",), missing=True, rrv={"rc": 0, "out": out, "cmd": "c", "ms": 3})
    r = mod.nt7_diagnostics(h, {})
    cwd = os.path.realpath(str(tmp_path))
    assert r["ok"] is False and r["count"] == 0 and r["clean"] is False and r["diagnostics"] == []
    assert r["err"] == "diagnostic tool is unavailable or returned no output"
    assert len(r["out"]) == 500 and r["out"].endswith("TAIL")
    assert r["tool"] == "pyright" and r["cwd"] == cwd and r["target"] == cwd and r["ms"] == 3


def test_unexpected_rc_no_diags(tmp_path):
    h = _ns(tmp_path, have=("go",), kind="other", rrv={"rc": 2, "out": None, "cmd": "c"})
    r = mod.nt7_diagnostics(h, {})
    assert r["ok"] is False and r["rc"] == 2 and r["out"] == ""
    h = _ns(tmp_path, have=("go",), kind="other", rrv={"rc": 2, "out": "e", "cmd": "c"}, diags=[{"m": 1}])
    assert mod.nt7_diagnostics(h, {})["ok"] is True


def test_wrapper_forwarding(monkeypatch):
    seen = {}

    def fake(h, args):
        seen["h"], seen["args"] = h, args
        return {"ok": "fwd"}

    monkeypatch.setattr(g, "_nt7_diagnostics_core", fake)
    a = {"cwd": "x"}
    assert g._nt7_diagnostics(a) == {"ok": "fwd"}
    assert seen["args"] is a and seen["h"] is g.sys.modules[g.__name__]
