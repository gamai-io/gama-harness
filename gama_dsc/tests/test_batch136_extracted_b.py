"""Batch 136 group B: extracted functions -> gama_core packages (fake harness, no network/DB/mail)."""
import ast
import contextvars
import importlib
import inspect
import json as _json
import os
import re
import threading
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS_SRC = ROOT / "gama_harness.py"

SPECS = [
    ("_perm_project", "gama_core.security.perm_project"),
    ("_perm_read_fs", "gama_core.security.perm_read_fs"),
    ("_ck_dir", "gama_core.storage.ck_dir"),
    ("_eyes_put", "gama_core.media.eyes_put"),
    ("_lsp_rn_root", "gama_core.tools.lsp_rn_root"),
    ("_dev_py_files", "gama_core.tools.dev_py_files"),
    ("_nt3_code_token_info", "gama_core.tools.nt3_code_token_info"),
    ("_nt_proc_trim", "gama_core.runtime.nt_proc_trim"),
    ("_sc_schema_bytes_total", "gama_core.sessions.sc_schema_bytes_total"),
    ("_queue_save_all", "gama_core.storage.queue_save_all"),
    ("_is_small_model", "gama_core.llm.is_small_model"),
    ("_ro_sql_readonly", "gama_core.security.ro_sql_readonly"),
    ("_tool_mode_current", "gama_core.tools.tool_mode_current"),
    ("_shrink_b64", "gama_core.media.shrink_b64"),
    ("_voice_lat_summary", "gama_core.media.voice_lat_summary"),
    ("wa_read", "gama_core.integrations.wa_read"),
    ("try_fast_fetch", "gama_core.fastpath.try_fast_fetch"),
    ("_recall_entity", "gama_core.memory.recall_entity"),
    ("_looks_compound", "gama_core.text.looks_compound"),
    ("_strip_meta", "gama_core.text.strip_meta"),
    ("_install_faulthandler", "gama_core.runtime.install_faulthandler"),
    ("bus_send", "gama_core.runtime.bus_send"),
    ("_gate_weaker", "gama_core.validation.gate_weaker"),
    ("_fleet_thumb_path", "gama_core.integrations.fleet_thumb_path"),
]

# functions that read no harness attribute -> no eager AttributeError
NO_EAGER_ATTR = {"_shrink_b64", "_gate_weaker"}

_SRC = HARNESS_SRC.read_text(encoding="utf-8")
_TREE = ast.parse(_SRC)


def _wrapper_def(name):
    for n in _TREE.body:
        if isinstance(n, ast.FunctionDef) and n.name == name:
            return n
    return None


def _core(name, mod):
    return getattr(importlib.import_module(mod), name)


def C(name):
    return _core(name, dict(SPECS)[name])


def H(**kw):
    return types.SimpleNamespace(**kw)


# ---------- import / wrapper forwarding ----------

@pytest.mark.parametrize("name,mod", SPECS)
def test_package_function_importable_and_takes_harness(name, mod):
    assert list(inspect.signature(_core(name, mod)).parameters)[0] == "harness"


@pytest.mark.parametrize("name,mod", SPECS)
def test_harness_imports_core_alias(name, mod):
    assert "from %s import %s as %s_core" % (mod, name, name) in _SRC


@pytest.mark.parametrize("name,mod", SPECS)
def test_wrapper_forwards_harness_module(name, mod):
    node = _wrapper_def(name)
    assert node is not None
    seg = ast.get_source_segment(_SRC, node)
    marker = object()
    calls = []

    def rec(h, *a, **k):
        calls.append((h, a, k))
        return "RET"

    ns = {"__name__": "fakeh", "sys": types.SimpleNamespace(modules={"fakeh": marker}),
          name + "_core": rec}
    exec(compile(seg, "<wrapper>", "exec"), ns)
    wparams = list(inspect.signature(ns[name]).parameters.values())
    args = [1] * len([p for p in wparams if p.default is p.empty])
    assert ns[name](*args) == "RET"
    assert calls[0][0] is marker
    core_sig = inspect.signature(_core(name, mod))
    for p in wparams:
        assert p.name in core_sig.parameters
        if p.default is not p.empty:
            assert core_sig.parameters[p.name].default == p.default


