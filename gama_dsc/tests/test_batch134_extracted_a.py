"""Batch 134 group A: wrapper forwarding (static AST) and package behavior with fakes.

No network, DB, mail or destructive operations; temp dirs / fakes only.
"""
import ast
import contextvars
import inspect
import json
import os
import threading
import time
import types
from importlib import import_module
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS_TREE = ast.parse((ROOT / "gama_harness.py").read_text(encoding="utf-8"))
NODEF = inspect.Parameter.empty

SPEC = {
    "_get_cur_text_strict": ("gama_core.runtime.get_cur_text_strict", []),
    "_token_admin_ok": ("gama_core.security.token_admin_ok", [("tok", None)]),
    "_bench_sid_note": ("gama_core.runtime.bench_sid_note", [("sid", NODEF)]),
    "_arg_gate": ("gama_core.runtime.arg_gate", [("name", NODEF), ("args", NODEF)]),
    "_tool_mode_default": ("gama_core.tools.tool_mode_default", []),
    "_tool_diff_hunks": ("gama_core.text.tool_diff_hunks", [("args", NODEF)]),
    "_ct_new_request": ("gama_core.storage.ct_new_request", [("sid", "")]),
    "_ct_index_maybe_save": ("gama_core.storage.ct_index_maybe_save", [("delay", 1.5)]),
    "checkpoint_restore": ("gama_core.storage.checkpoint_restore", [("cid", None)]),
    "_score_hit": ("gama_core.memory.score_hit", [("it", NODEF), ("terms", NODEF)]),
    "_env_key": ("gama_core.llm.env_key", [("name", NODEF)]),
    "gw_llm": ("gama_core.llm.gw_llm", [("prompt", NODEF)]),
    "_is_opencode_escalation": ("gama_core.validation.is_opencode_escalation", [("out", NODEF)]),
    "_traj_verdict_sets": ("gama_core.validation.traj_verdict_sets", [("traj", NODEF)]),
    "_cost_blocked": ("gama_core.llm.cost_blocked", []),
}
NAMES = list(SPEC)


def _core(name):
    return getattr(import_module(SPEC[name][0]), name)


def _wrapper(name):
    for node in HARNESS_TREE.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise AssertionError("wrapper not found: " + name)


def _H(**kw):
    return types.SimpleNamespace(**kw)


# ---------------------------------------------------------------- wrappers / signatures
@pytest.mark.parametrize("name", NAMES)
def test_wrapper_forwards_harness_module(name):
    fn = _wrapper(name)
    rets = [n for n in ast.walk(fn) if isinstance(n, ast.Return)]
    assert len(rets) == 1
    call = rets[0].value
    assert isinstance(call, ast.Call)
    assert call.func.id == name + "_core"
    assert ast.unparse(call.args[0]) == "sys.modules[__name__]"
    assert [a.arg for a in fn.args.args] == [p for p, _ in SPEC[name][1]]


@pytest.mark.parametrize("name", NAMES)
def test_wrapper_imports_core_from_package(name):
    mod = SPEC[name][0]
    found = False
    for n in ast.walk(HARNESS_TREE):
        if isinstance(n, ast.ImportFrom) and n.module == mod:
            for a in n.names:
                if a.name == name and a.asname == name + "_core":
                    found = True
    assert found, mod


@pytest.mark.parametrize("name", NAMES)
def test_package_signature_and_defaults(name):
    sig = inspect.signature(_core(name))
    params = list(sig.parameters.values())
    assert params[0].name == "harness"
    rest = params[1:]
    expected = SPEC[name][1]
    assert [p.name for p in rest] == [p for p, _ in expected]
    for p, (_, d) in zip(rest, expected):
        assert p.default == d or (p.default is d)


