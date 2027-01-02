"""Batch 191 child worker entrypoint for killable subagent process isolation.

Run as ``python -m gama_core.agent.subagent_worker`` with a JSON spec on stdin.
stdout is reserved for JSON-line protocol messages (events/logs/result); fd 1 is
redirected to stderr after duplicating the protocol fd so tool prints cannot corrupt
the protocol. Result/progress files are written atomically inside the parent's 0700
temp worker directory. Parent owns all persistent session/subagent/BG bookkeeping.
"""
from __future__ import annotations

import contextlib
import json
import os
import pathlib
import signal
import subprocess
import sys
import threading
import time

_PROTO = None
_PROTO_LOCK = threading.Lock()
_SUB_SID = ""

_NOOP_NAMES = (
    "_sess_persist", "_sess_persist_locked", "_sess_meta_save", "_sess_meta_touch",
    "_subagent_hist_add", "_subagent_active_set", "_subagent_active_update",
    "_bg_subs_save", "_bg_subs_notify", "_turn_log_write", "_push_notify_async",
    "_hist_on_stop", "_evlog_append", "_sess_dir_update", "_sess_files_update",
    "_live_begin", "_live_end", "_sess_owners_save",
    "_subagent_link_bg", "_subagent_spend_add", "_hist_user_begin",
)


def _cap_json(val, depth=0):
    if depth > 5:
        return None
    if val is None or isinstance(val, (bool, int)):
        return val
    if isinstance(val, float):
        if val != val or val in (float("inf"), float("-inf")):
            return None
        return val
    if isinstance(val, str):
        return val[:20000]
    if isinstance(val, (list, tuple)):
        return [_cap_json(x, depth + 1) for x in list(val)[:200]]
    if isinstance(val, dict):
        out = {}
        for k, v in list(val.items())[:200]:
            out[str(k)[:120]] = _cap_json(v, depth + 1)
        return out
    try:
        return str(val)[:2000]
    except Exception:
        return None


def _atomic_write_json(path, obj):
    if not path:
        return False
    tmp = "%s.tmp.%d" % (str(path), os.getpid())
    data = json.dumps(_cap_json(obj), ensure_ascii=False, default=str)
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(data)
        fh.flush()
        try:
            os.fsync(fh.fileno())
        except Exception:
            pass
    try:
        os.chmod(tmp, 0o600)
    except Exception:
        pass
    os.replace(tmp, str(path))
    return True


def _emit(msg):
    if _PROTO is None:
        return
    try:
        line = json.dumps(_cap_json(msg), ensure_ascii=False, default=str)
        with _PROTO_LOCK:
            _PROTO.write(line + "\n")
            _PROTO.flush()
    except Exception:
        pass


def _emit_event(d):
    if not isinstance(d, dict):
        return
    try:
        dd = dict(d)
        if not dd.get("sid") and _SUB_SID:
            dd["sid"] = _SUB_SID
        _emit({"ev": "event", "d": _cap_json(dd)})
    except Exception:
        pass


def _child_log(msg, level="info"):
    _emit({"ev": "log", "m": str(msg or "")[:400], "lvl": str(level or "")[:16]})


def _neutralize(H):
    """Make parent-owned disk writers no-ops in the child worker."""
    def _noop(*_a, **_k):
        return None
    for name in _NOOP_NAMES:
        try:
            if hasattr(H, name):
                setattr(H, name, _noop)
        except Exception:
            pass
    return H


def _install_child_io(H):
    try:
        H.emit_event = _emit_event
    except Exception:
        pass
    try:
        H.log = _child_log
    except Exception:
        pass