def test_signature_defaults():
    assert inspect.signature(C("_dev_py_files")).parameters["limit"].default == 200
    assert inspect.signature(C("_eyes_put")).parameters["meta"].default is None
    assert inspect.signature(C("_tool_mode_current")).parameters["model"].default is None
    assert inspect.signature(C("_shrink_b64")).parameters["max_px"].default == 1024
    assert inspect.signature(C("wa_read")).parameters["limit"].default == 10
    p = inspect.signature(C("bus_send")).parameters
    assert (p["kind"].default, p["to"].default, p["frm"].default) == ("note", "dispatcher", "harness@kuca")


@pytest.mark.parametrize("name", [s[0] for s in SPECS if s[0] not in NO_EAGER_ATTR])
def test_bad_harness_eager_attribute_error(name):
    fn = C(name)
    nreq = len([p for p in list(inspect.signature(fn).parameters.values())[1:]
                if p.default is p.empty])
    with pytest.raises(AttributeError):
        fn(H(), *([None] * nreq))


# ---------- _perm_project ----------

def test_perm_project_returns_realpath_of_workdir(tmp_path, monkeypatch):
    try:
        monkeypatch.setattr("gama_dsc.tool_gate._cwd_for", lambda: None, raising=False)
    except Exception:
        pass
    h = H(WORKDIR=tmp_path, os=os)
    assert C("_perm_project")(h) == os.path.realpath(str(tmp_path))


def test_perm_project_uses_session_cwd_when_dir(tmp_path, monkeypatch):
    sub = tmp_path / "sub"
    sub.mkdir()
    pytest.importorskip("gama_dsc.tool_gate")
    monkeypatch.setattr("gama_dsc.tool_gate._cwd_for", lambda: str(sub), raising=False)
    assert C("_perm_project")(H(WORKDIR=tmp_path, os=os)) == os.path.realpath(str(sub))


def test_perm_project_cwd_not_dir_falls_back_to_workdir(tmp_path, monkeypatch):
    pytest.importorskip("gama_dsc.tool_gate")
    monkeypatch.setattr("gama_dsc.tool_gate._cwd_for", lambda: str(tmp_path / "missing"), raising=False)
    assert C("_perm_project")(H(WORKDIR=tmp_path, os=os)) == os.path.realpath(str(tmp_path))


# ---------- _perm_read_fs ----------

def test_perm_read_fs_valid_and_defaults(tmp_path):
    f = tmp_path / "p.json"
    f.write_text(_json.dumps({"projects": {"a": 1}}))
    r = C("_perm_read_fs")(H(_PERM_FILE=str(f), json=_json))
    assert r == {"projects": {"a": 1}, "version": 1}


def test_perm_read_fs_bad_projects_type_reset(tmp_path):
    f = tmp_path / "p.json"
    f.write_text(_json.dumps({"version": 3, "projects": [1]}))
    assert C("_perm_read_fs")(H(_PERM_FILE=str(f), json=_json)) == {"version": 3, "projects": {}}


@pytest.mark.parametrize("content", ["{not json", "[1,2]", '"str"'])
def test_perm_read_fs_corrupt_or_non_dict(tmp_path, content):
    f = tmp_path / "p.json"
    f.write_text(content)
    assert C("_perm_read_fs")(H(_PERM_FILE=str(f), json=_json)) == {"version": 1, "projects": {}}


def test_perm_read_fs_missing_file(tmp_path):
    assert C("_perm_read_fs")(H(_PERM_FILE=str(tmp_path / "nope"), json=_json)) == {"version": 1, "projects": {}}


# ---------- _ck_dir ----------

def test_ck_dir_creates_with_0700(tmp_path):
    d = str(tmp_path / "ck")
    assert C("_ck_dir")(H(_CK_DIR=d, os=os)) == d
    assert os.path.isdir(d)
    assert (os.stat(d).st_mode & 0o777) == 0o700