# ---------------------------------------------------------------- _get_cur_text_strict
def _text_h(text="", sid="", by_sid=None, t=None):
    tv = contextvars.ContextVar("t_" + str(id(object())), default="")
    sv = contextvars.ContextVar("s_" + str(id(object())), default="")
    if text:
        tv.set(text)
    if sid:
        sv.set(sid)
    return _H(_CUR_TEXT_V=tv, _CUR_SID_V=sv, _CUR_TEXT_BY_SID=by_sid or {}, time=time)


def test_cur_text_contextvar_wins():
    assert _core("_get_cur_text_strict")(_text_h(text="hi", sid="s", by_sid={"s": ("x", time.time())})) == "hi"


def test_cur_text_by_sid_fresh_and_stale():
    f = _core("_get_cur_text_strict")
    assert f(_text_h(sid="s", by_sid={"s": ("abc", time.time())})) == "abc"
    assert f(_text_h(sid="s", by_sid={"s": ("abc", time.time() - 121)})) == ""


def test_cur_text_no_sid_no_fallback():
    assert _core("_get_cur_text_strict")(_text_h(by_sid={"s": ("abc", time.time())})) == ""


def test_cur_text_unknown_sid_and_errors():
    f = _core("_get_cur_text_strict")
    assert f(_text_h(sid="zz", by_sid={"s": ("a", time.time())})) == ""
    # bad entry inside try -> swallowed
    assert f(_text_h(sid="s", by_sid={"s": "bad"})) == ""


def test_cur_text_bad_harness_attribute_error():
    with pytest.raises(AttributeError):
        _core("_get_cur_text_strict")(_H())


# ---------------------------------------------------------------- _token_admin_ok
def _tok_h(cfg=None, scope=False, cur="", env=None):
    tv = contextvars.ContextVar("tk" + str(id(object())), default=cur)
    return _H(CONFIG=cfg or {}, _CUR_TOKEN_V=tv,
              _hmac_eq=lambda a, b: a == b,
              _token_scope_ok=lambda t, s: scope,
              os=types.SimpleNamespace(environ=env or {}))


def test_token_admin_empty_false():
    assert _core("_token_admin_ok")(_tok_h(cfg={"token": "x"})) is False


def test_token_admin_scope_true():
    assert _core("_token_admin_ok")(_tok_h(scope=True), "abc") is True


def test_token_admin_config_and_env_match():
    f = _core("_token_admin_ok")
    assert f(_tok_h(cfg={"token": "secret"}), "secret") is True
    assert f(_tok_h(env={"GAMA_HARNESS_TOKEN": "e1"}), "e1") is True
    assert f(_tok_h(env={"HARNESS_TOKEN": "e2"}), "e2") is True
    assert f(_tok_h(cfg={"token": "secret"}), "wrong") is False


def test_token_admin_uses_contextvar_when_tok_none():
    assert _core("_token_admin_ok")(_tok_h(cfg={"token": "c"}, cur="c")) is True


def test_token_admin_exception_false_and_missing_attr():
    h = _tok_h(cfg={"token": "c"})
    h._token_scope_ok = lambda t, s: (_ for _ in ()).throw(RuntimeError("x"))
    assert _core("_token_admin_ok")(h, "c") is False
    with pytest.raises(AttributeError):
        _core("_token_admin_ok")(_H(), "c")


# ---------------------------------------------------------------- _bench_sid_note
def _bench_h(tmp_path):
    sids = set()
    return _H(_BENCH_SIDS=sids, _BENCH_SIDS_FILE=str(tmp_path / "b.json"),
              _BENCH_SIDS_LOCK=threading.Lock(), _bench_sid_add=sids.add, json=json, os=os)


def test_bench_sid_note_writes_sorted(tmp_path):
    h = _bench_h(tmp_path)
    f = _core("_bench_sid_note")
    f(h, "b")
    f(h, "a")
    assert json.loads((tmp_path / "b.json").read_text()) == ["a", "b"]
    assert not (tmp_path / "b.json.tmp").exists()