def _apply_context(H, spec, sub_sid):
    errs = []
    try:
        H._CUR_SID_V.set(sub_sid)
    except Exception:
        errs.append("cur_sid")
    try:
        H._CUR_TOKEN_V.set(str(spec.get("parent_tok") or ""))
    except Exception:
        errs.append("cur_token")
    try:
        if hasattr(H, "_CUR_USER_V"):
            H._CUR_USER_V.set(str(spec.get("user") or ""))
    except Exception:
        pass
    try:
        if callable(getattr(H, "_set_cur_sid", None)):
            H._set_cur_sid(sub_sid)
    except Exception:
        pass
    _prof = str(spec.get("prof") or "external")
    try:
        fn = getattr(H, "_set_profile", None)
        if not callable(fn):
            errs.append("profile")
        else:
            fn(_prof)
    except Exception:
        errs.append("profile")
    try:
        if spec.get("has_toolspec"):
            H._TOOLSPEC_TLS.raw = spec.get("toolspec_raw")
            if getattr(H._TOOLSPEC_TLS, "raw", None) != spec.get("toolspec_raw"):
                errs.append("toolspec")
        else:
            try:
                delattr(H._TOOLSPEC_TLS, "raw")
            except Exception:
                pass
    except Exception:
        errs.append("toolspec")
    try:
        if spec.get("wt_dir"):
            H._WT_TLS.dir = str(spec.get("wt_dir"))
        else:
            try:
                delattr(H._WT_TLS, "dir")
            except Exception:
                pass
    except Exception:
        if spec.get("wt_dir"):
            errs.append("wt_dir")
    try:
        H._SUB_DEPTH.d = int(spec.get("sub_depth") or 0)
    except Exception:
        errs.append("sub_depth")
    try:
        if spec.get("model_override"):
            fn = getattr(H, "_model_override_set", None)
            if not callable(fn):
                errs.append("model_override")
            else:
                fn(spec.get("model_override"))
    except Exception:
        if spec.get("model_override"):
            errs.append("model_override")
    try:
        if spec.get("plan_mode"):
            fn = getattr(H, "_plan_mode_set", None)
            if not callable(fn):
                errs.append("plan_mode")
            else:
                fn(str(spec.get("plan_mode") or ""))
    except Exception:
        if spec.get("plan_mode"):
            errs.append("plan_mode")
    try:
        if spec.get("tool_mode"):
            tmv = getattr(H, "_TOOL_MODE_V", None)
            if tmv is None:
                errs.append("tool_mode")
            else:
                tmv.set(str(spec.get("tool_mode")))
    except Exception:
        if spec.get("tool_mode"):
            errs.append("tool_mode")
    try:
        if spec.get("budget_usd") is not None or spec.get("budget_tokens") is not None:
            fn = getattr(H, "_budget_override", None)
            if not callable(fn):
                errs.append("budget")
            else:
                fn(spec.get("budget_usd"), spec.get("budget_tokens"))
    except Exception:
        if spec.get("budget_usd") is not None or spec.get("budget_tokens") is not None:
            errs.append("budget")
    try:
        if callable(getattr(H, "_llm_ctx_set", None)):
            H._llm_ctx_set(spec.get("llm_req_id") or "", spec.get("llm_sid") or sub_sid,
                           spec.get("llm_source") or "subagent")
    except Exception:
        pass
    try:
        import gama_permission_modes as _pm
        res = _pm.set_mode(sub_sid, spec.get("permission_mode") or "default")
        if isinstance(res, dict) and res.get("ok") is False:
            errs.append("permission_mode")
    except Exception:
        errs.append("permission_mode")
    try:
        import gama_permission_profiles as _pp
        if isinstance(spec.get("child_prof"), dict):
            _pp.set_active_profile(spec.get("child_prof"))
    except Exception:
        errs.append("permission_profile")
    try:
        if spec.get("parent_sid") and spec.get("parent_tok") and callable(getattr(H, "_sess_owner_claim", None)):
            H._sess_owner_claim(sub_sid, str(spec.get("parent_tok") or ""))
    except Exception:
        pass
    try:
        if spec.get("eff_full") and callable(getattr(H, "_grant_set", None)):
            H._grant_set(sub_sid, "superadmin", ttl=43200.0)
    except Exception:
        pass
    try:
        H._CUR_USER[0] = str(spec.get("user") or "")
    except Exception:
        pass
    return errs


