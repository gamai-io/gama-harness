"""Batch 128 group A: wrapper forwarding (static AST) and package behavior with fakes.

No network, DB, mail or destructive operations; temp dirs / fakes only.
Wrappers are checked statically so import-time gating cannot affect the tests.
"""
import ast
import inspect
import os as _os
import re
import sys
import threading
import time as _time
import types
from importlib import import_module
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS_TREE = ast.parse((ROOT / "gama_harness.py").read_text(encoding="utf-8"))
NODEF = inspect.Parameter.empty

SPEC = {
    "_lean_tools_enabled": ("gama_core.agent.lean_tools_enabled", [("model", None)]),
    "_fix_msg_encoding": ("gama_core.text.fix_msg_encoding", [("msg", NODEF)]),
    "_ct_patch_paths": ("gama_core.storage.ct_patch_paths", [("patch", NODEF), ("repo", NODEF)]),
    "_pty_drain": ("gama_core.tools.pty_drain", [("fd", NODEF), ("tmo", NODEF)]),
    "_ct_shell_finish": ("gama_core.storage.ct_shell_finish", [("ch", NODEF), ("res", None)]),
    "_sk": ("gama_core.runtime.sk", [("combo", NODEF)]),
    "_local_img": ("gama_core.media.local_img", [("prompt", NODEF), ("fname", None)]),
    "_media_post": ("gama_core.media.media_post", [("path", NODEF), ("fields", NODEF), ("ext", NODEF)]),
    "_voice_stt": ("gama_core.media.voice_stt", [("path", NODEF), ("timeout", 45)]),
    "_schedule_self_restart": ("gama_core.runtime.schedule_self_restart", [("delay_s", 1.0)]),
    "_p2_code_mode_schema": ("gama_core.agent.p2_code_mode_schema", []),
    "_fsundo_before": ("gama_core.storage.fsundo_before", [("name", NODEF), ("args", NODEF)]),
    "_lsp_diagnostics": ("gama_core.tools.lsp_diagnostics", [("args", NODEF)]),
    "_read_tier_filter_tools": ("gama_core.agent.read_tier_filter_tools", [("tools", NODEF), ("envelope", NODEF)]),
    "_eg_files_in": ("gama_core.tools.eg_files_in", [("path", NODEF)]),
}


def _core(name):
    return getattr(import_module(SPEC[name][0]), name)


def _wrapper(name):
    for n in HARNESS_TREE.body:
        if isinstance(n, ast.FunctionDef) and n.name == name:
            return n
    raise AssertionError("wrapper missing: " + name)


def _ns(**kw):
    return types.SimpleNamespace(**kw)


# ---------- wrappers / signatures ----------

@pytest.mark.parametrize("name", list(SPEC))
def test_wrapper_signature_defaults_and_forwarding(name):
    fn = _wrapper(name)
    params = SPEC[name][1]
    a = fn.args
    names = [x.arg for x in a.args]
    assert names == [p for p, _ in params]
    defaults = [None] * (len(names) - len(a.defaults)) + list(a.defaults)
    for (pn, pd), d in zip(params, defaults):
        if pd is NODEF:
            assert d is None
        else:
            assert ast.literal_eval(d) == pd
    rets = [x for x in ast.walk(fn) if isinstance(x, ast.Return)]
    assert len(rets) == 1 and isinstance(rets[0].value, ast.Call)
    call = rets[0].value
    assert ast.unparse(call.func) == name + "_core"
    assert ast.unparse(call.args[0]) == "sys.modules[__name__]"


@pytest.mark.parametrize("name", list(SPEC))
def test_core_signature_harness_first(name):
    sig = inspect.signature(_core(name))
    ps = list(sig.parameters.values())
    assert ps[0].name == "harness"
    assert [(p.name, p.default) for p in ps[1:]] == SPEC[name][1]


@pytest.mark.parametrize("name", list(SPEC))
def test_wrapper_imports_core_module(name):
    mod = SPEC[name][0]
    assert any(isinstance(n, ast.ImportFrom) and n.module == mod
               and any(a.name == name for a in n.names) for n in ast.walk(HARNESS_TREE))


EAGER = {
    "_lean_tools_enabled": ("m",),
    "_fix_msg_encoding": ({},),
    "_ct_patch_paths": ("", "/x"),
    "_pty_drain": (0, 1),
    "_ct_shell_finish": (None,),
    "_local_img": ("p",),
    "_media_post": ("/p", {}, "png"),
    "_voice_stt": ("/nope",),
    "_schedule_self_restart": (0.0,),
    "_p2_code_mode_schema": (),
    "_fsundo_before": ("fs_write", {}),
    "_lsp_diagnostics": ({},),
    "_read_tier_filter_tools": ([], None),
    "_eg_files_in": ("C:\\x",),
}


