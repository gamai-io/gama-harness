"""Offline tests for batch 124 group A extractions (gama_harness wrappers -> gama_core packages).

Only temp files / fakes are used: no network, DB, mail or destructive operations.
"""
import contextlib
import inspect
import json
import os
import queue
import re
import shutil
import sys
import threading
import time
import types

import pytest

import gama_harness as g
from gama_core.text.fix_typos import _fix_typos as c_typos
from gama_core.fastpath.try_fast_remote import try_fast_remote as c_remote
from gama_core.fastpath.try_fast_send_file import try_fast_send_file as c_send
from gama_core.fastpath.try_fast_session_recap import try_fast_session_recap as c_recap
from gama_core.tools.sysinfo_query import _sysinfo_query as c_sysinfo
from gama_core.agent.fast_code_wanted import _fast_code_wanted as c_fcw
from gama_core.tools.relocate_artifact import _relocate_artifact as c_reloc
from gama_core.business.ponuda_strip_brands import _ponuda_strip_brands as c_strip
from gama_core.tools.repo_locate import _repo_locate as c_repo
from gama_core.sessions.todo_read import _todo_read as c_todo
from gama_core.sessions.session_rename import _session_rename as c_rename
from gama_core.storage.rewind_cur_ts import _rewind_cur_ts as c_rewind
from gama_core.runtime.tail_async import _tail_async as c_tail
from gama_core.sessions.sess_can_access import _sess_can_access as c_access
from gama_core.runtime.oc_event_pump import _oc_event_pump as c_pump


def NS(**kw):
    return types.SimpleNamespace(**kw)


def _raiser(exc):
    def f(*a, **k):
        raise exc
    return f


# ---------------------------------------------------------------- wrapper forwarding
WRAPPERS = [
    ("_fix_typos", "_fix_typos_core", ("t",), {}, ("t",), {}),
    ("try_fast_remote", "try_fast_remote_core", ("t",), {}, ("t",), {}),
    ("try_fast_send_file", "try_fast_send_file_core", ("t",), {}, ("t",), {}),
    ("try_fast_session_recap", "try_fast_session_recap_core", ("t",), {}, ("t",), {"sid": None}),
    ("_sysinfo_query", "_sysinfo_query_core", ("t",), {}, ("t",), {}),
    ("_fast_code_wanted", "_fast_code_wanted_core", ("t",), {}, ("t",), {}),
    ("_relocate_artifact", "_relocate_artifact_core", ("p",), {}, ("p",), {"text": ""}),
    ("_ponuda_strip_brands", "_ponuda_strip_brands_core", ("s",), {}, ("s",), {}),
    ("_repo_locate", "_repo_locate_core", ("t", "/p"), {}, ("t", "/p"), {}),
    ("_todo_read", "_todo_read_core", ("s",), {}, ("s",), {}),
    ("_session_rename", "_session_rename_core", ("s", "n"), {}, ("s", "n"), {}),
    ("_rewind_cur_ts", "_rewind_cur_ts_core", ("s",), {}, ("s",), {}),
    ("_tail_async", "_tail_async_core", ("s", "n", len), {}, ("s", "n", len), {}),
    ("_sess_can_access", "_sess_can_access_core", ("s", "tok"), {}, ("s", "tok"), {"is_loopback": False}),
    ("_oc_event_pump", "_oc_event_pump_core", (), {}, (), {}),
]


@pytest.mark.parametrize("name,core,args,kwargs,exp_args,exp_kwargs", WRAPPERS, ids=[w[0] for w in WRAPPERS])
def test_wrapper_forwards_harness_and_defaults(monkeypatch, name, core, args, kwargs, exp_args, exp_kwargs):
    wrapper = getattr(g, name, None)
    if wrapper is None or not hasattr(g, core) or getattr(wrapper, "__name__", "") in ("<lambda>", "_pub_none"):
        pytest.skip("%s gated/absent under the current profile" % name)
    seen = {}

    def rec(h, *a, **k):
        seen["h"], seen["a"], seen["k"] = h, a, k
        return "SENTINEL"

    monkeypatch.setattr(g, core, rec)
    assert wrapper(*args, **kwargs) == "SENTINEL"
    assert seen["h"] is sys.modules[g.__name__]
    assert seen["a"] == exp_args
    assert seen["k"] == exp_kwargs