def _usage_snapshot(H):
    try:
        with H._USAGE_LOCK:
            return dict(H._USAGE)
    except Exception:
        return {}


def _child_usage(H, spec, sub_sid, u0):
    usage = {}
    req_id = str(spec.get("llm_req_id") or "")
    if req_id:
        try:
            got = H._req_usage(req_id)
            if isinstance(got, dict):
                usage = dict(got)
        except Exception:
            usage = {}
    if not usage.get("llm_calls"):
        try:
            with H._USAGE_LOCK:
                u1 = dict(H._USAGE)
            usage = {
                "prompt_tokens": int((u1.get("prompt") or 0) - (u0.get("prompt") or 0)),
                "completion_tokens": int((u1.get("completion") or 0) - (u0.get("completion") or 0)),
                "cache_hit_tokens": int((u1.get("cache_hit") or 0) - (u0.get("cache_hit") or 0)),
                "cost_usd": round(float((u1.get("cost_usd") or 0.0) - (u0.get("cost_usd") or 0.0)), 8),
                "llm_calls": int((u1.get("calls") or 0) - (u0.get("calls") or 0)),
                "models": {},
            }
        except Exception:
            pass
    return usage


def _progress_loop(H, spec, progress_path, sub_sid, stop_evt, u0=None):
    parent_pid = int(spec.get("parent_pid") or 0)
    base = dict(u0 or {})
    while not stop_evt.wait(0.25):
        try:
            if parent_pid and os.getppid() != parent_pid:
                try:
                    if callable(getattr(H, "_kill_active_pgids", None)):
                        H._kill_active_pgids("", grace=0.05)
                except Exception:
                    pass
                os._exit(143)
        except Exception:
            pass
        try:
            prog = {"ts": time.time(), "steps": 0}
            try:
                p = H._AGENT_PROGRESS.get(sub_sid)
                if isinstance(p, dict):
                    for k in ("steps", "tool_calls", "phase", "last_tool", "last_content",
                              "last_answer", "started_ts"):
                        if k in p:
                            prog[k] = p[k]
            except Exception:
                pass
            try:
                with H._USAGE_LOCK:
                    ucur = dict(H._USAGE)
                usage = {
                    "prompt_tokens": int((ucur.get("prompt") or 0) - (base.get("prompt") or 0)),
                    "completion_tokens": int((ucur.get("completion") or 0) - (base.get("completion") or 0)),
                    "cache_hit_tokens": int((ucur.get("cache_hit") or 0) - (base.get("cache_hit") or 0)),
                    "cost_usd": round(float((ucur.get("cost_usd") or 0.0) - (base.get("cost_usd") or 0.0)), 8),
                    "llm_calls": int((ucur.get("calls") or 0) - (base.get("calls") or 0)),
                    "models": {},
                }
                if usage.get("llm_calls"):
                    prog["usage"] = usage
            except Exception:
                pass
            _atomic_write_json(progress_path, prog)
        except Exception:
            pass


