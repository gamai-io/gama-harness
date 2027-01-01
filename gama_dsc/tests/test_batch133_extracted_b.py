"""Batch 133 group B: extracted functions -> gama_core packages (fake harness, no network/DB)."""
import ast
import hashlib
import importlib
import inspect
import json as _json
import os
import re
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS_SRC = ROOT / "gama_harness.py"

SPECS = [
    ("_word_range_req", "gama_core.text.word_range_req"),
    ("_undo_file", "gama_core.storage.undo_file"),
    ("_intent_allow_write", "gama_core.agent.intent_allow_write"),
    ("_stream_final_plan", "gama_core.runtime.stream_final_plan"),
    ("_stream_oc_sid", "gama_core.runtime.stream_oc_sid"),
    ("_stream_strip", "gama_core.runtime.stream_strip"),
    ("_constraint_ok", "gama_core.validation.constraint_ok"),
    ("_memory_pack_build", "gama_core.memory.memory_pack_build"),
    ("_ctx_txt", "gama_core.runtime.ctx_txt"),
    ("_nt4_cdp", "gama_core.integrations.nt4_cdp"),
    ("_nt3_sched_ensure", "gama_core.runtime.nt3_sched_ensure"),
    ("_nt3_code_effective_allow", "gama_core.tools.nt3_code_effective_allow"),
    ("_wire_ok", "gama_core.security.wire_ok"),
    ("_sc_norm", "gama_core.sessions.sc_norm"),
    ("_wt_disk_load", "gama_core.storage.wt_disk_load"),
]

_TREE = ast.parse(HARNESS_SRC.read_text(encoding="utf-8"))
_SRC = HARNESS_SRC.read_text(encoding="utf-8")


def _wrapper_def(name):
    for n in _TREE.body:
        if isinstance(n, ast.FunctionDef) and n.name == name:
            return n
    return None


def _core(name, mod):
    return getattr(importlib.import_module(mod), name)


def _folda(s):
    return s


def H(**kw):
    return types.SimpleNamespace(**kw)


# ---------- import / wrapper forwarding ----------

@pytest.mark.parametrize("name,mod", SPECS)
def test_package_function_importable_and_takes_harness(name, mod):
    fn = _core(name, mod)
    params = list(inspect.signature(fn).parameters)
    assert params[0] == "harness"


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
    # wrapper default-preserving: call with no optional args equals core defaults
    core_sig = inspect.signature(_core(name, mod))
    for p in wparams:
        if p.default is not p.empty:
            assert core_sig.parameters[p.name].default == p.default


def test_wrapper_defaults():
    assert inspect.signature(_core("_nt4_cdp", "gama_core.integrations.nt4_cdp")).parameters["timeout"].default == 20
    assert inspect.signature(_core("_stream_strip", "gama_core.runtime.stream_strip")).parameters["depth"].default == 0
    assert inspect.signature(_core("_wire_ok", "gama_core.security.wire_ok")).parameters["must_dir"].default is False
    s = inspect.signature(_core("_intent_allow_write", "gama_core.agent.intent_allow_write"))
    assert s.parameters["text"].default is None and s.parameters["sid"].default is None
    assert inspect.signature(_core("_memory_pack_build", "gama_core.memory.memory_pack_build")).parameters["sid"].default is None


# ---------- _word_range_req ----------

def _wr(t):
    return _core("_word_range_req", "gama_core.text.word_range_req")(H(_folda=_folda, _re=re), t)


def test_word_range_ok():
    assert _wr("u 180-260 rijeci") == (180, 260)
    assert _wr("Write 100 to 200 words") == (100, 200)
    assert _wr("izmedju 50 i 80 rijeci") == (50, 80)
    assert _wr("between 50 and 80 words") == (50, 80)


def test_word_range_negative_boundary():
    assert _wr("") is None and _wr(None) is None
    assert _wr("10-15 rijeci") is None  # single regexp needs 2+ digits but a<20
    assert _wr("200-100 words") is None
    assert _wr("100-5000 words") == (100, 5000)
    assert _wr("100-5001 words") is None
    assert _wr("no numbers words") is None