def test_ck_dir_fallback_when_unwritable(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    r = C("_ck_dir")(H(_CK_DIR=str(blocker / "sub"), os=os))
    assert r in ("/tmp/gama_checkpoints", "/tmp")


def test_ck_dir_last_resort_tmp():
    class BadOs:
        @staticmethod
        def makedirs(*a, **k):
            raise OSError("no")

    assert C("_ck_dir")(H(_CK_DIR="/x", os=BadOs)) == "/tmp"


# ---------- _eyes_put ----------

def test_eyes_put_stores_and_normalizes_node():
    latest = {}
    h = H(EYES_LATEST=latest, EYES_LOCK=threading.Lock(), time=H(time=lambda: 1000.0))
    C("_eyes_put")(h, "  NodeA ", b"abc", {"w": 3, "h": 4, "src": "cam"})
    assert latest["nodea"] == {"jpg": b"abc", "ts": 1000.0, "w": 3, "h": 4, "bytes": 3, "src": "cam"}


def test_eyes_put_defaults_and_empty_node():
    latest = {}
    h = H(EYES_LATEST=latest, EYES_LOCK=threading.Lock(), time=H(time=lambda: 5.0))
    C("_eyes_put")(h, None, None)
    e = latest["?"]
    assert (e["bytes"], e["src"], e["w"], e["h"]) == (0, "push", None, None)


def test_eyes_put_evicts_stale_nodes_boundary():
    latest = {"old": {"ts": 1000.0 - 301}, "edge": {"ts": 1000.0 - 300}}
    h = H(EYES_LATEST=latest, EYES_LOCK=threading.Lock(), time=H(time=lambda: 1000.0))
    C("_eyes_put")(h, "new", b"x")
    assert set(latest) == {"edge", "new"}


# ---------- _lsp_rn_root ----------

def _lsp_h(roots=("/tmp/ws",), deny=("/proc", "/sys")):
    return H(_LSP_DENY=deny, _LSP_RN_ROOTS=roots, _lsp_abs=lambda p: os.path.normpath(p) if p else None)


def test_lsp_rn_root_allows_root_and_child():
    h = _lsp_h()
    assert C("_lsp_rn_root")(h, "/tmp/ws") == ("/tmp/ws", "")
    assert C("_lsp_rn_root")(h, "/tmp/ws/a/b.py") == ("/tmp/ws/a/b.py", "")


def test_lsp_rn_root_prefix_sibling_rejected():
    r = C("_lsp_rn_root")(_lsp_h(), "/tmp/ws2/x")
    assert r[0] is None and "van dozvoljenih" in r[1]


def test_lsp_rn_root_denied_and_empty():
    r = C("_lsp_rn_root")(_lsp_h(roots=("/",)), "/proc/1/mem")
    assert r == (None, "zabranjen root: /proc")
    assert C("_lsp_rn_root")(_lsp_h(), "") == (None, "nema putanje")


# ---------- _dev_py_files ----------

def test_dev_py_files_skips_ignored_dirs(tmp_path):
    (tmp_path / "a.py").write_text("")
    (tmp_path / "b.txt").write_text("")
    for d in ("node_modules", ".git", "__pycache__", "venv"):
        (tmp_path / d).mkdir()
        (tmp_path / d / "x.py").write_text("")
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "c.py").write_text("")
    r = C("_dev_py_files")(H(os=os), str(tmp_path))
    assert sorted(os.path.basename(p) for p in r) == ["a.py", "c.py"]


def test_dev_py_files_limit(tmp_path):
    for i in range(10):
        (tmp_path / ("f%d.py" % i)).write_text("")
    assert len(C("_dev_py_files")(H(os=os), str(tmp_path), limit=3)) == 3
    assert C("_dev_py_files")(H(os=os), str(tmp_path), limit=0) == []


def test_dev_py_files_missing_dir_empty(tmp_path):
    assert C("_dev_py_files")(H(os=os), str(tmp_path / "nope")) == []


# ---------- _nt3_code_token_info ----------

def _tok_h(tokens, now=100.0):
    return H(_NT3_CODE_TOKENS=tokens, _NT3_CODE_TOK_LOCK=threading.Lock(), time=H(time=lambda: now))


def test_nt3_token_valid_increments_used():
    toks = {"t": {"exp": 200, "used": 1, "u": "x"}}
    r = C("_nt3_code_token_info")(_tok_h(toks), " t ")
    assert r == {"exp": 200, "used": 2, "u": "x"}
    assert toks["t"]["used"] == 2
    r["used"] = 99  # returned copy
    assert toks["t"]["used"] == 2


def test_nt3_token_expired_removed():
    toks = {"t": {"exp": 50}}
    assert C("_nt3_code_token_info")(_tok_h(toks), "t") is None
    assert "t" not in toks