def _run_real(spec, result_path, progress_path, sub_sid):
    import gama_harness as H
    _neutralize(H)
    _install_child_io(H)
    _ctx_errs = _apply_context(H, spec, sub_sid)
    if _ctx_errs:
        _atomic_write_json(result_path, {
            "ok": False, "err": "worker_context_failed: %s" % ",".join(_ctx_errs),
            "say": "Worker context setup failed (%s); not running." % ",".join(_ctx_errs),
            "steps": 0, "engine": "worker_error"})
        return 1
    try:
        _cwd = str(spec.get("cwd") or "")
        if _cwd and os.path.isdir(_cwd):
            os.chdir(_cwd)
    except Exception:
        pass
    stop_evt = threading.Event()
    u0 = _usage_snapshot(H)
    t_prog = threading.Thread(target=_progress_loop,
                              args=(H, spec, progress_path, sub_sid, stop_evt, u0),
                              daemon=True, name="sub-worker-progress")
    t_prog.start()

    def _on_term(signum, _frame):
        try:
            stop_evt.set()
        except Exception:
            pass
        try:
            if callable(getattr(H, "_kill_active_pgids", None)):
                H._kill_active_pgids("", grace=0.05)
        except Exception:
            pass
        try:
            _atomic_write_json(result_path, {
                "ok": False, "stopped": True, "cancelled": True, "status": "cancelled",
                "engine": "cancelled", "err": "terminated by signal %s" % signum,
                "say": "Subagent worker terminated by signal %s." % signum, "steps": 0,
            })
        except Exception:
            pass
        os._exit(143)

    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            signal.signal(sig, _on_term)
        except Exception:
            pass
    temp = spec.get("temperature")
    cm = contextlib.nullcontext()
    if temp is not None:
        try:
            from gama_core.agent.agent_profile import temperature_scope
            cm = temperature_scope(temp)
        except Exception:
            cm = contextlib.nullcontext()
    try:
        inner = getattr(H, "_run_agent_bounded_inner", None)
        tmo = spec.get("timeout_s")
        with cm:
            if callable(inner):
                r = inner(str(spec.get("task") or ""), sub_sid,
                          int(spec.get("max_steps") or 0) or 12,
                          spec.get("model"), timeout=tmo)
            else:
                r = H.run_agent(str(spec.get("task") or ""), sid=sub_sid,
                                max_steps=int(spec.get("max_steps") or 0),
                                model=spec.get("model"))
        if not isinstance(r, dict):
            r = {"ok": bool(r), "say": str(r), "steps": 0}
        else:
            r = dict(r)
        usage = _child_usage(H, spec, sub_sid, u0)
        if usage:
            r["usage"] = usage
        try:
            kill = getattr(H, "_kill_active_pgids", None)
            if callable(kill):
                kill("", grace=0.05)
        except Exception:
            pass
        _atomic_write_json(result_path, r)
        try:
            _emit({"ev": "result", "path": result_path, "bytes": os.path.getsize(result_path)})
        except Exception:
            pass
        return 0
    except BaseException as exc:
        err = {"ok": False, "err": "worker_error: %s" % str(exc)[:200],
               "say": "Worker error: %s" % str(exc)[:200], "steps": 0,
               "engine": "worker_error"}
        try:
            _atomic_write_json(result_path, err)
        except Exception:
            pass
        return 1
    finally:
        try:
            stop_evt.set()
        except Exception:
            pass