def test_wrapper_overrides_forwarded(monkeypatch):
    seen = {}
    monkeypatch.setattr(g, "_sess_can_access_core", lambda h, *a, **k: seen.update(a=a, k=k) or 1)
    g._sess_can_access("s", "t", True)
    assert seen["k"] == {"is_loopback": True}
    monkeypatch.setattr(g, "_relocate_artifact_core", lambda h, *a, **k: seen.update(a=a, k=k) or 1)
    g._relocate_artifact("p", "txt")
    assert seen["k"] == {"text": "txt"}


# ---------------------------------------------------------------- signatures
SIGS = [
    (c_typos, ["harness", "t"], {}),
    (c_remote, ["harness", "text"], {}),
    (c_send, ["harness", "text"], {}),
    (c_recap, ["harness", "text", "sid"], {"sid": None}),
    (c_sysinfo, ["harness", "text"], {}),
    (c_fcw, ["harness", "text"], {}),
    (c_reloc, ["harness", "path", "text"], {"text": ""}),
    (c_strip, ["harness", "seg"], {}),
    (c_repo, ["harness", "text", "proj"], {}),
    (c_todo, ["harness", "sid"], {}),
    (c_rename, ["harness", "sid", "name"], {}),
    (c_rewind, ["harness", "sid"], {}),
    (c_tail, ["harness", "sid", "name", "fn"], {}),
    (c_access, ["harness", "sid", "token", "is_loopback"], {"is_loopback": False}),
    (c_pump, ["harness"], {}),
]


@pytest.mark.parametrize("fn,params,defaults", SIGS, ids=[s[0].__name__ for s in SIGS])
def test_signature_and_defaults(fn, params, defaults):
    sig = inspect.signature(fn)
    assert list(sig.parameters) == params
    got = {k: p.default for k, p in sig.parameters.items() if p.default is not inspect.Parameter.empty}
    assert got == defaults


# ---------------------------------------------------------------- _fix_typos
def test_fix_typos_corrects_and_keeps():
    h = NS(_TYPO_VOCAB=["ponuda", "kupac", "racun"])
    assert c_typos(h, "ponnuda za nas") == "ponuda za nas"
    assert c_typos(h, "ponuda") == "ponuda"
    assert c_typos(h, "abc def") == "abc def"
    assert c_typos(h, "") == ""
    assert c_typos(h, "kupcu") == "kupcu"


def test_fix_typos_never_maps_to_destructive():
    h2 = NS(_TYPO_VOCAB=["delete"])
    assert c_typos(h2, "deleta") == "deleta"


def test_fix_typos_errors():
    with pytest.raises(AttributeError):
        c_typos(NS(), "x")
    assert c_typos(NS(_TYPO_VOCAB=None), "ponnuda") == "ponnuda"


# ---------------------------------------------------------------- try_fast_remote
def _remote_h(fs=None, off=False, exc=None):
    logs = []

    def fleet():
        if exc:
            raise exc
        return fs

    return NS(_fastcheck=lambda s: s, _fastpath_off=lambda: off, _re=re, _typo_fix=lambda s: s,
              fleet_status=fleet, log=lambda m, *a: logs.append(m), logs=logs)


def test_remote_success_lists_online():
    h = _remote_h({"cvorovi": {"a": {"ok": True}, "b": {"ok": False, "offline": True}}})
    r = c_remote(h, "koliko masina imamo")
    assert r["ok"] and r["fastpath"] == "remote" and r["steps"] == 1
    assert "a" in r["say"] and "1/" in r["say"]


def test_remote_who_regex_and_no_match():
    h = _remote_h({"results": {"x": {"ok": True}}})
    assert c_remote(h, "who")["fastpath"] == "remote"
    assert c_remote(h, "zdravo svijete") is None


def test_remote_off_and_empty_and_error():
    assert c_remote(_remote_h({}, off=True), "who") is None
    assert c_remote(_remote_h({}), "who") is None
    h = _remote_h(exc=RuntimeError("boom"))
    assert c_remote(h, "who") is None and any("greska" in m for m in h.logs)
    with pytest.raises(AttributeError):
        c_remote(NS(), "who")