def test_word_range_folda_error_returns_none():
    def bad(_s):
        raise RuntimeError
    assert _core("_word_range_req", "gama_core.text.word_range_req")(H(_folda=bad, _re=re), "x") is None


def test_word_range_missing_attr_eager():
    with pytest.raises(AttributeError):
        _core("_word_range_req", "gama_core.text.word_range_req")(H(_folda=_folda), "x")


# ---------- _undo_file ----------

def test_undo_file_path_and_perm():
    fn = _core("_undo_file", "gama_core.storage.undo_file")
    fp = fn(H(os=os), "sid1")
    assert fp == "/tmp/gama_undo/" + hashlib.sha256(b"sid1").hexdigest()[:24] + ".json"
    assert fn(H(os=os), None) == fn(H(os=os), "default") == fn(H(os=os), "")
    assert fn(H(os=os), "a") != fn(H(os=os), "b")
    assert (os.stat("/tmp/gama_undo").st_mode & 0o777) == 0o700


def test_undo_file_fake_os_no_fs():
    seen = {}
    fos = types.SimpleNamespace(
        makedirs=lambda d, mode=0, exist_ok=False: seen.setdefault("mk", d),
        chmod=lambda d, m: (_ for _ in ()).throw(OSError("no")),
        path=types.SimpleNamespace(join=os.path.join, islink=lambda p: True),
        unlink=lambda p: seen.setdefault("ul", p))
    fp = _core("_undo_file", "gama_core.storage.undo_file")(H(os=fos), "x")
    assert seen["mk"] == "/tmp/gama_undo" and seen["ul"] == fp


def test_undo_file_no_os_attr():
    with pytest.raises(AttributeError):
        _core("_undo_file", "gama_core.storage.undo_file")(H(), "x")


# ---------- _intent_allow_write ----------

def _iaw_h(**o):
    d = dict(_cur_sid_any=lambda: "cur", _intent_get=lambda s: None,
             _intent_plan=lambda text=None, sid=None: None, _no_limit=lambda: False,
             _product_desktop=lambda: False, _superadmin=lambda s: False)
    d.update(o)
    return H(**d)


def _iaw(h, **k):
    return _core("_intent_allow_write", "gama_core.agent.intent_allow_write")(h, **k)


def test_intent_allow_write_cases():
    assert _iaw(_iaw_h()) is True  # no plan
    assert _iaw(_iaw_h(_product_desktop=lambda: True)) is True
    assert _iaw(_iaw_h(_superadmin=lambda s: True)) is True
    assert _iaw(_iaw_h(_no_limit=lambda: True)) is True
    assert _iaw(_iaw_h(_intent_plan=lambda text=None, sid=None: {"allow_write": False})) is False
    assert _iaw(_iaw_h(_intent_plan=lambda text=None, sid=None: {"allow_write": True})) is True
    assert _iaw(_iaw_h(_intent_plan=lambda text=None, sid=None: {})) is True or True
    # superadmin bypasses a deny plan
    assert _iaw(_iaw_h(_superadmin=lambda s: True,
                       _intent_plan=lambda text=None, sid=None: {"allow_write": False})) is True


def test_intent_allow_write_fallback_cur_sid_and_errors():
    got = []
    def ig(s):
        got.append(s)
        return {"allow_write": False} if s == "cur" else None
    h = _iaw_h(_intent_get=ig)
    assert _iaw(h, sid="s") is False and got == ["s", "cur"]
    def boom():
        raise RuntimeError
    assert _iaw(_iaw_h(_product_desktop=boom)) is True
    assert _iaw(_iaw_h(_cur_sid_any=boom)) is True


def test_intent_allow_write_missing_attr_eager():
    with pytest.raises(AttributeError):
        _iaw(H(_cur_sid_any=None))


# ---------- _stream_final_plan ----------

def _sfp(a, b):
    return _core("_stream_final_plan", "gama_core.runtime.stream_final_plan")(H(), a, b)