def test_bench_sid_note_empty_noop(tmp_path):
    h = _bench_h(tmp_path)
    _core("_bench_sid_note")(h, "")
    _core("_bench_sid_note")(h, None)
    assert not (tmp_path / "b.json").exists()
    assert h._BENCH_SIDS == set()


def test_bench_sid_note_caps_3000(tmp_path):
    h = _bench_h(tmp_path)
    h._BENCH_SIDS.update("s%05d" % i for i in range(3100))
    _core("_bench_sid_note")(h, "s99999")
    data = json.loads((tmp_path / "b.json").read_text())
    assert len(data) == 3000 and data[-1] == "s99999"


def test_bench_sid_note_write_error_swallowed(tmp_path):
    h = _bench_h(tmp_path)
    h._BENCH_SIDS_FILE = str(tmp_path / "nodir" / "b.json")
    assert _core("_bench_sid_note")(h, "a") is None


def test_bench_sid_note_bad_harness():
    with pytest.raises(AttributeError):
        _core("_bench_sid_note")(_H(), "a")


# ---------------------------------------------------------------- _arg_gate
def _tools(*specs):
    return lambda: [{"function": {"name": n, "parameters": {"required": r}}} for n, r in specs]


def test_arg_gate_missing_and_empty():
    h = _H(all_tools=_tools(("t", ["a", "b", "c"])))
    f = _core("_arg_gate")
    assert f(h, "t", {"a": 1, "b": "", "c": []}) == ["b", "c"]
    assert f(h, "t", {"a": 1, "b": 2, "c": 3}) == []
    assert f(h, "t", {"a": 0, "b": False, "c": None}) == ["c"]


def test_arg_gate_non_dict_and_unknown_and_no_required():
    h = _H(all_tools=_tools(("t", ["a"]), ("u", [])))
    f = _core("_arg_gate")
    assert f(h, "t", "nope") == ["a"]
    assert f(h, "zzz", {}) == []
    assert f(h, "u", {}) == []


def test_arg_gate_error_returns_empty_and_bad_harness():
    def boom():
        raise RuntimeError("x")
    assert _core("_arg_gate")(_H(all_tools=boom), "t", {}) == []
    with pytest.raises(AttributeError):
        _core("_arg_gate")(_H(), "t", {})


# ---------------------------------------------------------------- _tool_mode_default
def _mode_h(env=None, external=False, norm=None):
    return _H(_external_profile=lambda: external,
              _tool_mode_norm=norm or (lambda v: v if v in ("lean", "code", "full") else ""),
              os=types.SimpleNamespace(environ=env or {}))


def test_tool_mode_default_variants():
    f = _core("_tool_mode_default")
    assert f(_mode_h()) == "code"
    assert f(_mode_h(external=True)) == "lean"
    assert f(_mode_h(env={"GAMA_TOOL_MODE_DEFAULT": " full "}, external=True)) == "full"
    assert f(_mode_h(env={"GAMA_TOOL_MODE_DEFAULT": "bogus"})) == "code"
    assert f(_mode_h(env={"GAMA_TOOL_MODE_DEFAULT": "bogus"}, external=True)) == "lean"


def test_tool_mode_default_exception_and_bad_harness():
    def boom():
        raise RuntimeError("x")
    h = _mode_h()
    h._external_profile = boom
    assert _core("_tool_mode_default")(h) == "lean"
    with pytest.raises(AttributeError):
        _core("_tool_mode_default")(_H())


# ---------------------------------------------------------------- _tool_diff_hunks
def test_tool_diff_hunks_with_patch():
    h = _H(_udiff_hunks=lambda p: [p, p], os=os)
    r = _core("_tool_diff_hunks")(h, {"patch": "abc"})
    assert r == {"ok": True, "count": 2, "hunks": ["abc", "abc"], "patch_chars": 3}