@pytest.mark.parametrize("name", list(EAGER))
def test_bad_harness_raises_attribute_error(name):
    with pytest.raises(AttributeError):
        _core(name)(_ns(), *EAGER[name])


# ---------- _lean_tools_enabled ----------

def _lean_h(env):
    return _ns(_LEAN_DEFAULT_PATTERNS="qwen,9b", os=_ns(environ=env))


@pytest.mark.parametrize("raw", ["1", "true", "ON", "Yes", "always"])
def test_lean_force_on(raw):
    assert _core("_lean_tools_enabled")(_lean_h({"GAMA_LEAN_TOOLS": raw}), None) is True


@pytest.mark.parametrize("raw", ["0", "false", "OFF", "no", "never"])
def test_lean_force_off(raw):
    assert _core("_lean_tools_enabled")(_lean_h({"GAMA_LEAN_TOOLS": raw}), "qwen-9b") is False


def test_lean_auto_patterns():
    f = _core("_lean_tools_enabled")
    h = _lean_h({})
    assert f(h, "Qwen3-14B") is True
    assert f(h, "gpt-5") is False
    assert f(h) is False and f(h, "") is False
    assert f(_lean_h({"GAMA_LEAN_MODEL_PATTERNS": " gpt , x"}), "GPT-5") is True
    assert f(_lean_h({"GAMA_LEAN_MODEL_PATTERNS": ""}), "qwen") is True  # empty -> default


def test_lean_environ_error_returns_false():
    h = _ns(_LEAN_DEFAULT_PATTERNS="q", os=_ns(environ=None))
    assert _core("_lean_tools_enabled")(h, "q") is False


# ---------- _fix_msg_encoding ----------

def _enc_h(decode=None, reason=None):
    return _ns(_decode_llm_text=decode or (lambda s: "D:" + str(s)),
               _reason_from_payload=reason or (lambda m: m.get("reasoning")))


def test_fix_msg_non_dict_passthrough():
    f = _core("_fix_msg_encoding")
    assert f(_enc_h(), "x") == "x"
    assert f(_enc_h(), None) is None
    lst = [1]
    assert f(_enc_h(), lst) is lst


def test_fix_msg_decodes_fields_and_reason_normalized():
    m = {"content": "a", "reasoning": "r", "other": "o"}
    out = _core("_fix_msg_encoding")(_enc_h(), m)
    assert out is m
    assert m["content"] == "D:a" and m["reasoning"] == "D:r" and m["other"] == "o"
    assert m["reasoning_content"] == "D:D:r"


def test_fix_msg_existing_reasoning_content_kept_and_errors_swallowed():
    def boom(s):
        raise ValueError("x")
    m = {"content": "a", "reasoning_content": "keep"}
    _core("_fix_msg_encoding")(_enc_h(decode=boom), m)
    assert m == {"content": "a", "reasoning_content": "keep"}

    def rboom(msg):
        raise RuntimeError()
    m2 = {"content": "a"}
    _core("_fix_msg_encoding")(_enc_h(reason=rboom), m2)
    assert "reasoning_content" not in m2


# ---------- _ct_patch_paths ----------

def _pp_h():
    return _ns(os=_os, _ct_safe_path=lambda p: _os.path.normpath(p) if ".." not in p else "")


def test_patch_paths_unified_and_git_header():
    patch = ("diff --git a/x/a.py b/x/a.py\n--- a/x/a.py\n+++ b/x/a.py\n@@\n"
             "--- /dev/null\n+++ b/new.txt\n+++ b/x/a.py\t2020\n")
    out = _core("_ct_patch_paths")(_pp_h(), patch, "/r")
    assert out == ["/r/x/a.py", "/r/new.txt"]


def test_patch_paths_boundary_and_filters():
    f = _core("_ct_patch_paths")
    assert f(_pp_h(), None, "/r") == []
    assert f(_pp_h(), "", "/r") == []
    assert f(_pp_h(), '+++ "b/q r.txt"\n', "/r") == []
    assert f(_pp_h(), "+++ b/../evil\n", "/r") == []  # safe_path rejects
    assert f(_pp_h(), "diff --git a\n", "/r") == []
    assert f(_pp_h(), "diff --git a/z b/z\n", "/r") == ["/r/z"]