def test_nt3_token_empty_unknown_and_nondict():
    toks = {"bad": "str"}
    f = C("_nt3_code_token_info")
    assert f(_tok_h(toks), "") is None
    assert f(_tok_h(toks), None) is None
    assert f(_tok_h(toks), "zzz") is None
    assert f(_tok_h(toks), "bad") is None
    assert "bad" not in toks


def test_nt3_token_exp_equal_now_still_valid():
    toks = {"t": {"exp": 100}}
    assert C("_nt3_code_token_info")(_tok_h(toks), "t")["used"] == 1


# ---------- _nt_proc_trim ----------

def test_nt_proc_trim_noop_at_200():
    procs = {i: {"t0": i, "status": "done"} for i in range(200)}
    C("_nt_proc_trim")(H(_PROCS=procs, _PROCS_LOCK=threading.Lock()))
    assert len(procs) == 200


def test_nt_proc_trim_drops_oldest_finished_keeps_running():
    procs = {i: {"t0": i, "status": "done"} for i in range(1, 206)}
    procs[1]["status"] = "running"  # oldest but running
    C("_nt_proc_trim")(H(_PROCS=procs, _PROCS_LOCK=threading.Lock()))
    assert len(procs) == 200
    assert 1 in procs
    assert all(k not in procs for k in (2, 3, 4, 5, 6))
    assert 7 in procs


def test_nt_proc_trim_all_running_untouched():
    procs = {i: {"t0": i, "status": "running"} for i in range(250)}
    C("_nt_proc_trim")(H(_PROCS=procs, _PROCS_LOCK=threading.Lock()))
    assert len(procs) == 250


def test_nt_proc_trim_swallows_errors():
    class BadLock:
        def __enter__(self):
            raise RuntimeError("x")

        def __exit__(self, *a):
            return False

    assert C("_nt_proc_trim")(H(_PROCS={}, _PROCS_LOCK=BadLock())) is None


# ---------- _sc_schema_bytes_total ----------

def _sc_h(cache, tools, now=1000.0):
    return H(_SC_SCHEMA_BYTES=cache, all_tools=tools, json=_json, time=H(time=lambda: now))


def test_sc_schema_computes_and_caches():
    cache = {}
    tools = [{"a": 1}, {"b": "č"}]
    exp = sum(len(_json.dumps(t, ensure_ascii=False)) for t in tools)
    assert C("_sc_schema_bytes_total")(_sc_h(cache, lambda: tools)) == exp
    assert cache == {"ts": 1000.0, "val": exp}


def test_sc_schema_uses_fresh_cache():
    def boom():
        raise AssertionError("must not be called")

    assert C("_sc_schema_bytes_total")(_sc_h({"ts": 970.0, "val": 77}, boom)) == 77


def test_sc_schema_stale_cache_recomputed_boundary():
    cache = {"ts": 940.0, "val": 77}
    r = C("_sc_schema_bytes_total")(_sc_h(cache, lambda: [{"k": 1}]))
    assert r == len('{"k": 1}') and cache["ts"] == 1000.0


def test_sc_schema_error_returns_old_value_without_cache_update():
    def boom():
        raise RuntimeError("x")

    cache = {"ts": 1.0, "val": 55}
    assert C("_sc_schema_bytes_total")(_sc_h(cache, boom)) == 55
    assert cache["ts"] == 1.0
    assert C("_sc_schema_bytes_total")(_sc_h({}, boom)) == 0


# ---------- _queue_save_all ----------

def test_queue_save_all_writes_atomically(tmp_path):
    f = tmp_path / "q.json"
    assert C("_queue_save_all")(H(_QUEUE_FILE=str(f), json=_json, os=os), {"a": ["č"]}) is True
    assert _json.loads(f.read_text(encoding="utf-8")) == {"a": ["č"]}
    assert not (tmp_path / "q.json.tmp").exists()
    assert (f.stat().st_mode & 0o777) == 0o600


def test_queue_save_all_failure_false(tmp_path):
    h = H(_QUEUE_FILE=str(tmp_path / "nodir" / "q.json"), json=_json, os=os)
    assert C("_queue_save_all")(h, {}) is False