def test_tool_diff_hunks_none_args_and_no_path():
    h = _H(_udiff_hunks=lambda p: [], os=os)
    r = _core("_tool_diff_hunks")(h, None)
    assert r == {"ok": True, "count": 0, "hunks": [], "patch_chars": 0}


def test_tool_diff_hunks_path_non_git_dir(tmp_path):
    seen = []
    h = _H(_udiff_hunks=lambda p: seen.append(p) or [], os=os)
    f = tmp_path / "x.txt"
    f.write_text("hi")
    r = _core("_tool_diff_hunks")(h, {"path": str(f)})
    assert r["ok"] is True and r["count"] == 0 and isinstance(seen[0], str)


def test_tool_diff_hunks_bad_harness():
    with pytest.raises(AttributeError):
        _core("_tool_diff_hunks")(_H(), {})


# ---------------------------------------------------------------- _ct_new_request
def _ct_h(tmp_path, on=True):
    reqs = []
    return _H(_ct_base=lambda: str(tmp_path), _ct_iso=lambda: "ISO", _ct_on=lambda: on,
              _ct_req_set=reqs.append, json=json, os=os, time=time), reqs


def test_ct_new_request_disabled(tmp_path):
    h, reqs = _ct_h(tmp_path, on=False)
    assert _core("_ct_new_request")(h, "s") is None
    assert reqs == [] and not (tmp_path / "rewind").exists()


def test_ct_new_request_writes_record(tmp_path):
    h, reqs = _ct_h(tmp_path)
    rid = _core("_ct_new_request")(h, "sid1")
    assert rid.startswith("rw_") and reqs == [rid]
    d = json.loads((tmp_path / "rewind" / (rid + ".json")).read_text())
    assert d["id"] == rid and d["sid"] == "sid1" and d["changes"] == [] and d["ts_iso"] == "ISO"


def test_ct_new_request_default_sid_and_unique(tmp_path):
    h, _ = _ct_h(tmp_path)
    a = _core("_ct_new_request")(h)
    b = _core("_ct_new_request")(h)
    assert a != b
    assert json.loads((tmp_path / "rewind" / (a + ".json")).read_text())["sid"] == ""


def test_ct_new_request_write_failure_still_returns(tmp_path):
    h, reqs = _ct_h(tmp_path)
    blocker = tmp_path / "blk"
    blocker.write_text("x")
    h._ct_base = lambda: str(blocker)
    rid = _core("_ct_new_request")(h, "s")
    assert rid and reqs == [rid]


def test_ct_new_request_bad_harness():
    with pytest.raises(AttributeError):
        _core("_ct_new_request")(_H())


# ---------------------------------------------------------------- _ct_index_maybe_save
def _idx_h(dirty=True, last=0.0, timer=None):
    writes, flushes = [], []
    return _H(_CT_IDX={"dirty": dirty, "last_save": last, "timer": timer, "items": {"k": 1}},
              _CT_INDEX_LOCK=threading.Lock(), _ct_index_flush=lambda: flushes.append(1),
              _ct_index_write=writes.append, threading=threading, time=time), writes, flushes


def test_ct_index_not_dirty_noop():
    h, w, _ = _idx_h(dirty=False)
    _core("_ct_index_maybe_save")(h)
    assert w == []


def test_ct_index_writes_immediately_when_old():
    h, w, _ = _idx_h(last=0.0)
    before = time.time()
    _core("_ct_index_maybe_save")(h)
    assert w == [{"k": 1}] and h._CT_IDX["dirty"] is False
    assert h._CT_IDX["last_save"] >= before and h._CT_IDX["timer"] is None


def test_ct_index_timer_scheduled_when_recent():
    h, w, fl = _idx_h(last=time.time())
    _core("_ct_index_maybe_save")(h, delay=30)
    t = h._CT_IDX["timer"]
    try:
        assert w == [] and h._CT_IDX["dirty"] is True
        assert t is not None and t.daemon is True
        # second call does not replace timer
        _core("_ct_index_maybe_save")(h, delay=30)
        assert h._CT_IDX["timer"] is t
    finally:
        t.cancel()
    assert fl == []