# ---------- _pty_drain ----------

def test_pty_drain_reads_until_eof():
    r, w = _os.pipe()
    _os.write(w, "čao".encode("utf-8"))
    _os.close(w)
    try:
        assert _core("_pty_drain")(_ns(time=_time), r, 1) == "čao"
    finally:
        _os.close(r)


def test_pty_drain_timeout_and_bad_fd():
    r, w = _os.pipe()
    try:
        t0 = _time.time()
        assert _core("_pty_drain")(_ns(time=_time), r, 0) == ""
        assert 1.5 <= _time.time() - t0 < 3
    finally:
        _os.close(r)
        _os.close(w)
    assert _core("_pty_drain")(_ns(time=_time), 99999, 1) == ""


# ---------- _ct_shell_finish ----------

def test_ct_shell_finish(tmp_path):
    calls = []
    h = _ns(os=_os, _ct_end=lambda ch, real: calls.append(real) or ("end", real))
    f = _core("_ct_shell_finish")
    assert f(h, None) is None and f(h, {}) is None and calls == []
    real = tmp_path / "a"
    real.write_text("x")
    assert f(h, {"files": [{"path": str(real)}]}) == ("end", True)
    assert f(h, {"files": [{"path": str(tmp_path / "no")}]}) == ("end", False)
    assert f(h, {"files": [{"path": "", "existed": True}]}) == ("end", True)
    assert f(h, {"files": None, "x": 1}) == ("end", False)


def test_ct_shell_finish_error_swallowed():
    def boom(ch, real):
        raise RuntimeError
    h = _ns(os=_os, _ct_end=boom)
    assert _core("_ct_shell_finish")(h, {"files": []}) is None


# ---------- _sk ----------

@pytest.mark.parametrize("combo,exp", [
    ("Ctrl+C", "^c"), ("ctrl + alt + Delete", "^%{DEL}"), ("Shift+Tab", "+{TAB}"),
    ("win+e", "#e"), ("meta+F5", "#{F5}"), ("enter", "{ENTER}"), ("Esc", "{ESC}"),
    ("ctrl+shift+alt+win+x", "^%+#x"), ("space", " "), ("", ""), (None, ""),
    ("control+pgdn", "^{PGDN}"), ("bs", "{BACKSPACE}"),
])
def test_sk(combo, exp):
    assert _core("_sk")(_ns(), combo) == exp


# ---------- _local_img ----------

def test_local_img_success_or_pil_missing(tmp_path):
    last = [None]
    h = _ns(DATA_DIR=str(tmp_path), _LAST_FILE=last, os=_os, time=_time)
    r = _core("_local_img")(h, "pejzaz", "t.png")
    try:
        import PIL  # noqa: F401
    except ImportError:
        assert r["ok"] is False and r["err"].startswith("local_img:")
        return
    fp = str(tmp_path / "out" / "t.png")
    assert r["file"] == fp and _os.path.isfile(fp) and r["bytes"] == _os.path.getsize(fp)
    assert r["placeholder"] is True and r["generated"] is False and r["local"] is True
    assert r["file_marker"] == "[FILE: %s]" % fp and last[0] == fp
    assert r["download"] == "/download?path=" + fp
    r2 = _core("_local_img")(h, None)
    assert _os.path.basename(r2["file"]).startswith("img_")


def test_local_img_error_path(tmp_path):
    f = tmp_path / "file"
    f.write_text("x")
    h = _ns(DATA_DIR=str(f), _LAST_FILE=[None], os=_os, time=_time)  # makedirs under a file -> error
    r = _core("_local_img")(h, "p")
    assert r["ok"] is False and "err" in r


# ---------- _media_post ----------

class _Resp:
    def __init__(self, ok=True, content=b"DATA", code=200):
        self.ok, self.content, self.status_code = ok, content, code


def _mp_h(tmp_path, requests, cfg=None):
    return _ns(CONFIG=cfg or {}, DATA_DIR=str(tmp_path), os=_os, requests=requests, time=_time)


def test_media_post_no_requests(tmp_path):
    r = _core("_media_post")(_mp_h(tmp_path, None), "/x", {}, "png")
    assert r == {"ok": False, "err": "requests is not installed"}