def _run_stub(spec, result_path, progress_path, sub_sid):
    stub = str(spec.get("stub") or "")
    if stub == "echo":
        _emit_event({"type": "gama_text", "text": spec.get("stub_text", "stub-echo"), "sid": sub_sid})
        _atomic_write_json(result_path, {"ok": True, "say": "stub-echo", "steps": 1})
        _emit({"ev": "result", "path": result_path, "bytes": 1})
        return 0
    if stub == "spawn_detached_exit":
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"],
                                 start_new_session=True)
        pid_file = spec.get("stub_child_pid_file")
        if pid_file:
            try:
                with open(str(pid_file), "w", encoding="utf-8") as fh:
                    fh.write(str(child.pid))
            except Exception:
                pass
        time.sleep(0.3)
        _atomic_write_json(result_path, {"ok": True, "say": "detached-exit", "steps": 1})
        return 0
    if stub == "sleep":
        if spec.get("stub_progress"):
            _atomic_write_json(progress_path, {"steps": int(spec.get("stub_steps") or 3),
                                               "tool_calls": 1, "phase": "tool", "last_tool": "run",
                                               "trajectory_tail": [{"tool": "run", "ok": True}]})
        time.sleep(float(spec.get("stub_sleep") or 30))
        _atomic_write_json(result_path, {"ok": True, "say": "slept", "steps": 1})
        return 0
    if stub in ("spawn_child", "detach_child"):
        if stub == "detach_child":
            p = subprocess.Popen([sys.executable, "-c",
                                  "import os,time; os.setsid(); time.sleep(60)"])
        else:
            p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        pid_file = spec.get("stub_child_pid_file")
        if pid_file:
            try:
                pathlib.Path(pid_file).write_text(str(p.pid), encoding="utf-8")
            except Exception:
                pass
        _atomic_write_json(progress_path, {"steps": 2, "tool_calls": 1, "phase": "tool", "last_tool": "run"})
        time.sleep(float(spec.get("stub_sleep") or 60))
        try:
            p.terminate()
        except Exception:
            pass
        _atomic_write_json(result_path, {"ok": True, "say": "spawned", "steps": 1})
        return 0
    if stub == "events":
        with _PROTO_LOCK:
            try:
                _PROTO.write("junk non-json line\n")
                _PROTO.write('{"ev":"event","d":"not-a-dict"}\n')
                _PROTO.write("x" * 70000 + "\n")
                _PROTO.flush()
            except Exception:
                pass
        for i in range(int(spec.get("stub_events") or 3)):
            _emit_event({"type": "gama_text", "text": "ev%d" % i, "sid": sub_sid})
            _emit_event({"type": "gama_text", "text": "spoof%d" % i, "sid": "other-sid"})
        _emit_event({"type": "gama_text", "text": "parentspoof",
                     "sid": spec.get("parent_sid") or "parent"})
        _atomic_write_json(result_path, {"ok": True, "say": "events", "steps": 3})
        return 0
    if stub == "progress":
        _atomic_write_json(progress_path, {"steps": 3, "tool_calls": 2, "phase": "tools",
                                           "last_tool": "fs_read"})
        _emit_event({"type": "gama_text", "text": "partial", "sid": sub_sid})
        time.sleep(30)
        return 0
    if stub == "no_result":
        return 0
    if stub == "corrupt_result":
        pathlib.Path(result_path).write_text("{bad json", encoding="utf-8")
        return 0
    if stub == "write_file":
        p = spec.get("stub_path")
        if p:
            pathlib.Path(str(p)).write_text(str(spec.get("stub_content") or ""), encoding="utf-8")
        _atomic_write_json(result_path, {"ok": True, "say": "wrote", "steps": 1})
        return 0
    if stub == "import_harness":
        import gama_harness as H
        _neutralize(H)
        _install_child_io(H)
        _emit_event({"type": "worker_harness_ready", "sid": sub_sid})
        _atomic_write_json(result_path, {"ok": True, "say": "imported", "steps": 1})
        return 0
    _atomic_write_json(result_path, {"ok": False, "err": "unknown stub: %s" % stub, "steps": 0})
    return 1


def main(argv=None):
    global _PROTO, _SUB_SID
    try:
        proto_fd = os.dup(1)
        os.dup2(2, 1)
        _PROTO = os.fdopen(proto_fd, "w", encoding="utf-8", errors="replace", buffering=1)
    except Exception:
        _PROTO = None
    try:
        raw = sys.stdin.read()
        spec = json.loads(raw) if raw else {}
        if not isinstance(spec, dict) or spec.get("v") != 1 or spec.get("kind") != "subagent_worker":
            return 2
    except Exception:
        return 2
    sub_sid = str(spec.get("sub_sid") or "")
    _SUB_SID = sub_sid
    result_path = str(spec.get("result_path") or "")
    progress_path = str(spec.get("progress_path") or "")
    if not sub_sid or not result_path:
        return 2
    if spec.get("stub"):
        return int(_run_stub(spec, result_path, progress_path, sub_sid) or 0)
    return int(_run_real(spec, result_path, progress_path, sub_sid) or 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