def test_ct_index_zero_delay_writes():
    h, w, _ = _idx_h(last=time.time())
    _core("_ct_index_maybe_save")(h, delay=0)
    assert len(w) == 1


def test_ct_index_bad_harness():
    with pytest.raises(AttributeError):
        _core("_ct_index_maybe_save")(_H())


# ---------------------------------------------------------------- checkpoint_restore
def test_checkpoint_restore_no_checkpoint(tmp_path):
    h = _H(CHECK_DIR=str(tmp_path), WORKDIR=str(tmp_path / "w"),
           checkpoint_list=lambda: {"checkpoints": []}, os=os)
    assert _core("checkpoint_restore")(h) == {"ok": False, "err": "no checkpoint"}


def test_checkpoint_restore_missing_file(tmp_path):
    h = _H(CHECK_DIR=str(tmp_path), WORKDIR=str(tmp_path / "w"),
           checkpoint_list=lambda: {"checkpoints": [{"id": "a.tgz"}]}, os=os)
    r = _core("checkpoint_restore")(h, "nope.tgz")
    assert r["ok"] is False and "nope.tgz" in r["err"]
    r = _core("checkpoint_restore")(h)  # defaults to first id, file absent
    assert r["ok"] is False and "a.tgz" in r["err"]


def test_checkpoint_restore_real_tar_in_temp(tmp_path):
    import shutil
    import tarfile
    if not shutil.which("tar"):
        pytest.skip("tar missing")
    work = tmp_path / "proj"
    work.mkdir()
    (work / "f.txt").write_text("orig")
    chk = tmp_path / "chk"
    chk.mkdir()
    with tarfile.open(chk / "c1.tgz", "w:gz") as tf:
        tf.add(work, arcname="proj")
    (work / "f.txt").write_text("changed")
    h = _H(CHECK_DIR=str(chk), WORKDIR=str(work),
           checkpoint_list=lambda: {"checkpoints": [{"id": "c1.tgz"}]}, os=os)
    r = _core("checkpoint_restore")(h)
    assert r == {"ok": True, "restored": "c1.tgz", "err": ""}
    assert (work / "f.txt").read_text() == "orig"


def test_checkpoint_restore_basename_sanitizes_path(tmp_path):
    h = _H(CHECK_DIR=str(tmp_path), WORKDIR=str(tmp_path / "w"),
           checkpoint_list=lambda: {"checkpoints": [{"id": "a"}]}, os=os)
    r = _core("checkpoint_restore")(h, "../../etc/passwd")
    assert r["ok"] is False and "does not exist" in r["err"]


def test_checkpoint_restore_exception_and_bad_harness(tmp_path):
    def boom():
        raise RuntimeError("kaput")
    h = _H(CHECK_DIR=str(tmp_path), WORKDIR=str(tmp_path), checkpoint_list=boom, os=os)
    r = _core("checkpoint_restore")(h)
    assert r["ok"] is False and r["err"].startswith("restore: kaput")
    with pytest.raises(AttributeError):
        _core("checkpoint_restore")(_H())


# ---------------------------------------------------------------- _score_hit
def test_score_hit_no_terms():
    assert _core("_score_hit")(_H(), {}, []) == 1


def test_score_hit_weights():
    f = _core("_score_hit")
    it = {"title": "Python guide", "url": "http://x/python", "snippet": "python python"}
    assert f(_H(), it, ["python"]) == 3 + 1 + 1


def test_score_hit_requires_distinct_in_title_or_url():
    f = _core("_score_hit")
    assert f(_H(), {"title": "a", "url": "b", "snippet": "python"}, ["python"]) == 0