def test_queue_save_all_unserializable_false(tmp_path):
    h = H(_QUEUE_FILE=str(tmp_path / "q.json"), json=_json, os=os)
    assert C("_queue_save_all")(h, {"a": object()}) is False


# ---------- _is_small_model ----------

@pytest.mark.parametrize("mid,exp", [
    ("remote1-ollama/qwen", True), ("gama-local-9b", True), ("vast-vl/x", True),
    ("ollama/qwen2.5:1.5b", True), ("x/llama-3b", True), ("x/model-0.5b", True),
    ("x/model-70b", False), ("anthropic/claude-sonnet", False),
    ("", False), (None, False), ("  ", False),
])
def test_is_small_model(mid, exp):
    assert C("_is_small_model")(H(_re=re), mid) is exp


def test_is_small_model_error_false():
    class BadRe:
        def search(self, *a):
            raise RuntimeError("x")

    assert C("_is_small_model")(H(_re=BadRe()), "x/foo") is False


# ---------- _ro_sql_readonly ----------

@pytest.mark.parametrize("q,exp", [
    ("SELECT 1", True), ("  select * from t", True), ("WITH a AS (select 1) select * from a", True),
    ("-- c\nSELECT 1", True), ("/* c */ SELECT 1", True), ("-- a\n/* b */\n-- c\nselect 1", True),
    ("DELETE FROM t", False), ("DROP TABLE t", False), ("/* SELECT */ DROP TABLE t", False),
    ("", False), ("UPDATE t SET a=1", False),
])
def test_ro_sql_readonly(q, exp):
    assert C("_ro_sql_readonly")(H(_re=re), {"query": q}) is exp


def test_ro_sql_readonly_no_args():
    assert C("_ro_sql_readonly")(H(_re=re), None) is False
    assert C("_ro_sql_readonly")(H(_re=re), {}) is False


# ---------- _tool_mode_current ----------

def _tm_h(v="", env=None, admin=True, lean=False):
    var = contextvars.ContextVar("tm_%d" % id(object()), default=v)
    return H(_TOOL_MODE_HIDDEN=("secret",), _TOOL_MODE_PUBLIC=("lean", "full"), _TOOL_MODE_V=var,
             _lean_tools_enabled=lambda m: lean, _tool_mode_admin=lambda: admin,
             _tool_mode_default=lambda: "full", _tool_mode_norm=lambda x: str(x or "").strip().lower(),
             os=types.SimpleNamespace(environ=env if env is not None else {}))


def test_tool_mode_contextvar_wins():
    assert C("_tool_mode_current")(_tm_h(v="lean")) == "lean"
    assert C("_tool_mode_current")(_tm_h(v="secret")) == "secret"


def test_tool_mode_env_used_and_hidden_gated():
    assert C("_tool_mode_current")(_tm_h(env={"GAMA_TOOL_MODE": "full"})) == "full"
    assert C("_tool_mode_current")(_tm_h(env={"GAMA_TOOL_MODE": "secret"}, admin=True)) == "secret"
    assert C("_tool_mode_current")(_tm_h(env={"GAMA_TOOL_MODE": "secret"}, admin=False)) == "full"


def test_tool_mode_auto_uses_lean_flag_and_model():
    seen = []
    h = _tm_h(env={"GAMA_TOOL_MODE": "auto"})
    h._lean_tools_enabled = lambda m: (seen.append(m), True)[1]
    assert C("_tool_mode_current")(h, model="m1") == "lean"
    assert seen == ["m1"]
    assert C("_tool_mode_current")(_tm_h(lean=False)) == "full"


# ---------- _shrink_b64 ----------

def test_shrink_b64_invalid_returns_input():
    assert C("_shrink_b64")(None, "not-base64-image!!") == "not-base64-image!!"
    assert C("_shrink_b64")(None, "") == ""


def test_shrink_b64_resizes_large_image():
    PIL = pytest.importorskip("PIL.Image")
    import base64
    import io
    buf = io.BytesIO()
    PIL.new("RGB", (400, 200), (255, 0, 0)).save(buf, "PNG")
    out = C("_shrink_b64")(None, base64.b64encode(buf.getvalue()).decode(), max_px=100)
    im = PIL.open(io.BytesIO(base64.b64decode(out)))
    assert im.format == "JPEG" and im.size == (100, 50)