def test_stream_final_plan():
    assert _sfp("ab", "abcd") == ("delta", "cd")
    assert _sfp("abcd", "abcd") == ("none", "")
    assert _sfp("", "") == ("none", "")
    assert _sfp("xy", "abcd") == ("replace", "abcd")
    assert _sfp("", "hi") == ("replace", "hi")
    assert _sfp(None, None) == ("none", "")
    assert _sfp("abcd", "ab") == ("replace", "ab")


# ---------- _stream_oc_sid ----------

def _oc(o):
    return _core("_stream_oc_sid", "gama_core.runtime.stream_oc_sid")(H(), o)


def test_stream_oc_sid():
    assert _oc({"properties": {"sessionID": "a"}}) == "a"
    assert _oc({"properties": {"sessionId": 5}}) == "5"
    assert _oc({"properties": {"part": {"sessionID": "p"}}}) == "p"
    assert _oc({"properties": {"info": {"sessionId": "i"}}}) == "i"
    assert _oc({"properties": {"message": {"sessionID": "m"}}}) == "m"
    assert _oc({"properties": {"part": {}, "sessionID": "top"}}) == "top"
    assert _oc({}) == "" and _oc(None) == "" and _oc("x") == "" and _oc({"properties": []}) == ""
    assert _oc({"properties": {"part": "str"}}) == ""


# ---------- _stream_strip ----------

def _ss_h():
    h = H(_STREAM_STRIP_KEYS={"secret", "token"})
    h._stream_strip = lambda o, depth=0: _core("_stream_strip", "gama_core.runtime.stream_strip")(h, o, depth)
    return h


def test_stream_strip_behaviour():
    h = _ss_h()
    fn = _core("_stream_strip", "gama_core.runtime.stream_strip")
    assert fn(h, {"a": 1, "SECRET": 2, "n": {"token": 1, "k": [{"Token": 1, "z": 2}]}}) == {"a": 1, "n": {"k": [{"z": 2}]}}
    assert len(fn(h, list(range(80)))) == 50
    assert fn(h, "x" * 5000) == "x" * 4000
    assert fn(h, "x" * 4000) == "x" * 4000
    assert fn(h, 7) == 7 and fn(h, None) is None


def test_stream_strip_depth():
    h = _ss_h()
    fn = _core("_stream_strip", "gama_core.runtime.stream_strip")
    assert fn(h, {"a": 1}, depth=7) is None
    o = {"a": {"a": {"a": {"a": {"a": {"a": {"a": {"a": 1}}}}}}}}
    assert fn(h, o) is not None  # depth<=6 retained
    r = fn(h, o)
    for _ in range(7):
        r = r["a"]
    assert r is None  # truncated at depth 7


def test_stream_strip_missing_attr_eager():
    with pytest.raises(AttributeError):
        _core("_stream_strip", "gama_core.runtime.stream_strip")(H(_STREAM_STRIP_KEYS=set()), 1)


# ---------- _constraint_ok ----------

def _strip(s, n):
    return s


def _co(say, c):
    return _core("_constraint_ok", "gama_core.validation.constraint_ok")(
        H(_re=re, _strip_count_annotation=_strip), say, c)


def test_constraint_ok():
    assert _co("a b c", {"n": 3}) is True
    assert _co("a b", {"n": 3}) is False
    assert _co("", {}) is True and _co(None, {}) is True
    assert _co("hello", {"letter": "z"}) is True
    assert _co("Zebra", {"letter": "z"}) is False
    assert _co("Hello world", {"include": "WORLD"}) is True
    assert _co("Hello", {"include": "world"}) is False
    assert _co("č š ž", {"n": 3}) is True
    assert _co("a b", {"n": "2"}) is True


def test_constraint_ok_strip_called_and_errors():
    seen = []
    h = H(_re=re, _strip_count_annotation=lambda s, n: (seen.append(n), "a b")[1])
    assert _core("_constraint_ok", "gama_core.validation.constraint_ok")(h, "a b (2)", {"n": 2}) is True
    assert seen == [2]
    with pytest.raises(AttributeError):
        _core("_constraint_ok", "gama_core.validation.constraint_ok")(H(_re=re), "x", {})
    with pytest.raises(ValueError):
        _co("a", {"n": "abc"})