def test_media_post_success_and_url(tmp_path):
    seen = {}

    def post(url, data=None, timeout=None):
        seen.update(url=url, data=data, timeout=timeout)
        return _Resp()
    h = _mp_h(tmp_path, _ns(post=post), {"media_base": "http://m:1/"})
    r = _core("_media_post")(h, "/img", {"a": 1}, "png")
    assert seen == {"url": "http://m:1/img", "data": {"a": 1}, "timeout": 15}
    assert r["ok"] and r["bytes"] == 4 and Path(r["path"]).read_bytes() == b"DATA"
    assert r["path"].endswith(".png") and r["file_marker"] == "[FILE: %s]" % r["path"]


def test_media_post_default_base_http_error_and_exception(tmp_path):
    urls = []

    def post(url, **kw):
        urls.append(url)
        return _Resp(ok=False, code=503)
    r = _core("_media_post")(_mp_h(tmp_path, _ns(post=post)), "/v", {}, "mp4")
    assert urls == ["http://127.0.0.1:8096/v"] and r == {"ok": False, "err": "media http 503"}
    empty = _ns(post=lambda *a, **k: _Resp(content=b""))
    assert _core("_media_post")(_mp_h(tmp_path, empty), "/v", {}, "x")["err"] == "media http 200"

    def bad(*a, **k):
        raise ConnectionError("down")
    r = _core("_media_post")(_mp_h(tmp_path, _ns(post=bad)), "/v", {}, "x")
    assert r["ok"] is False and "down" in r["err"]


# ---------- _voice_stt ----------

class _VR:
    def __init__(self, ok=True, j=None):
        self.ok, self._j = ok, j

    def json(self):
        return self._j


def _vs_h(requests, logs=None, tok="T"):
    return _ns(_voice_token=lambda: tok, log=(logs.append if logs is not None else (lambda m: None)),
               os=_os, requests=requests)


def test_voice_stt_skips(tmp_path):
    f = _core("_voice_stt")
    assert f(_vs_h(None), str(tmp_path)) == {}
    assert f(_vs_h(_ns(post=None)), "") == {}
    assert f(_vs_h(_ns(post=None)), str(tmp_path / "nofile")) == {}


def test_voice_stt_success_and_request_shape(tmp_path, monkeypatch):
    monkeypatch.delenv("GAMA_VOICE_URL", raising=False)
    p = tmp_path / "a.wav"
    p.write_bytes(b"RIFF")
    seen = {}

    def post(url, files=None, headers=None, timeout=None):
        seen.update(url=url, files=files, headers=headers, timeout=timeout)
        return _VR(True, {"text": "  zdravo ", "ms": 12})
    r = _core("_voice_stt")(_vs_h(_ns(post=post)), str(p), timeout=7)
    assert r == {"ok": True, "text": "zdravo", "via": "voice-service", "ms": 12}
    assert seen["url"] == "http://127.0.0.1:8155/stt" and seen["headers"] == {"X-Token": "T"}
    assert seen["timeout"] == 7 and seen["files"]["file"][:2] == ("a.wav", b"RIFF")