def test_shrink_b64_small_image_not_upscaled():
    PIL = pytest.importorskip("PIL.Image")
    import base64
    import io
    buf = io.BytesIO()
    PIL.new("RGB", (20, 10)).save(buf, "PNG")
    out = C("_shrink_b64")(None, base64.b64encode(buf.getvalue()).decode())
    assert PIL.open(io.BytesIO(base64.b64decode(out))).size == (20, 10)


# ---------- _voice_lat_summary ----------

def test_voice_lat_summary_empty_and_unknown_kind():
    h = H(_VOICE_LAT={"stt": [(5, False)]})
    assert C("_voice_lat_summary")(h, "stt") == {"count": 0, "p50": None, "p95": None, "avg": None}
    assert C("_voice_lat_summary")(h, "zzz")["count"] == 0


def test_voice_lat_summary_stats_only_ok_entries():
    h = H(_VOICE_LAT={"tts": [(3.0, True), (1.0, True), (2.0, True), (999, False)]})
    assert C("_voice_lat_summary")(h, "tts") == {"count": 3, "p50": 2.0, "p95": 3.0, "avg": 2.0, "max": 3.0}


def test_voice_lat_summary_single_value():
    r = C("_voice_lat_summary")(H(_VOICE_LAT={"k": [(4.26, True)]}), "k")
    assert r == {"count": 1, "p50": 4.3, "p95": 4.3, "avg": 4.3, "max": 4.3}


def test_voice_lat_summary_malformed_returns_count_zero():
    assert C("_voice_lat_summary")(H(_VOICE_LAT={"k": [5]}), "k") == {"count": 0}


# ---------- wa_read ----------

class Resp:
    def __init__(self, ok=True, status=200, j=None):
        self.ok, self.status_code, self._j = ok, status, j

    def json(self):
        return self._j


def _wa_h(resp=None, exc=None, requests="auto"):
    calls = []

    def get(url, headers=None, params=None, timeout=None):
        calls.append((url, headers, params, timeout))
        if exc:
            raise exc
        return resp

    req = H(get=get) if requests == "auto" else requests
    return H(_wa_base=lambda: "http://wa", _wa_chatid=lambda n: "c" + n, _wa_headers=lambda: {"X": "1"},
             _wa_session=lambda: "sess", requests=req), calls


def test_wa_read_requests_missing():
    h, _ = _wa_h(requests=None)
    assert C("wa_read")(h, "1") == {"ok": False, "err": "requests is not installed"}


def test_wa_read_success_and_request_shape():
    h, calls = _wa_h(Resp(j=[{"timestamp": 1, "fromMe": 1, "body": "a", "extra": 1}, {"timestamp": 2, "body": "b"}]))
    r = C("wa_read")(h, "385", limit="5")
    assert r == {"ok": True, "count": 2, "messages": [{"ts": 1, "fromMe": True, "body": "a"},
                                                      {"ts": 2, "fromMe": False, "body": "b"}]}
    assert calls == [("http://wa/api/sess/chats/c385/messages", {"X": "1"},
                      {"limit": 5, "downloadMedia": "false"}, 20)]


def test_wa_read_null_json_is_empty():
    h, _ = _wa_h(Resp(j=None))
    assert C("wa_read")(h, "1") == {"ok": True, "count": 0, "messages": []}


def test_wa_read_http_error_and_exception():
    h, _ = _wa_h(Resp(ok=False, status=503))
    assert C("wa_read")(h, "1") == {"ok": False, "err": "http 503"}
    h, _ = _wa_h(exc=RuntimeError("boom"))
    assert C("wa_read")(h, "1") == {"ok": False, "err": "wa_read: boom"}
    h, _ = _wa_h(Resp(j=[]))
    assert C("wa_read")(h, "1", limit="abc")["err"].startswith("wa_read:")


# ---------- try_fast_fetch ----------

_URL_RE = re.compile(r"https?://[^\s,;'\")]+")
_FETCH_ACT = re.compile(r"\b(dohvati|provjeri|procitaj|fetch|curl)\b", re.I)


def _ff_h(result=None, exc=None):
    calls = []

    def wf(url, limit=None):
        calls.append((url, limit))
        if exc:
            raise exc
        return result

    return H(_FETCH_ACT=_FETCH_ACT, _URL_RE=_URL_RE, web_fetch=wf), calls