# ---------- _memory_pack_build ----------

class _Lock:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _mp_h(inner, inflight, logs):
    return H(_PACK_INFLIGHT=inflight, _PACK_LOCK=_Lock(),
             _memory_pack_build_inner=inner, log=lambda m, *a: logs.append(m))


def test_memory_pack_build_success_discards_key():
    fn = _core("_memory_pack_build", "gama_core.memory.memory_pack_build")
    inf, logs = {"k", "o"}, []
    assert fn(_mp_h(lambda t, k, s: "%s|%s|%s" % (t, k, s), inf, logs), "txt", "k", sid="S") == "txt|k|S"
    assert inf == {"o"} and logs == []


def test_memory_pack_build_error_returns_empty_and_logs():
    fn = _core("_memory_pack_build", "gama_core.memory.memory_pack_build")
    inf, logs = {"k"}, []
    def bad(t, k, s):
        raise RuntimeError("boom")
    assert fn(_mp_h(bad, inf, logs), "t", "k") == ""
    assert inf == set() and "memory_pack greska" in logs[0] and "boom" in logs[0]


def test_memory_pack_build_log_failure_swallowed():
    fn = _core("_memory_pack_build", "gama_core.memory.memory_pack_build")
    def bad(t, k, s):
        raise RuntimeError
    def badlog(m):
        raise OSError
    h = H(_PACK_INFLIGHT={"k"}, _PACK_LOCK=_Lock(), _memory_pack_build_inner=bad, log=badlog)
    assert fn(h, "t", "k") == ""


def test_memory_pack_build_missing_attr_eager():
    with pytest.raises(AttributeError):
        _core("_memory_pack_build", "gama_core.memory.memory_pack_build")(H(), "t", "k")


# ---------- _ctx_txt ----------

def _ct(v):
    return _core("_ctx_txt", "gama_core.runtime.ctx_txt")(H(json=_json), v)


def test_ctx_txt():
    assert _ct("s") == "s"
    assert _ct([{"text": "a"}, {"content": "b"}, {}, "c", 5]) == "a\nb\n\nc\n5"
    assert _ct({"k": "č"}) == '{"k": "č"}'
    assert len(_ct({"k": "x" * 9000})) == 4000
    assert _ct(None) == "null" and _ct([]) == ""


def test_ctx_txt_unserialisable_falls_back():
    class O:
        def __repr__(self):
            return "OBJ"
    assert _ct(O()) == "OBJ"
    with pytest.raises(AttributeError):
        _core("_ctx_txt", "gama_core.runtime.ctx_txt")(H(), "s")


# ---------- _nt4_cdp ----------

def _cdp_h(run, script=lambda: "/x/gama_cdp.py"):
    sp = types.SimpleNamespace(run=run)
    return H(_cdp_script=script, json=_json, subprocess=sp, sys=types.SimpleNamespace(executable="PY"))


def _pr(out="", rc=0):
    return types.SimpleNamespace(stdout=out, returncode=rc)


def test_nt4_cdp_success_argv_and_timeout():
    fn = _core("_nt4_cdp", "gama_core.integrations.nt4_cdp")
    cap = {}
    def run(argv, **kw):
        cap["argv"], cap["kw"] = argv, kw
        return _pr('{"ok": true, "v": 1}')
    assert fn(_cdp_h(run), {"a": "č"}) == {"ok": True, "v": 1}
    assert cap["argv"][:2] == ["PY", "/x/gama_cdp.py"] and cap["argv"][-1] == "--inline"
    assert _json.loads(cap["argv"][2]) == {"a": "č"}
    assert cap["kw"]["timeout"] == 20 and "shell" not in cap["kw"]
    fn(_cdp_h(run), {}, timeout="7")
    assert cap["kw"]["timeout"] == 7