def test_score_hit_generic_and_digit_terms_only():
    f = _core("_score_hit")
    # only non-distinct terms -> no gating
    assert f(_H(), {"title": "x", "url": "y", "snippet": "latest 2024"}, ["latest", "2024"]) == 2


def test_score_hit_missing_fields_and_none():
    assert _core("_score_hit")(_H(), {"title": None}, ["abc"]) == 0


# ---------------------------------------------------------------- _env_key
def test_env_key_from_environ_stripped(tmp_path):
    h = _H(_gamacode_keys_FILE=str(tmp_path / "none"), os=types.SimpleNamespace(environ={"K": "  v  "}))
    assert _core("_env_key")(h, "K") == "v"


def test_env_key_from_file_quotes(tmp_path):
    p = tmp_path / "k.env"
    p.write_text('OTHER=1\nMYKEY="abc=def"\nMYKEY2=zzz\n')
    h = _H(_gamacode_keys_FILE=str(p), os=types.SimpleNamespace(environ={}))
    assert _core("_env_key")(h, "MYKEY") == "abc=def"
    assert _core("_env_key")(h, "MYKEY2") == "zzz"


def test_env_key_single_quotes_and_missing(tmp_path):
    p = tmp_path / "k.env"
    p.write_text("A='q'\n")
    h = _H(_gamacode_keys_FILE=str(p), os=types.SimpleNamespace(environ={}))
    assert _core("_env_key")(h, "A") == "q"
    assert isinstance(_core("_env_key")(h, "NOPE_KEY_134"), str)  # home fallback file may exist