# ---------------------------------------------------------------- try_fast_send_file
def test_send_file_success_and_gates(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    f = out / "a.png"
    f.write_bytes(b"x")
    h = NS(_GAMA_OUT_DIR=str(out), _re=re, os=os)
    r = c_send(h, "posalji %s ovdje" % f)
    assert r["ok"] and r["via"] == "send_file_fp" and r["file"] == os.path.realpath(str(f))
    assert "[FILE:" in r["say"]
    assert c_send(h, "opisi %s posalji" % f) is None
    assert c_send(h, "%s" % f) is None
    assert c_send(h, "posalji ovdje") is None
    assert c_send(h, "posalji /etc/passwd.txt ovdje") is None
    assert c_send(h, "posalji %s ovdje" % (out / "missing.png")) is None
    assert c_send(h, None) is None


def test_send_file_dir_rejected(tmp_path):
    d = tmp_path / "out" / "d.txt"
    d.mkdir(parents=True)
    h = NS(_GAMA_OUT_DIR=str(tmp_path / "out"), _re=re, os=os)
    assert c_send(h, "posalji %s ovdje" % d) is None


def test_send_file_bad_harness():
    with pytest.raises(AttributeError):
        c_send(NS(), "x")


# ---------------------------------------------------------------- try_fast_session_recap
def _recap_h(off=False, sid="S", last=True, build=None, exc=None):
    logs = []

    def b(s):
        if exc:
            raise exc
        return build

    return NS(_cur_sid_now=lambda: sid, _fastpath_off=lambda: off, _folda=lambda s: s, _ponuda_last_get=lambda s: last,
              _re=re, _session_recap_build=b, log=lambda m, *a: logs.append(m), logs=logs)


def test_recap_success_and_sid_override():
    h = _recap_h(build={"ok": True, "session_steps": 3})
    assert c_recap(h, "daj rezime")["session_steps"] == 3
    assert any("SESSION_RECAP_V1: sid=S" in m for m in h.logs)
    h2 = _recap_h(sid=None, build={"ok": True})
    assert c_recap(h2, "rezime") is None
    assert c_recap(h2, "rezime", sid="X") == {"ok": True}


def test_recap_gates():
    assert c_recap(_recap_h(off=True, build={"a": 1}), "rezime") is None
    assert c_recap(_recap_h(build={"a": 1}), "hello") is None
    assert c_recap(_recap_h(last=False, build={"a": 1}), "rezime") is None
    assert c_recap(_recap_h(last=False, build={"a": 1}), "sta smo dogovorili") == {"a": 1}


def test_recap_error_and_bad_harness():
    h = _recap_h(exc=ValueError("x"))
    assert c_recap(h, "rezime") is None and any("greska" in m for m in h.logs)
    with pytest.raises(AttributeError):
        c_recap(NS(), "rezime")


# ---------------------------------------------------------------- _sysinfo_query
def _sys_h(kinds=("disk",), hits=False, excl=None, verb=None):
    return NS(_SYSINFO_EXCL_RE=excl or re.compile(r"NEVERMATCH"), _SYSINFO_VERB_RE=verb or re.compile(r"provjeri"),
              _folda=lambda s: s, _sysinfo_kinds=lambda t: list(kinds),
              node_hits=(hits if callable(hits) else (lambda t: hits)))


def test_sysinfo_branches():
    assert c_sysinfo(_sys_h(), "provjeri disk na ovom racunaru sada") is True
    assert c_sysinfo(_sys_h(), "disk") is True
    assert c_sysinfo(_sys_h(), "reci mi nesto o disku na ovom racunaru") is False
    assert c_sysinfo(_sys_h(kinds=()), "disk") is False
    assert c_sysinfo(_sys_h(hits=True), "disk") is False
    assert c_sysinfo(_sys_h(excl=re.compile("disk")), "disk") is False
    assert c_sysinfo(_sys_h(), "   ") is False
    assert c_sysinfo(_sys_h(), None) is False


def test_sysinfo_node_hits_error_ignored_and_bad_harness():
    assert c_sysinfo(_sys_h(hits=_raiser(RuntimeError())), "disk") is True
    with pytest.raises(AttributeError):
        c_sysinfo(NS(), "disk")


# ---------------------------------------------------------------- _fast_code_wanted
def _fc_h(**over):
    never = re.compile(r"(?!x)x")
    d = dict(_FAST_CODE_ACT_RE=never, _FAST_CODE_ASK_RE=never, _FAST_CODE_EXPLICIT2_RE=never,
             _FAST_CODE_EXPLICIT_RE=never, _FAST_CODE_HARD_ACT_RE=never, _FAST_CODE_HARD_STRONG_RE=never,
             _FAST_CODE_NEG_RE=never, _FAST_CODE_PATH_RE=never, _FAST_CODE_PREDICT_RE=never,
             _FAST_CODE_TOPIC_RE=never, _re=re)
    d.update(over)
    return NS(**d)


def test_fast_code_wanted_branches():
    assert c_fcw(_fc_h(), "") == ""
    assert c_fcw(_fc_h(), None) == ""
    assert c_fcw(_fc_h(_FAST_CODE_EXPLICIT_RE=re.compile("samo kod")), "daj samo kod") == "qwen"
    assert c_fcw(_fc_h(_FAST_CODE_EXPLICIT2_RE=re.compile("kod")), "kod") == "qwen"
    assert c_fcw(_fc_h(_FAST_CODE_EXPLICIT2_RE=re.compile("kod"), _FAST_CODE_HARD_STRONG_RE=re.compile("kod")), "kod") == ""
    assert c_fcw(_fc_h(_FAST_CODE_EXPLICIT_RE=re.compile("kod"), _FAST_CODE_PREDICT_RE=re.compile("predvidi")),
                 "predvidi kod") == ""
    assert c_fcw(_fc_h(_FAST_CODE_EXPLICIT_RE=re.compile("kod")), "kod u /tmp/x") == ""
    assert c_fcw(_fc_h(_FAST_CODE_EXPLICIT_RE=re.compile("kod")), "kod za a.json") == ""
    h = _fc_h(_FAST_CODE_ASK_RE=re.compile("napisi"), _FAST_CODE_TOPIC_RE=re.compile("funkciju"))
    assert c_fcw(h, "napisi funkciju") == "qwen"
    h = _fc_h(_FAST_CODE_ASK_RE=re.compile("napisi"), _FAST_CODE_TOPIC_RE=re.compile("funkciju"),
              _FAST_CODE_ACT_RE=re.compile("deploy"))
    assert c_fcw(h, "napisi funkciju deploy") == ""
    h = _fc_h(_FAST_CODE_EXPLICIT_RE=re.compile("kod"), _FAST_CODE_NEG_RE=re.compile("nemoj kod"))
    assert c_fcw(h, "nemoj kod") == ""


def test_fast_code_wanted_bad_harness():
    with pytest.raises(AttributeError):
        c_fcw(NS(), "x")


# ---------------------------------------------------------------- _relocate_artifact
def _reloc_h(tmp, pull=None):
    logs = []
    return NS(DATA_DIR=str(tmp), _pull_remote=pull or (lambda n, p: None), log=lambda m, *a: logs.append((m, a)),
              os=os, shutil=shutil, logs=logs)


def test_relocate_copies_to_out(tmp_path):
    src = tmp_path / "src" / "f.txt"
    src.parent.mkdir()
    src.write_text("hi")
    h = _reloc_h(tmp_path / "data")
    dst = c_reloc(h, str(src))
    assert dst == str(tmp_path / "data" / "out" / "f.txt")
    assert open(dst).read() == "hi"


def test_relocate_same_path_no_copy(tmp_path):
    d = tmp_path / "data" / "out"
    d.mkdir(parents=True)
    f = d / "f.txt"
    f.write_text("a")
    assert c_reloc(_reloc_h(tmp_path / "data"), str(f)) == str(f)


def test_relocate_empty_remote_and_passthrough(tmp_path):
    h = _reloc_h(tmp_path)
    assert c_reloc(h, "") is None
    assert c_reloc(h, None) is None
    assert c_reloc(h, "/nonexistent/zz") == "/nonexistent/zz"
    calls = []
    h2 = _reloc_h(tmp_path, pull=lambda n, p: calls.append((n, p)) or "/local/p")
    assert c_reloc(h2, "/home/u/x.txt") == "/local/p" and calls == [("remote1", "/home/u/x.txt")]
    assert c_reloc(_reloc_h(tmp_path), "/opt/x") == "/opt/x"


def test_relocate_error_logged(tmp_path):
    h = _reloc_h(tmp_path, pull=_raiser(RuntimeError("net")))
    assert c_reloc(h, "/home/u/x") == "/home/u/x"
    assert h.logs and h.logs[0][1] == ("error",)
    with pytest.raises(AttributeError):
        c_reloc(NS(), "p")


# ---------------------------------------------------------------- _ponuda_strip_brands
def _strip_h():
    return NS(_PONUDA_BRAND_TOK=re.compile(r"^(?:HP|Dell|Lenovo)$", re.I), _re=re)


def test_strip_brands():
    h = _strip_h()
    assert c_strip(h, "Monitor Dell 24") == "Monitor"
    assert c_strip(h, "Laptop") == "Laptop"
    assert c_strip(h, "  Tastatura bez brenda ") == "Tastatura bez brenda"
    assert c_strip(h, "12345") == "12345"
    assert c_strip(h, "1234") == ""
    assert c_strip(h, "Stampac, HP LaserJet") == "Stampac"
    assert c_strip(h, "") == ""
    assert c_strip(h, None) == ""
    assert c_strip(h, "   ") == ""


def test_strip_brands_errors():
    with pytest.raises(AttributeError):
        c_strip(NS(_re=re), "x")
    bad = NS(_PONUDA_BRAND_TOK=None, _re=re)
    assert c_strip(bad, " Monitor X ") == "Monitor X"


# ---------------------------------------------------------------- _repo_locate
def test_repo_locate_invalid_proj(tmp_path):
    h = NS(_issue_localize=lambda t, p: "FALLBACK", os=os)
    assert c_repo(h, "t", "") == ""
    assert c_repo(h, "t", None) == ""
    assert c_repo(h, "t", str(tmp_path / "nope")) == ""


def test_repo_locate_fallback_when_no_locate_api(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "locate_api", None)
    h = NS(_issue_localize=lambda t, p: "FB:%s" % t, os=os)
    assert c_repo(h, "bug", str(tmp_path)) == "FB:bug"


def test_repo_locate_uses_locate_api(tmp_path, monkeypatch):
    mod = types.ModuleType("locate_api")
    mod.locate = lambda proj, text: ("R", proj, text)
    mod.format_block = lambda r, limit, max_chars: "BLOCK:%s:%s:%s" % (r[2], limit, max_chars)
    monkeypatch.setitem(sys.modules, "locate_api", mod)
    h = NS(_issue_localize=lambda t, p: "FB", os=os)
    assert c_repo(h, None, str(tmp_path)) == "BLOCK::8:2200"
    mod.format_block = lambda *a, **k: None
    assert c_repo(h, "x", str(tmp_path)) == ""


def test_repo_locate_errors(tmp_path, monkeypatch):
    mod = types.ModuleType("locate_api")
    mod.locate = _raiser(RuntimeError())
    mod.format_block = lambda *a, **k: ""
    monkeypatch.setitem(sys.modules, "locate_api", mod)
    assert c_repo(NS(_issue_localize=lambda t, p: "FB", os=os), "x", str(tmp_path)) == "FB"
    assert c_repo(NS(_issue_localize=_raiser(RuntimeError()), os=os), "x", str(tmp_path)) == ""
    with pytest.raises(AttributeError):
        c_repo(NS(), "x", "p")


# ---------------------------------------------------------------- _todo_read
def _todo_norm(it):
    if isinstance(it, dict) and it.get("text"):
        return {"text": it["text"], "done": bool(it.get("done"))}
    return None


def _todo_h(tmp):
    return NS(_TODO_API_LOCK=threading.Lock(), _todo_item_norm=_todo_norm,
              _todo_path=lambda s: str(tmp / (s + ".json")),
              _todo_sid_safe=lambda s: re.sub(r"[^\w\-]", "", str(s or "")),
              json=json, os=os)


def test_todo_read_missing_and_sid_required(tmp_path):
    h = _todo_h(tmp_path)
    assert c_todo(h, "") == {"ok": False, "err": "sid is required"}
    assert c_todo(h, "s1") == {"ok": True, "sid": "s1", "items": [], "count": 0, "done": 0}


def test_todo_read_items_dict_and_list(tmp_path):
    h = _todo_h(tmp_path)
    (tmp_path / "s1.json").write_text(json.dumps({"items": [{"text": "a", "done": True}, {"text": "b"}, {"x": 1}, 5]}))
    r = c_todo(h, "s1")
    assert r["count"] == 2 and r["done"] == 1 and r["items"][0]["text"] == "a"
    (tmp_path / "s2.json").write_text(json.dumps([{"text": "z"}]))
    assert c_todo(h, "s2")["count"] == 1


def test_todo_read_cap_200_and_corrupt(tmp_path):
    h = _todo_h(tmp_path)
    (tmp_path / "big.json").write_text(json.dumps({"items": [{"text": "t%d" % i} for i in range(300)]}))
    assert c_todo(h, "big")["count"] == 200
    (tmp_path / "bad.json").write_text("{not json")
    r = c_todo(h, "bad")
    assert r["ok"] is False and r["err"].startswith("todos read:")
    with pytest.raises(AttributeError):
        c_todo(NS(), "s")


# ---------------------------------------------------------------- _session_rename
def _ren_h():
    logs, saved = [], []
    return NS(SESS_META={}, _sess_deque=lambda s: [1, 2, 3], _sess_meta_save=lambda: saved.append(1),
              log=lambda m, *a: logs.append(m), time=time, logs=logs, saved=saved)


def test_rename_success_and_normalization():
    h = _ren_h()
    r = c_rename(h, " s1 ", "  My   new\tname ")
    assert r == {"ok": True, "sid": "s1", "name": "My new name"}
    assert h.SESS_META["s1"]["name"] == "My new name" and h.SESS_META["s1"]["n"] == 3
    assert "ts" in h.SESS_META["s1"] and h.saved == [1] and h.logs


def test_rename_keeps_existing_meta_and_truncates():
    h = _ren_h()
    h.SESS_META["s"] = {"ts": 5, "n": 9, "x": 1}
    c_rename(h, "s", "n" * 500)
    assert h.SESS_META["s"]["ts"] == 5 and h.SESS_META["s"]["n"] == 9 and h.SESS_META["s"]["x"] == 1
    assert len(h.SESS_META["s"]["name"]) == 120


def test_rename_errors():
    h = _ren_h()
    assert c_rename(h, "", "n")["ok"] is False
    assert c_rename(h, None, "n")["err"] == "sid is required"
    assert c_rename(h, "s", "  ")["ok"] is False
    assert c_rename(h, "x" * 201, "n")["err"] == "sid predug"
    assert h.saved == []
    assert c_rename(h, "x" * 200, "n")["ok"] is True
    assert h.saved == [1]
    h2 = _ren_h()
    h2.log = _raiser(RuntimeError())
    assert c_rename(h2, "s", "n")["ok"] is True
    with pytest.raises(AttributeError):
        c_rename(NS(), "s", "n")


# ---------------------------------------------------------------- _rewind_cur_ts
def _rw_h(recs=None, msgs=None, load_exc=None):
    def load(s):
        if load_exc:
            raise load_exc
        return recs or []

    return NS(SESSIONS={"s": msgs or []}, SESSIONS_LOCK=threading.Lock(), _rewind_load=load,
              _rewind_sid_lock=lambda s: contextlib.nullcontext(), time=time)


def test_rewind_from_records():
    assert c_rewind(_rw_h(recs=[{"user_ts": 1}, {"user_ts": 42.5}]), "s") == 42.5
    assert c_rewind(_rw_h(recs=[{"ts": 7}]), "s") == 7.0


def test_rewind_from_sessions_fallback():
    h = _rw_h(msgs=[{"role": "user", "ts": 3}, {"role": "assistant", "ts": 4}])
    assert c_rewind(h, "s") == 3.0
    h2 = _rw_h(msgs=[{"role": "user"}])
    assert abs(c_rewind(h2, "s") - (time.time() - 1.0)) < 5
    assert c_rewind(_rw_h(), "s") == 0.0
    assert c_rewind(_rw_h(msgs=[{"role": "assistant"}]), "s") == 0.0


def test_rewind_errors():
    h = _rw_h(load_exc=RuntimeError(), msgs=[{"role": "user", "ts": 9}])
    assert c_rewind(h, "s") == 9.0
    assert c_rewind(_rw_h(), None) == 0.0
    with pytest.raises(AttributeError):
        c_rewind(NS(), "s")


# ---------------------------------------------------------------- _tail_async
def _tail_h(enabled=True, q=None, ensure=None):
    logs = []
    return NS(_TAIL_Q=q if q is not None else queue.Queue(), _TAIL_STATS={"queued": 0, "sync_fallback": 0}, _queue=queue,
              _tail_enabled=lambda: enabled, _tail_ensure=ensure or (lambda: None),
              log=lambda m, *a: logs.append(m), logs=logs)


def test_tail_disabled_runs_sync():
    h = _tail_h(enabled=False)
    assert c_tail(h, "s", "n", lambda: "ran") == "ran"
    assert h._TAIL_Q.empty()


def test_tail_enqueues():
    h = _tail_h()

    def fn():
        return 1

    assert c_tail(h, None, "op", fn) is None
    assert h._TAIL_Q.get_nowait() == ("default", "op", fn)
    assert h._TAIL_STATS["queued"] == 1


def test_tail_full_and_error_fallback():
    q = queue.Queue(maxsize=1)
    q.put(1)
    h = _tail_h(q=q)
    assert c_tail(h, "s", "n", lambda: "sync") == "sync"
    assert h._TAIL_STATS["sync_fallback"] == 1 and "queue full" in h.logs[0]
    h2 = _tail_h(ensure=_raiser(RuntimeError("e")))
    assert c_tail(h2, "s", "n", lambda: "sync2") == "sync2"
    assert h2._TAIL_STATS["sync_fallback"] == 1 and "enqueue" in h2.logs[0]
    h3 = _tail_h(q=q)
    h3.log = _raiser(RuntimeError())
    assert c_tail(h3, "s", "n", lambda: "s3") == "s3"
    with pytest.raises(AttributeError):
        c_tail(NS(), "s", "n", len)


# ---------------------------------------------------------------- _sess_can_access
def _acc_h(admin=False, eph=None, sub=False, owner=None, exc=None):
    def o(s, t):
        if exc:
            raise exc
        return owner
    return NS(_eph_can_access_sub=lambda s, t: sub, _eph_token=lambda t: eph, _sess_owner_ok=o,
              _token_admin_ok=lambda t: admin)


def test_access_paths():
    assert c_access(_acc_h(), "", "t") is True
    assert c_access(_acc_h(admin=True), "s", "t") is True
    assert c_access(_acc_h(eph={"sid": "s"}), "s", "t") is True
    assert c_access(_acc_h(eph={"sid": "other"}), "s", "t") is False
    assert c_access(_acc_h(sub=True), "s", "t") is True
    assert c_access(_acc_h(owner=True), "s", "t") is True
    assert c_access(_acc_h(owner=False), "s", "t", True) is False
    assert c_access(_acc_h(owner=None), "s", "t") is False
    assert c_access(_acc_h(owner=None), "s", "t", is_loopback=True) is True
    assert c_access(_acc_h(owner=None), "s", "t", is_loopback=1) is True


def test_access_errors():
    assert c_access(_acc_h(exc=RuntimeError()), "s", "t", True) is False
    with pytest.raises(AttributeError):
        c_access(NS(), "s", "t")


# ---------------------------------------------------------------- _oc_event_pump
class _Stop(BaseException):
    pass


def _pump_h(requests, emitted, sleeps):
    def sleep(n):
        sleeps.append(n)
        raise _Stop()
    return NS(_OC_BASE="http://oc.invalid", emit_event=emitted.append, json=json, requests=requests,
              time=NS(sleep=sleep))


def test_pump_no_requests_returns_immediately():
    assert c_pump(NS(_OC_BASE="x", emit_event=None, json=json, requests=None, time=time)) is None


def test_pump_emits_data_lines_then_sleeps_on_error():
    class R:
        encoding = None

        def iter_lines(self, decode_unicode=False):
            yield ""
            yield "event: x"
            yield "data: {not json"
            yield 'data: {"a": 1}'
            yield 'data: {"b": 2}'
            raise OSError("closed")

    calls = []

    class Req:
        @staticmethod
        def get(url, stream, timeout):
            calls.append((url, stream, timeout))
            return R()

    emitted, sleeps = [], []
    with pytest.raises(_Stop):
        c_pump(_pump_h(Req, emitted, sleeps))
    assert emitted == [{"oc": {"a": 1}}, {"oc": {"b": 2}}]
    assert sleeps == [3]
    assert calls == [("http://oc.invalid/event", True, (6, 3600))]


def test_pump_connection_error_sleeps():
    class Req:
        @staticmethod
        def get(*a, **k):
            raise ConnectionError("no")

    emitted, sleeps = [], []
    with pytest.raises(_Stop):
        c_pump(_pump_h(Req, emitted, sleeps))
    assert emitted == [] and sleeps == [3]


def test_pump_bad_harness():
    with pytest.raises(AttributeError):
        c_pump(NS())