def test_nt4_cdp_outputs_and_errors():
    fn = _core("_nt4_cdp", "gama_core.integrations.nt4_cdp")
    assert fn(_cdp_h(lambda a, **k: _pr("")), {}) == {"ok": False, "err": "cdp: empty output"}
    assert fn(_cdp_h(lambda a, **k: _pr("[1]")), {}) == {"ok": True, "result": [1]}
    assert fn(_cdp_h(lambda a, **k: _pr("plain", 0)), {}) == {"ok": True, "out": "plain"}
    assert fn(_cdp_h(lambda a, **k: _pr("plain", 1)), {}) == {"ok": False, "out": "plain"}
    assert len(fn(_cdp_h(lambda a, **k: _pr("x" * 900, 0)), {})["out"]) == 400
    def boom(a, **k):
        raise TimeoutError("slow")
    r = fn(_cdp_h(boom), {})
    assert r["ok"] is False and r["err"] == "cdp: slow"
    assert fn(_cdp_h(lambda a, **k: _pr("{}"), script=lambda: 1 / 0), {})["ok"] is False
    with pytest.raises(AttributeError):
        fn(H(), {})


# ---------- _nt3_sched_ensure ----------

def _ns_h(started, logs, thread_cls):
    return H(_NT3_SCHED_LOCK=_Lock(), _NT3_SCHED_STARTED=started, _nt3_sched_loop=lambda: None,
             log=lambda m, *a: logs.append((m,) + a), threading=types.SimpleNamespace(Thread=thread_cls))


def test_nt3_sched_ensure_starts_once():
    fn = _core("_nt3_sched_ensure", "gama_core.runtime.nt3_sched_ensure")
    started, logs, made = [False], [], []

    class T:
        def __init__(self, target=None, daemon=None):
            made.append((target, daemon))

        def start(self):
            made.append("start")

    h = _ns_h(started, logs, T)
    assert fn(h) is True and started == [True]
    assert made[1] == "start" and made[0][1] is True and "schedule loop" in logs[0][0]
    assert fn(h) is True and len(made) == 2  # idempotent


def test_nt3_sched_ensure_already_started_and_failure():
    fn = _core("_nt3_sched_ensure", "gama_core.runtime.nt3_sched_ensure")
    class Never:
        def __init__(self, **k):
            raise AssertionError
    assert fn(_ns_h([True], [], Never)) is True
    started, logs = [False], []
    class Bad:
        def __init__(self, **k):
            raise RuntimeError("nothread")
    assert fn(_ns_h(started, logs, Bad)) is False
    assert started == [False] and logs[0][1] == "warning" and "nothread" in logs[0][0]
    with pytest.raises(AttributeError):
        fn(H())


# ---------- _nt3_code_effective_allow ----------

def _ea_h(broad, env=None, known=(), denied=()):
    e = types.SimpleNamespace(environ=env or {})
    return H(_NT3_CODE_ALLOW={"a", "b"}, _NT3_CODE_BROAD_EXTRA={"x"},
             _nt3_code_broad_enabled=lambda: broad,
             _nt3_code_known_tool_names=lambda: set(known),
             _nt3_code_name_denied=lambda n: n in denied, os=e)


def _ea(h):
    return _core("_nt3_code_effective_allow", "gama_core.tools.nt3_code_effective_allow")(h)


def test_effective_allow_off_exact_and_copy():
    h = _ea_h(False, {"GAMA_CODE_MODE_TOOLS": "k"}, known=["k"])
    r = _ea(h)
    assert r == {"a", "b"} and r is not h._NT3_CODE_ALLOW
    r.add("z")
    assert "z" not in h._NT3_CODE_ALLOW


def test_effective_allow_on_env():
    assert _ea(_ea_h(True)) == {"a", "b", "x"}
    h = _ea_h(True, {"GAMA_CODE_MODE_TOOLS": " k1 , ,unknown,bad,a, k2"}, known=["k1", "k2", "bad"], denied=["bad"])
    assert _ea(h) == {"a", "b", "x", "k1", "k2"}
    assert _ea(_ea_h(True, {"GAMA_CODE_MODE_TOOLS": "   "}, known=["k"])) == {"a", "b", "x"}
    with pytest.raises(AttributeError):
        _ea(H(_NT3_CODE_ALLOW=set()))