def test_try_fast_fetch_no_url_or_no_action_none():
    h, calls = _ff_h({"ok": True})
    assert C("try_fast_fetch")(h, "fetch something") is None
    assert C("try_fast_fetch")(h, "see https://example.com") is None
    assert C("try_fast_fetch")(h, None) is None
    assert calls == []


def test_try_fast_fetch_success_truncates_text():
    h, calls = _ff_h({"ok": True, "text": "x" * 5000})
    r = C("try_fast_fetch")(h, "Fetch https://example.com/a now")
    assert calls == [("https://example.com/a", 4000)]
    assert r["ok"] is True and r["steps"] == 0 and r["fastpath"] == "fetch"
    assert r["say"] == "**https://example.com/a**\n```\n%s\n```" % ("x" * 2500)


def test_try_fast_fetch_failure_message_truncated():
    h, _ = _ff_h({"ok": False, "err": "e" * 500})
    r = C("try_fast_fetch")(h, "curl https://example.com")
    assert r["ok"] is False and r["fastpath"] == "fetch"
    assert r["say"] == "Cannot fetch https://example.com: " + "e" * 200


def test_try_fast_fetch_exception_returns_none():
    h, _ = _ff_h(exc=RuntimeError("x"))
    assert C("try_fast_fetch")(h, "fetch https://example.com") is None


# ---------- _recall_entity ----------

def _re_h(stop=("sta", "znamo")):
    return H(_RECALL_STOP=set(stop), _folda=lambda s: s, re=re)


def test_recall_entity_extracts_entity():
    assert C("_recall_entity")(_re_h(), "šta znamo o Gemini Live?") == "Gemini Live"
    assert C("_recall_entity")(_re_h(), "Podsjeti me na projekt Alfa") == "projekt Alfa"


def test_recall_entity_strips_trailing_clause_and_stopwords():
    assert C("_recall_entity")(_re_h(), "o Gemini Live, ako nema reci iskreno") == "Gemini Live"
    assert C("_recall_entity")(_re_h(), "about Redis sta znamo") == "Redis"


def test_recall_entity_empty_and_cap():
    assert C("_recall_entity")(_re_h(), None) == ""
    assert C("_recall_entity")(_re_h(), "   ") == ""
    assert len(C("_recall_entity")(_re_h(), " ".join(["word"] * 100))) == 120


# ---------- _looks_compound ----------

def _lc_h():
    return H(_COMPOUND_VERBS=("dohvati", "napravi", "provjeri"), _folda=lambda s: s, _re=re)


@pytest.mark.parametrize("t,exp", [
    ("dohvati stranicu", False), ("dohvati pa napravi", True), ("(1) a (2) b", True),
    ("1) a 2) b", True), ("a, b, c, d", True), ("a, b, c", False), ("a; b; c", True),
    ("a; b", False), ("", False), (None, False),
])
def test_looks_compound(t, exp):
    assert C("_looks_compound")(_lc_h(), t) is exp


# ---------- _strip_meta ----------

_META_RE = re.compile(r"^\s*(?:let me|now i|i need to|okay,? i)", re.I)


def test_strip_meta_removes_meta_lines():
    s = "Let me check\nAnswer 1\nNow I have it\nAnswer 2"
    assert C("_strip_meta")(H(_META_RE=_META_RE), s) == "Answer 1\nAnswer 2"


def test_strip_meta_all_meta_fallback_and_empty():
    r = C("_strip_meta")(H(_META_RE=_META_RE), "Let me think")
    assert r.startswith("Nisam stigao")
    assert C("_strip_meta")(H(_META_RE=_META_RE), "") == ""
    assert C("_strip_meta")(H(_META_RE=_META_RE), None) == ""


def test_strip_meta_regex_error_returns_original():
    class Bad:
        def match(self, s):
            raise RuntimeError("x")

    assert C("_strip_meta")(H(_META_RE=Bad()), "abc") == "abc"


# ---------- _install_faulthandler ----------

def test_install_faulthandler_true_main_thread():
    import faulthandler
    was = faulthandler.is_enabled()
    try:
        assert C("_install_faulthandler")(H(threading=threading)) is True
        assert faulthandler.is_enabled()
    finally:
        if not was:
            faulthandler.disable()