def test_voice_stt_custom_url_empty_text_not_ok_and_error(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_VOICE_URL", "http://v:9/")
    p = tmp_path / "a.wav"
    p.write_bytes(b"x")
    urls = []
    f = _core("_voice_stt")
    assert f(_vs_h(_ns(post=lambda u, **k: urls.append(u) or _VR(True, {"text": "  "}))), str(p)) == {}
    assert urls == ["http://v:9/stt"]
    assert f(_vs_h(_ns(post=lambda u, **k: _VR(False, {}))), str(p)) == {}
    logs = []

    def boom(*a, **k):
        raise OSError("refused")
    assert f(_vs_h(_ns(post=boom), logs), str(p)) == {}
    assert logs and logs[0].startswith("VOICE_STT_V1 skip:") and "refused" in logs[0]


# ---------- _schedule_self_restart ----------

def test_schedule_restart_rootless_no_helper(monkeypatch):
    monkeypatch.setattr(_os, "geteuid", lambda: 1000)
    h = _ns(_helper_available=lambda: False, _helper_call=lambda *a: None, os=_os,
            threading=threading, time=_time)
    ok, msg = _core("_schedule_self_restart")(h)
    assert ok is False and "rootless" in msg


def test_schedule_restart_rootless_helper_thread(monkeypatch):
    monkeypatch.setattr(_os, "geteuid", lambda: 1000)
    called = threading.Event()
    args = []
    fake_time = _ns(sleep=lambda s: args.append(s))
    h = _ns(_helper_available=lambda: True,
            _helper_call=lambda *a: (args.append(a), called.set()),
            os=_os, threading=threading, time=fake_time)
    assert _core("_schedule_self_restart")(h, 2.5) == (True, "helper")
    assert called.wait(3)
    assert args == [2.5, ("restart_self",)]


def test_schedule_restart_error_returns_false():
    def boom():
        raise RuntimeError("geteuid boom")
    h = _ns(_helper_available=lambda: True, _helper_call=lambda *a: None,
            os=_ns(geteuid=boom), threading=None, time=_time)
    ok, msg = _core("_schedule_self_restart")(h)
    assert ok is False and "geteuid boom" in msg


# ---------- _p2_code_mode_schema ----------

def test_p2_schema_found_in_tools():
    t = {"type": "function", "function": {"name": "code_mode", "x": 1}}
    t2 = {"name": "code_mode", "flat": True}
    f = _core("_p2_code_mode_schema")
    assert f(_ns(TOOLS=["junk", {"function": {"name": "a"}}, t])) is t
    assert f(_ns(TOOLS=[t2])) is t2


@pytest.mark.parametrize("tools", [[], None, 5, [{"function": {"name": "other"}}]])
def test_p2_schema_synthetic_fallback(tools):
    s = _core("_p2_code_mode_schema")(_ns(TOOLS=tools))
    assert s["function"]["name"] == "code_mode"
    assert s["function"]["parameters"]["required"] == ["code"]
    assert set(s["function"]["parameters"]["properties"]) == {"code", "timeout_s", "tools"}


# ---------- _fsundo_before ----------

def _fu_h(enabled=True, paths=("/a",), sid_val="S", sid_err=False):
    class V:
        def get(self):
            if sid_err:
                raise LookupError
            return sid_val
    return _ns(_CUR_SID_V=V(), _fsundo_enabled=lambda: enabled, _fsundo_paths=lambda a: list(paths))


def _fake_fsundo(monkeypatch):
    calls = []
    mod = types.ModuleType("gama_fsundo")
    mod.create = lambda sid, p, max_mb=None: calls.append((sid, p, max_mb))
    monkeypatch.setitem(sys.modules, "gama_fsundo", mod)
    return calls


def test_fsundo_before_creates_snapshot(monkeypatch):
    calls = _fake_fsundo(monkeypatch)
    assert _core("_fsundo_before")(_fu_h(), "fs_edit", {"p": 1}) is None
    assert calls == [("S", ["/a"], 5)]


def test_fsundo_before_anon_sid(monkeypatch):
    calls = _fake_fsundo(monkeypatch)
    _core("_fsundo_before")(_fu_h(sid_err=True), "apply_patch", None)
    _core("_fsundo_before")(_fu_h(sid_val=""), "file_put", {})
    assert calls == [("anon", ["/a"], 5)] * 2


def test_fsundo_before_gates(monkeypatch):
    calls = _fake_fsundo(monkeypatch)
    f = _core("_fsundo_before")
    f(_fu_h(enabled=False), "fs_write", {})
    f(_fu_h(), "fs_read", {})
    f(_fu_h(paths=()), "fs_write", {})
    assert calls == []


def test_fsundo_before_errors_swallowed(monkeypatch):
    mod = types.ModuleType("gama_fsundo")

    def boom(*a, **k):
        raise RuntimeError
    mod.create = boom
    monkeypatch.setitem(sys.modules, "gama_fsundo", mod)
    assert _core("_fsundo_before")(_fu_h(), "fs_write", {}) is None


# ---------- _lsp_diagnostics ----------

def _fake_lsp(monkeypatch, **fns):
    mod = types.ModuleType("gama_lsp_manager")
    for k, v in fns.items():
        setattr(mod, k, v)
    monkeypatch.setitem(sys.modules, "gama_lsp_manager", mod)


@pytest.mark.parametrize("args", [None, {}, {"file": "  "}])
def test_lsp_requires_file(args):
    assert _core("_lsp_diagnostics")(_ns(os=_os), args) == {"ok": False, "err": "file ili folder je obavezan"}


def test_lsp_file_and_workspace(monkeypatch, tmp_path):
    seen = []
    _fake_lsp(monkeypatch,
              diagnostics=lambda f: seen.append(("f", f)) or {"diags": [1]},
              diagnostics_workspace=lambda f, exts=None, limit=None, timeout=None:
              seen.append(("w", f, exts, limit, timeout)) or {"ok": False, "n": 0})
    h = _ns(os=_os)
    r = _core("_lsp_diagnostics")(h, {"path": "a.py"})
    assert r == {"diags": [1], "ok": True} and seen[-1] == ("f", "a.py")
    r = _core("_lsp_diagnostics")(h, {"file": str(tmp_path), "exts": [".py"], "limit": "5", "timeout": 2})
    assert r["ok"] is False and seen[-1] == ("w", str(tmp_path), [".py"], 5, 2.0)
    _core("_lsp_diagnostics")(h, {"file": str(tmp_path)})
    assert seen[-1] == ("w", str(tmp_path), None, 200, 30.0)


def test_lsp_none_result_and_errors(monkeypatch):
    _fake_lsp(monkeypatch, diagnostics=lambda f: None)
    assert _core("_lsp_diagnostics")(_ns(os=_os), {"file": "a.py"}) == {"ok": True}

    def boom(f):
        raise RuntimeError("lsp down")
    _fake_lsp(monkeypatch, diagnostics=boom)
    r = _core("_lsp_diagnostics")(_ns(os=_os), {"file": "a.py"})
    assert r["ok"] is False and r["err"] == "lsp_diagnostics: lsp down"


# ---------- _read_tier_filter_tools ----------

def _rt_h(canon=None):
    return _ns(_MUTATING={"fs_write", "shell"}, _tool_canon=canon or (lambda n: str(n or "").lower()))


def _tool(n):
    return {"type": "function", "function": {"name": n}}


def test_read_tier_filters_mutating(monkeypatch):
    monkeypatch.setitem(sys.modules, "gama_decision_l0", _ns(MUTATING_TOOLS=("extra_mut",)))
    tools = [_tool("fs_read"), _tool("FS_WRITE"), _tool("extra_mut"), _tool("shell"), {"x": 1}]
    out = _core("_read_tier_filter_tools")(_rt_h(), tools, {"tier": "READ"})
    assert out == [tools[0], tools[4]]


def test_read_tier_without_decision_module(monkeypatch):
    monkeypatch.setitem(sys.modules, "gama_decision_l0", None)  # import raises
    tools = [_tool("shell"), _tool("a")]
    assert _core("_read_tier_filter_tools")(_rt_h(), tools, {"tier": "READ"}) == [tools[1]]


@pytest.mark.parametrize("env", [None, {}, {"tier": "WRITE"}, "READ", {"tier": "read"}])
def test_read_tier_fail_open_returns_copy(env):
    tools = [_tool("shell")]
    out = _core("_read_tier_filter_tools")(_rt_h(), tools, env)
    assert out == tools and out is not tools
    assert _core("_read_tier_filter_tools")(_rt_h(), None, env) == []


def test_read_tier_error_fail_open():
    def boom(n):
        raise RuntimeError
    tools = [_tool("shell")]
    assert _core("_read_tier_filter_tools")(_rt_h(boom), tools, {"tier": "READ"}) == tools


# ---------- _eg_files_in ----------

def _eg_h(responses, cmds=None):
    def hc(node, cmd, timeout=None):
        if cmds is not None:
            cmds.append((node, cmd, timeout))
        return responses.get(node, ("", ""))
    return _ns(_eg_hc_text=hc, _re=re)


def test_eg_files_empty_path():
    assert _core("_eg_files_in")(_eg_h({}), "  ") == ([], "")
    assert _core("_eg_files_in")(_eg_h({}), None) == ([], "")


def test_eg_files_first_node_with_files_and_cmd_sanitized():
    cmds = []
    h = _eg_h({"workstation": ("a.txt\r\nnoext\r\n\r\nb.PDF\n", "")}, cmds)
    files, node = _core("_eg_files_in")(h, ' "C:\\a"b" ')
    assert (files, node) == (["a.txt", "b.PDF"], "workstation")
    assert cmds == [("workstation", 'shell cmd /c dir /b /a-d "C:\\ab"', 20)]


def test_eg_files_falls_through_errors_and_not_found():
    h = _eg_h({"workstation": ("The system cannot find the path", "e1" * 50),
               "server": ("noext", ""),
               "kuca": ("x.doc", "")})
    assert _core("_eg_files_in")(h, "D:\\x") == (["x.doc"], "kuca")


def test_eg_files_none_found_collects_errors():
    h = _eg_h({"workstation": ("", "boom"), "server": ("", ""), "kuca": ("Sistem ne moze da nadje", "down")})
    files, info = _core("_eg_files_in")(h, "D:\\x")
    assert files == [] and info == "workstation:boom; kuca:down"