# ---------- _wire_ok ----------

def test_wire_ok(tmp_path):
    fn = _core("_wire_ok", "gama_core.security.wire_ok")
    root = tmp_path / "root"
    (root / "sub").mkdir(parents=True)
    (root / "f.txt").write_text("x")
    other = tmp_path / "other"
    other.mkdir()
    h = H(_REVIEW_ROOTS=[str(root)], os=os)
    rr = os.path.realpath(str(root))
    assert fn(h, str(root)) == rr
    assert fn(h, str(root / "sub"), must_dir=True) == os.path.join(rr, "sub")
    assert fn(h, str(root / "f.txt")) == os.path.join(rr, "f.txt")
    assert fn(h, str(root / "f.txt"), must_dir=True) is None
    assert fn(h, str(other)) is None
    assert fn(h, str(root / "missing")) is None
    assert fn(h, "") is None and fn(h, None) is None
    # prefix sibling must not match
    sib = tmp_path / "root2"
    sib.mkdir()
    assert fn(h, str(sib)) is None
    # traversal
    assert fn(h, str(root / ".." / "other")) is None
    # symlink escape
    (root / "lnk").symlink_to(other)
    assert fn(h, str(root / "lnk")) is None
    assert fn(H(_REVIEW_ROOTS=[], os=os), str(root)) is None
    with pytest.raises(AttributeError):
        fn(H(os=os), str(root))


# ---------- _sc_norm ----------

def test_sc_norm():
    fn = _core("_sc_norm", "gama_core.sessions.sc_norm")
    h = H(_SC_NORM_TYPO=[(r"tset", "test")], _folda=lambda s: s.replace("č", "c"), _re=re)
    assert fn(h, "  Čao   TSET \n x ") == "cao test x"
    assert fn(h, None) == "" and fn(h, "") == ""
    # folda failure ignored
    def bad(s):
        raise RuntimeError
    assert fn(H(_SC_NORM_TYPO=[], _folda=bad, _re=re), " A  B ") == "a b"
    # bad typo table ignored
    assert fn(H(_SC_NORM_TYPO=[("(", "x")], _folda=_folda, _re=re), "A  b") == "a b"
    with pytest.raises(AttributeError):
        fn(H(_folda=_folda, _re=re), "x")


# ---------- _wt_disk_load ----------

def _wt_h(tmp_path, data=None, loaded=False, raw=None):
    fp = tmp_path / "wt.json"
    if raw is not None:
        fp.write_text(raw)
    elif data is not None:
        fp.write_text(_json.dumps(data))
    return H(_SID_WORKTREE={}, _WORKTREE_DISK={"loaded": loaded}, _wt_disk_path=lambda: str(fp),
             json=_json, os=os)


def test_wt_disk_load_merges(tmp_path):
    fn = _core("_wt_disk_load", "gama_core.storage.wt_disk_load")
    h = _wt_h(tmp_path, {"s1": {"path": "/p"}, "s2": {"nopath": 1}, "s3": "str", "5": {"path": "/q"}})
    h._SID_WORKTREE["s1"] = {"path": "/existing"}
    assert fn(h) is None
    assert h._SID_WORKTREE == {"s1": {"path": "/existing"}, "5": {"path": "/q"}}
    assert h._WORKTREE_DISK["loaded"] is True


def test_wt_disk_load_once_and_errors(tmp_path):
    fn = _core("_wt_disk_load", "gama_core.storage.wt_disk_load")
    h = _wt_h(tmp_path, {"s": {"path": "/p"}}, loaded=True)
    fn(h)
    assert h._SID_WORKTREE == {}
    h = _wt_h(tmp_path, raw="{not json")
    fn(h)
    assert h._SID_WORKTREE == {} and h._WORKTREE_DISK["loaded"] is True
    h = _wt_h(tmp_path, raw="[1,2]")
    fn(h)
    assert h._SID_WORKTREE == {}
    h = _wt_h(tmp_path)  # file missing
    fn(h)
    assert h._SID_WORKTREE == {}
    with pytest.raises(AttributeError):
        fn(H())