def test_env_key_no_file_empty(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    h = _H(_gamacode_keys_FILE=None, os=types.SimpleNamespace(environ={}))
    assert _core("_env_key")(h, "X") == ""


def test_env_key_bad_harness():
    with pytest.raises(AttributeError):
        _core("_env_key")(_H(), "X")


# ---------------------------------------------------------------- gw_llm (fake requests only)
class _Resp:
    def __init__(self, data, err=None):
        self._d, self._e = data, err

    def raise_for_status(self):
        if self._e:
            raise self._e

    def json(self):
        return self._d


def _gw_h(cfg, resp=None, exc=None, calls=None):
    calls = calls if calls is not None else []

    def post(url, json=None, headers=None, timeout=None):
        calls.append((url, json, headers, timeout))
        if exc:
            raise exc
        return resp
    return _H(CONFIG=cfg, requests=types.SimpleNamespace(post=post))


def test_gw_llm_no_requests():
    assert _core("gw_llm")(_H(CONFIG={}, requests=None), "p") == {"ok": False, "err": "requests is not installed"}


def test_gw_llm_success_default_base_and_no_token():
    calls = []
    h = _gw_h({}, _Resp({"reply": "hey"}), calls=calls)
    r = _core("gw_llm")(h, "p")
    assert r == {"ok": True, "answer": "hey", "via": "gateway"}
    url, body, hdr, to = calls[0]
    assert url == "http://127.0.0.1:8070/v1/llm" and body == {"prompt": "p", "max_tokens": 800}
    assert "X-Gama-Token" not in hdr and to == 90


def test_gw_llm_token_base_strip_and_answer_fallback():
    calls = []
    h = _gw_h({"gateway_base": "http://g/", "gateway_token": "T"}, _Resp({"answer": "A"}), calls=calls)
    r = _core("gw_llm")(h, "p")
    assert r["answer"] == "A"
    assert calls[0][0] == "http://g/v1/llm" and calls[0][2]["X-Gama-Token"] == "T"


def test_gw_llm_empty_json_and_errors():
    assert _core("gw_llm")(_gw_h({}, _Resp(None)), "p")["answer"] == ""
    r = _core("gw_llm")(_gw_h({}, None, exc=RuntimeError("down")), "p")
    assert r == {"ok": False, "err": "gateway: down"}
    r = _core("gw_llm")(_gw_h({}, _Resp({}, err=ValueError("500"))), "p")
    assert r["ok"] is False and "500" in r["err"]


def test_gw_llm_bad_harness():
    with pytest.raises(AttributeError):
        _core("gw_llm")(_H(), "p")


# ---------------------------------------------------------------- _is_opencode_escalation
@pytest.mark.parametrize("out,exp", [
    (None, False), ({}, False), ("str", False),
    ({"escalated": True}, True),
    ({"via": "x_opencode_escalate_y"}, True),
    ({"via": "other"}, False),
    ({"engine": "opencode-v2"}, True),
    ({"engine": "my-opencode"}, False),
    ({"hybrid": "OpenCode+gama"}, True),
    ({"hybrid": "none"}, False),
])
def test_is_opencode_escalation(out, exp):
    assert _core("_is_opencode_escalation")(_H(), out) is exp


# ---------------------------------------------------------------- _traj_verdict_sets
def _traj_h():
    return _H(_traj_notrun=lambda t: bool(t.get("notrun")),
              _traj_target_key=lambda t: t.get("tool") or t.get("name"))


def test_traj_verdict_sets_empty_and_invalid():
    f = _core("_traj_verdict_sets")
    assert f(_traj_h(), None) == ([], [])
    assert f(_traj_h(), [1, "x", {}, {"ok": False}]) == ([], [])


def test_traj_verdict_sets_last_wins_and_split():
    f = _core("_traj_verdict_sets")
    a_fail = {"tool": "a", "ok": False}
    a_ok = {"tool": "a", "ok": True}
    b = {"tool": "b", "ok": False}
    c = {"name": "c", "ok": False, "notrun": True}
    failed, notrun = f(_traj_h(), [a_fail, b, c, a_ok])
    assert failed == [b] and notrun == [c]


def test_traj_verdict_sets_ok_none_not_failed_and_order():
    f = _core("_traj_verdict_sets")
    x = {"tool": "x", "ok": None}
    y = {"tool": "y", "ok": False}
    z = {"tool": "z", "ok": False}
    failed, _ = f(_traj_h(), [z, x, y])
    assert failed == [z, y]


def test_traj_verdict_sets_bad_harness():
    with pytest.raises(AttributeError):
        _core("_traj_verdict_sets")(_H(), [])


# ---------------------------------------------------------------- _cost_blocked
def _cost_h(costg, sid=""):
    sv = contextvars.ContextVar("cs" + str(id(object())), default=sid)
    return _H(_COSTG=costg, _CUR_SID_V=sv)


class _CG:
    def __init__(self, res):
        self.res, self.seen = res, []

    def check(self, sid):
        self.seen.append(sid)
        if isinstance(self.res, Exception):
            raise self.res
        return self.res


def test_cost_blocked_none_guard():
    assert _core("_cost_blocked")(_cost_h(None)) is None


def test_cost_blocked_ok():
    cg = _CG({"ok": True})
    assert _core("_cost_blocked")(_cost_h(cg, "s1")) is None
    assert cg.seen == ["s1"]


def test_cost_blocked_default_sid_and_blocked_payload():
    cg = _CG({"ok": False, "spent": 1.5, "cap": 1})
    r = _core("_cost_blocked")(_cost_h(cg))
    assert cg.seen == ["default"]
    assert r["ok"] is False and r["engine"] == "budget" and r["steps"] == 0
    assert "$1.5000" in r["say"] and "$1.0000" in r["say"] and r["budget"]["spent"] == 1.5


def test_cost_blocked_missing_numbers_and_exception():
    r = _core("_cost_blocked")(_cost_h(_CG({"ok": False})))
    assert "$0.0000" in r["say"]
    assert _core("_cost_blocked")(_cost_h(_CG(RuntimeError("x")))) is None


def test_cost_blocked_bad_harness():
    with pytest.raises(AttributeError):
        _core("_cost_blocked")(_H())