def test_install_faulthandler_non_main_thread_still_true():
    import faulthandler
    was = faulthandler.is_enabled()
    fake = H(current_thread=lambda: object(), main_thread=lambda: None)
    try:
        assert C("_install_faulthandler")(H(threading=fake)) is True
    finally:
        if not was:
            faulthandler.disable()


# ---------- bus_send ----------

def test_bus_send_not_configured():
    for cfg in ({}, {"bus_url": "http://b"}, {"bus_secret": "s"}):
        assert C("bus_send")(H(CONFIG=cfg, json=_json), "hi") == {"ok": False, "err": "bus not configured"}


def test_bus_send_posts_payload(monkeypatch):
    import urllib.request
    seen = {}

    class R:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b'{"ok": true, "id": 1}'

    def fake_urlopen(req, timeout=None):
        seen["url"], seen["data"], seen["timeout"] = req.full_url, req.data, timeout
        return R()

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    h = H(CONFIG={"bus_url": "http://b/", "bus_secret": "s"}, json=_json)
    assert C("bus_send")(h, "hi", kind="k", to="t") == {"ok": True, "id": 1}
    assert seen["url"] == "http://b/send" and seen["timeout"] == 10
    assert _json.loads(seen["data"]) == {"secret": "s", "to": "t", "from": "harness@kuca", "text": "hi", "kind": "k"}


def test_bus_send_network_error(monkeypatch):
    import urllib.request

    def boom(*a, **k):
        raise OSError("down")

    monkeypatch.setattr(urllib.request, "urlopen", boom)
    r = C("bus_send")(H(CONFIG={"bus_url": "http://b", "bus_secret": "s"}, json=_json), "x")
    assert r == {"ok": False, "err": "down"}


# ---------- _gate_weaker ----------

def test_gate_weaker_rank_comparison():
    f = C("_gate_weaker")
    assert f(None, {}, 1) is True  # no gates -> rank 0 < 1
    assert f(None, {"gates": [{"rank": 3}, {"rank": 1}, "junk"]}, 4) is True
    assert f(None, {"gates": [{"rank": 3}]}, 3) is False
    assert f(None, {"gate_rank": 5}, 5) is False
    assert f(None, {"gate_rank": 5}, 6) is True


def test_gate_weaker_bad_input_false():
    f = C("_gate_weaker")
    assert f(None, {"gates": [{"rank": "x"}]}, 1) is False
    assert f(None, {}, "abc") is False


def test_gate_weaker_named_gate_uses_truth_rank():
    truth = pytest.importorskip("gama_truth")
    r = int(truth.rank_of("nonexistent-gate-name"))
    f = C("_gate_weaker")
    assert f(None, {"gate": "nonexistent-gate-name"}, r + 1) is True
    assert f(None, {"gate": "nonexistent-gate-name"}, r) is False


# ---------- _fleet_thumb_path ----------

def _ft_h(d):
    return H(_FLEET_THUMB_DIR=str(d), _FLEET_THUMB_RE=re.compile(r"^[a-z0-9-]+$"), os=os)


def test_fleet_thumb_path_finds_png_then_jpg(tmp_path):
    (tmp_path / "n1.jpg").write_bytes(b"j")
    assert C("_fleet_thumb_path")(_ft_h(tmp_path), " N1 ") == os.path.realpath(str(tmp_path / "n1.jpg"))
    (tmp_path / "n1.png").write_bytes(b"p")
    assert C("_fleet_thumb_path")(_ft_h(tmp_path), "n1").endswith("n1.png")


@pytest.mark.parametrize("node", ["", None, "../x", "a/b", "a.b", "a b", "missing"])
def test_fleet_thumb_path_rejects(tmp_path, node):
    (tmp_path / "x.png").write_bytes(b"p")
    assert C("_fleet_thumb_path")(_ft_h(tmp_path), node) is None


def test_fleet_thumb_path_symlink_escape_blocked(tmp_path):
    outside = tmp_path / "outside.png"
    outside.write_bytes(b"o")
    d = tmp_path / "thumbs"
    d.mkdir()
    os.symlink(str(outside), str(d / "evil.png"))
    assert C("_fleet_thumb_path")(_ft_h(d), "evil") is None
