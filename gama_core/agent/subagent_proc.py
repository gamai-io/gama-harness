"""Batch 191: killable POSIX process-group worker for subagent execution.

Runs each subagent (``sub-*`` sid) in a fresh Python process in its own session so the
parent can kill the whole process group on timeout/cancel. Events stream back as JSON
lines and the final result is read from a temp file. On Windows/frozen/harbor-bridge
or if the parent harness state is incomplete, ``run_subagent_worker`` returns None and
callers use the existing thread path unchanged.

No monolith changes: harness state is captured into a JSON spec (sent over stdin, not
argv/env) and the child neutralizes parent-owned persistence writers before running.
"""
from __future__ import annotations

import atexit
import json
import os
import pathlib
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

_WORKERS = {}
_WORKERS_LOCK = threading.RLock()
_MAX_EVENT_LINE = 65536
_MAX_EVENTS_DEFAULT = 20000
_SAFE_STRING_LIMIT = 8000
_SECRET_KEY_PARTS = ("tok", "secret", "passw", "credential", "api_key", "apikey",
                     "authorization", "cookie")


def _env_true(name, default="", env=None):
    try:
        source = os.environ if env is None else env
        return str(source.get(name, default) or default).strip().lower()
    except Exception:
        return str(default).lower()


def worker_available(harness=None, sid="", posix=None, env=None):
    """Return (ok, reason) for POSIX process-group worker isolation."""
    if posix is False:
        return False, "posix disabled"
    if posix is None:
        if os.name != "posix" or not hasattr(os, "killpg"):
            return False, "non-posix"
    else:
        if not posix:
            return False, "non-posix"
    if getattr(sys, "frozen", False):
        return False, "frozen"
    iso = _env_true("GAMA_SUBAGENT_ISOLATION", "", env=env)
    if iso in ("0", "off", "false", "no", "thread", "threads"):
        return False, "thread isolation requested"
    if _env_true("GAMA_SUBAGENT_WORKER", "", env=env) == "1":
        return False, "already in worker"
    try:
        if harness is not None and callable(getattr(harness, "_harbor_bridge_active", None)):
            if harness._harbor_bridge_active(sid):
                return False, "harbor bridge active"
    except Exception:
        pass
    try:
        if harness is not None:
            inner = getattr(harness, "_run_agent_bounded_inner", None)
            if callable(inner):
                mod = str(getattr(inner, "__module__", "") or "")
                hmod = str(getattr(harness, "__name__", "") or "")
                if mod and hmod and mod != hmod:
                    return False, "patched harness inner"
    except Exception:
        pass
    return True, ""


def _safe_text(value, limit=_SAFE_STRING_LIMIT):
    try:
        if value is None:
            return ""
        s = value if isinstance(value, str) else str(value)
        return s[:limit]
    except Exception:
        return ""


def _is_secret_key(key):
    kl = str(key or "").lower()
    return any(p in kl for p in _SECRET_KEY_PARTS)


def sanitize_event(value, depth=0):
    """Bounded JSON-safe event payload (drops secret-ish keys, caps strings/depth)."""
    if depth > 5:
        return None
    if value is None or isinstance(value, (bool, int)):
        return value
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            return None
        return value
    if isinstance(value, str):
        return value[:8000]
    if isinstance(value, (list, tuple)):
        return [sanitize_event(x, depth + 1) for x in list(value)[:200]]
    if isinstance(value, dict):
        out = {}
        for k, v in list(value.items())[:100]:
            ks = str(k)[:100]
            if _is_secret_key(ks):
                continue
            out[ks] = sanitize_event(v, depth + 1)
        return out
    return _safe_text(value, 1000)


def _spec_safe(value, depth=0):
    if depth > 5:
        return None
    if value is None or isinstance(value, (bool, int)):
        return value
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            return None
        return value
    if isinstance(value, str):
        return value[:64000]
    if isinstance(value, (list, tuple)):
        return [_spec_safe(x, depth + 1) for x in list(value)[:200]]
    if isinstance(value, dict):
        out = {}
        for k, v in list(value.items())[:100]:
            out[str(k)[:100]] = _spec_safe(v, depth + 1)
        return out
    try:
        return _safe_text(value, 2000)
    except Exception:
        return None


def build_worker_spec(harness, text, sid, max_steps, model, timeout=None):
    """Capture live parent thread state into a JSON-safe worker spec.

    Raises (caught by caller -> fallback to threads) if the harness looks like a
    minimal test fake missing core context attributes.
    """
    h = harness
    missing = [a for a in ("_CUR_SID_V", "_CUR_TOKEN_V", "_profile") if not hasattr(h, a)]
    if missing:
        raise ValueError("incomplete harness: %s" % ",".join(missing))
    try:
        parent_sid = str(h._CUR_SID_V.get() or "")
    except Exception:
        parent_sid = ""
    try:
        token = str(h._CUR_TOKEN_V.get() or "")
    except Exception:
        token = ""
    try:
        user = str(h._CUR_USER_V.get() or "")
    except Exception:
        user = ""
    try:
        prof = str(h._profile() or "external")
    except Exception:
        prof = "external"
    try:
        model_override = h._model_override_get()
    except Exception:
        model_override = None
    try:
        plan_mode = str(h._PLAN_MODE_V.get() or "")
    except Exception:
        plan_mode = ""
    try:
        has_toolspec = hasattr(h._TOOLSPEC_TLS, "raw")
        toolspec_raw = getattr(h._TOOLSPEC_TLS, "raw", None)
    except Exception:
        has_toolspec, toolspec_raw = False, None
    try:
        wt_dir = getattr(h._WT_TLS, "dir", None)
    except Exception:
        wt_dir = None
    try:
        sub_depth = int(getattr(h._SUB_DEPTH, "d", 0) or 0)
    except Exception:
        sub_depth = 0
    try:
        from gama_core.agent.agent_profile import current_temperature
        temperature = current_temperature()
    except Exception:
        temperature = None
    try:
        import gama_permission_profiles as _pp
        child_prof = _pp.get_active_profile()
    except Exception:
        child_prof = None
    try:
        import gama_permission_modes as _pm
        permission_mode = _pm.current_mode(str(sid or ""))
    except Exception:
        permission_mode = "default"
    try:
        budget = h._BUDGET_TLS
        budget_usd = getattr(budget, "max_usd", None)
        budget_tokens = getattr(budget, "max_tokens", None)
    except Exception:
        budget_usd, budget_tokens = None, None
    try:
        tm = getattr(h, "_TOOL_MODE_V", None)
        tool_mode = str(tm.get() or "") if tm is not None else ""
    except Exception:
        tool_mode = ""
    try:
        req_id = str(h._llm_ctx_get("request_id") or "")
        llm_sid = str(h._llm_ctx_get("sid") or "")
        llm_source = str(h._llm_ctx_get("source") or "")
    except Exception:
        req_id, llm_sid, llm_source = "", "", ""
    try:
        gi = getattr(h, "_grant_info", None)
        if callable(gi):
            _gi = gi(sid)
            eff_full = bool(isinstance(_gi, (tuple, list)) and len(_gi) >= 2
                            and _gi[0] and str(_gi[1]).lower() == "superadmin")
        else:
            eff_full = False
    except Exception:
        eff_full = False
    try:
        cwd = os.getcwd()
    except Exception:
        cwd = str(getattr(h, "WORKDIR", "") or "")
    spec = {
        "v": 1,
        "kind": "subagent_worker",
        "sub_sid": str(sid or ""),
        "parent_sid": parent_sid,
        "parent_pid": os.getpid(),
        "task": _safe_text(text, 64000),
        "max_steps": int(max_steps or 0),
        "model": (str(model) if model else None),
        "timeout_s": float(timeout) if timeout is not None else None,
        "parent_tok": token,
        "prof": prof,
        "user": user,
        "model_override": model_override,
        "plan_mode": plan_mode,
        "tool_mode": tool_mode,
        "has_toolspec": bool(has_toolspec),
        "toolspec_raw": toolspec_raw,
        "wt_dir": wt_dir,
        "cwd": cwd,
        "sub_depth": sub_depth,
        "eff_full": bool(eff_full),
        "temperature": temperature,
        "permission_mode": permission_mode,
        "child_prof": child_prof,
        "budget_usd": budget_usd,
        "budget_tokens": budget_tokens,
        "llm_req_id": req_id,
        "llm_sid": llm_sid,
        "llm_source": llm_source,
    }
    return _spec_safe(spec)


class WorkerProc:
    def __init__(self, sub_sid, parent_sid, proc, worker_dir, result_path, progress_path):
        self.sub_sid = str(sub_sid or "")
        self.parent_sid = str(parent_sid or "")
        self.proc = proc
        self.pgid = int(proc.pid)
        self.worker_dir = worker_dir
        self.result_path = result_path
        self.progress_path = progress_path
        self.events = 0
        self.events_dropped = 0
        self.descendants = set()
        self.stderr_tail = ""
        self._stderr_lock = threading.Lock()
        self._out_thread = None
        self._err_thread = None


def _register_pgid(harness, pid, sid):
    try:
        fn = getattr(harness, "_pgid_register", None)
        if callable(fn):
            fn(pid, sid)
            return
    except Exception:
        pass
    try:
        from gama_core.runtime.pgid_register import _pgid_register as _core
        _core(harness, pid, sid)
    except Exception:
        pass


def _unregister_pgid(harness, pid, sid):
    try:
        fn = getattr(harness, "_pgid_unregister", None)
        if callable(fn):
            fn(pid, sid)
            return
    except Exception:
        pass
    try:
        from gama_core.runtime.pgid_unregister import _pgid_unregister as _core
        _core(harness, pid, sid)
    except Exception:
        pass


def _reader_stdout(wp, harness, max_events):
    emit = getattr(harness, "emit_event", None)
    log = getattr(harness, "log", None)
    stream = getattr(wp.proc, "stdout", None)
    if stream is None:
        return
    try:
        while True:
            # Bounded read: never let a child allocate an unbounded line in parent RAM.
            raw = stream.readline(_MAX_EVENT_LINE + 1)
            if not raw:
                break
            if len(raw) > _MAX_EVENT_LINE:
                wp.events_dropped += 1
                while raw and not raw.endswith("\n"):
                    raw = stream.readline(65536)
                continue
            line = str(raw or "").strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except Exception:
                wp.events_dropped += 1
                continue
            if not isinstance(msg, dict):
                wp.events_dropped += 1
                continue
            ev = msg.get("ev")
            if ev == "event":
                if wp.events >= max_events:
                    wp.events_dropped += 1
                    continue
                d = sanitize_event(msg.get("d"))
                if not isinstance(d, dict):
                    wp.events_dropped += 1
                    continue
                # Child events may only target the worker session, never the parent SID.
                d["sid"] = wp.sub_sid
                wp.events += 1
                try:
                    if callable(emit):
                        emit(d)
                except Exception:
                    pass
            elif ev == "log":
                try:
                    if callable(log):
                        log("SUBAGENT_WORKER[%s]: %s" % (
                            wp.sub_sid[:16], _safe_text(msg.get("m"), 400)))
                except Exception:
                    pass
            elif ev == "result":
                continue
            else:
                wp.events_dropped += 1
    except Exception:
        pass


def _reader_stderr(wp):
    stream = getattr(wp.proc, "stderr", None)
    if stream is None:
        return
    try:
        while True:
            chunk = stream.read(1024)
            if not chunk:
                break
            with wp._stderr_lock:
                wp.stderr_tail = (wp.stderr_tail + chunk)[-8192:]
    except Exception:
        pass


def _worker_env():
    env = dict(os.environ)
    env["GAMA_SUBAGENT_WORKER"] = "1"
    env["GAMA_SUBAGENT_ISOLATION"] = "thread"
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONSAFEPATH"] = "1"
    root = str(pathlib.Path(__file__).resolve().parents[2])
    # Do not inherit arbitrary PYTHONPATH entries: only the trusted install root.
    env["PYTHONPATH"] = root
    return env


def spawn_worker(harness, spec):
    """Spawn worker process; returns WorkerProc. Raises on spawn-phase failure."""
    sub_sid = str(spec.get("sub_sid") or "sub")
    worker_dir = tempfile.mkdtemp(prefix="gama_subagent_%s_" % sub_sid[-8:])
    try:
        os.chmod(worker_dir, 0o700)
    except Exception:
        pass
    result_path = os.path.join(worker_dir, "result.json")
    progress_path = os.path.join(worker_dir, "progress.json")
    child_spec = dict(spec)
    child_spec.update({"result_path": result_path, "progress_path": progress_path,
                       "worker_dir": worker_dir})
    env = _worker_env()
    try:
        proc = subprocess.Popen(
            [sys.executable, "-m", "gama_core.agent.subagent_worker"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace", bufsize=1,
            env=env, cwd=worker_dir, start_new_session=True, close_fds=True)
    except Exception:
        try:
            shutil.rmtree(worker_dir, ignore_errors=True)
        except Exception:
            pass
        raise
    wp = WorkerProc(sub_sid, spec.get("parent_sid") or "", proc, worker_dir,
                    result_path, progress_path)
    try:
        _register_pgid(harness, proc.pid, sub_sid)
        with _WORKERS_LOCK:
            _WORKERS[sub_sid] = wp
        try:
            upd = getattr(harness, "_subagent_active_update", None)
            if callable(upd):
                upd(sub_sid, worker_pid=proc.pid, worker_pgid=proc.pid)
        except Exception:
            pass
        max_events = int(os.environ.get("GAMA_SUBAGENT_WORKER_MAX_EVENTS", _MAX_EVENTS_DEFAULT) or _MAX_EVENTS_DEFAULT)
        wp._out_thread = threading.Thread(target=_reader_stdout, args=(wp, harness, max_events),
                                          daemon=True, name="sub-worker-out")
        wp._err_thread = threading.Thread(target=_reader_stderr, args=(wp,),
                                          daemon=True, name="sub-worker-err")
        wp._out_thread.start()
        wp._err_thread.start()
        if proc.stdin is not None:
            try:
                proc.stdin.write(json.dumps(child_spec, ensure_ascii=False))
                proc.stdin.flush()
                proc.stdin.close()
            except Exception:
                pass
        return wp
    except Exception:
        try:
            kill_worker_group(wp, reason="spawn_error", grace=0.05)
        except Exception:
            pass
        try:
            _cleanup_worker(harness, wp)
        except Exception:
            pass
        raise


def _descendant_pids(root_pid):
    """Best-effort Linux /proc descendant scan (catches children that called setsid)."""
    try:
        root_pid = int(root_pid)
    except Exception:
        return []
    if not os.path.isdir("/proc"):
        return []
    cmap = {}
    try:
        entries = os.listdir("/proc")
    except Exception:
        return []
    for ent in entries:
        if not str(ent).isdigit():
            continue
        try:
            with open("/proc/%s/stat" % ent, "r", encoding="utf-8", errors="replace") as fh:
                data = fh.read()
            rp = data.rfind(")")
            if rp < 0:
                continue
            parts = data[rp + 2:].split()
            ppid = int(parts[1])
            cmap.setdefault(ppid, []).append(int(ent))
        except Exception:
            continue
    out = []
    seen = {root_pid}
    stack = [root_pid]
    while stack:
        cur = stack.pop()
        for kid in cmap.get(cur, []):
            if kid not in seen:
                seen.add(kid)
                out.append(kid)
                stack.append(kid)
    return out


def _pid_alive(pid):
    try:
        os.kill(int(pid), 0)
        return True
    except Exception:
        return False


def _kill_pid(pid, sig):
    try:
        os.kill(int(pid), sig)
        return True
    except Exception:
        return False


def kill_worker_group(wp, reason="timeout", grace=None):
    """TERM the worker process group + best-effort PID descendants, wait grace, then KILL."""
    if grace is None:
        grace = float(os.environ.get("GAMA_SUBAGENT_KILL_GRACE", "0.5") or 0.5)
    signals = []
    t0 = time.time()
    pgid = int(wp.pgid)
    descendants = set(_descendant_pids(pgid))
    if wp.proc.poll() is None:
        try:
            os.killpg(pgid, signal.SIGTERM)
            signals.append("SIGTERM")
        except Exception:
            pass
        for pid in list(descendants):
            _kill_pid(pid, signal.SIGTERM)
        end = time.time() + max(0.0, float(grace))
        while time.time() < end and (
                wp.proc.poll() is None or any(_pid_alive(p) for p in descendants)):
            time.sleep(0.02)
    if wp.proc.poll() is None:
        try:
            os.killpg(pgid, signal.SIGKILL)
            signals.append("SIGKILL")
        except Exception:
            pass
        for pid in list(descendants) + list(_descendant_pids(pgid)):
            _kill_pid(pid, signal.SIGKILL)
        try:
            wp.proc.wait(timeout=1.0)
        except Exception:
            pass
    # final group + descendant sweep in case children survived the leader
    for pid in list(descendants) + list(_descendant_pids(pgid)):
        _kill_pid(pid, signal.SIGKILL)
    try:
        os.killpg(pgid, signal.SIGKILL)
        if "SIGKILL" not in signals:
            signals.append("SIGKILL")
    except Exception:
        pass
    try:
        wp.proc.wait(timeout=1.0)
    except Exception:
        pass
    return {"signals": signals, "exit": wp.proc.returncode,
            "waited_ms": int((time.time() - t0) * 1000), "reason": str(reason)}


def _read_json_file(path, max_bytes=8 * 1024 * 1024):
    try:
        st = os.stat(path)
        if st.st_size > max_bytes:
            return None
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _cancelled_now(harness, wp):
    try:
        sf = getattr(harness, "_stop_flagged", None)
        if callable(sf):
            if wp.sub_sid and sf(wp.sub_sid):
                return True
            if wp.parent_sid and sf(wp.parent_sid):
                return True
    except Exception:
        pass
    try:
        from gama_core.agent.cancel_token import is_cancelled
        if wp.sub_sid and is_cancelled(wp.sub_sid):
            return True
    except Exception:
        pass
    return False


def _cleanup_worker(harness, wp, keep=None):
    if keep is None:
        keep = _env_true("GAMA_SUBAGENT_WORKER_KEEP", "") in ("1", "true", "yes", "on")
    try:
        _unregister_pgid(harness, wp.pgid, wp.sub_sid)
    except Exception:
        pass
    with _WORKERS_LOCK:
        if _WORKERS.get(wp.sub_sid) is wp:
            _WORKERS.pop(wp.sub_sid, None)
    if threading.current_thread() is not wp._out_thread and wp._out_thread is not None:
        try:
            wp._out_thread.join(timeout=0.5)
        except Exception:
            pass
    if threading.current_thread() is not wp._err_thread and wp._err_thread is not None:
        try:
            wp._err_thread.join(timeout=0.5)
        except Exception:
            pass
    out_alive = bool(wp._out_thread is not None and wp._out_thread.is_alive())
    err_alive = bool(wp._err_thread is not None and wp._err_thread.is_alive())
    for pipe, alive in ((getattr(wp.proc, "stdin", None), False),
                        (getattr(wp.proc, "stdout", None), out_alive),
                        (getattr(wp.proc, "stderr", None), err_alive)):
        if alive:
            continue  # never block closing a pipe held by a still-blocked reader thread
        try:
            if pipe is not None:
                pipe.close()
        except Exception:
            pass
    if not keep:
        try:
            shutil.rmtree(wp.worker_dir, ignore_errors=True)
        except Exception:
            pass


def wait_worker(harness, wp, timeout, cancel_check=None):
    """Wait for worker exit/cancel/deadline; returns a result dict."""
    try:
        timeout_s = float(timeout) if timeout is not None else 0.0
    except Exception:
        timeout_s = 0.0
    deadline = (time.monotonic() + max(0.0, timeout_s)) if timeout is not None else None
    reason = ""
    while True:
        try:
            wp.descendants.update(_descendant_pids(wp.pgid))
        except Exception:
            pass
        if wp.proc.poll() is not None:
            break
        if callable(cancel_check):
            try:
                if cancel_check():
                    reason = "cancelled"
                    break
            except Exception:
                pass
        if _cancelled_now(harness, wp):
            reason = "cancelled"
            break
        if deadline is not None and time.monotonic() >= deadline:
            reason = "timeout"
            break
        time.sleep(0.05)
    if reason:
        kill_info = kill_worker_group(wp, reason=reason)
        partial = _read_json_file(wp.progress_path, 1024 * 1024) or {}
        if reason == "timeout":
            try:
                dm = getattr(harness, "_deadline_mark", None)
                if callable(dm):
                    dm(wp.sub_sid)
                sf = getattr(harness, "_stop_flag_set", None)
                if callable(sf):
                    sf(wp.sub_sid)
            except Exception:
                pass
            out = {
                "ok": False, "timeout": True, "status": "harness_timeout",
                "engine": "timeout", "deadline_s": int(timeout_s), "cap_bound": True,
                "reason": "envelope_timeout", "worker": True,
                "say": "Subagent killed after %ds (worker process group TERM/KILL); not a success."
                       % int(timeout_s),
                "steps": int(partial.get("steps") or 0),
                "tool_calls": int(partial.get("tool_calls") or 0),
                "phase": partial.get("phase"), "last_tool": partial.get("last_tool"),
                "partial": bool(partial), "trajectory_tail": partial.get("trajectory_tail") or [],
                "killed_pgid": wp.pgid, "kill_signals": kill_info.get("signals") or [],
                "exit_code": kill_info.get("exit"), "kill_ms": kill_info.get("waited_ms"),
                "worker_events": wp.events, "worker_events_dropped": wp.events_dropped,
            }
            if isinstance(partial.get("usage"), dict) and partial["usage"].get("llm_calls"):
                out["usage"] = partial["usage"]
        else:
            out = {
                "ok": False, "stopped": True, "cancelled": True, "status": "cancelled",
                "engine": "cancelled", "worker": True,
                "say": "Subagent cancelled (worker process group killed).",
                "steps": int(partial.get("steps") or 0),
                "tool_calls": int(partial.get("tool_calls") or 0),
                "phase": partial.get("phase"), "last_tool": partial.get("last_tool"),
                "partial": bool(partial), "trajectory_tail": partial.get("trajectory_tail") or [],
                "killed_pgid": wp.pgid, "kill_signals": kill_info.get("signals") or [],
                "exit_code": kill_info.get("exit"), "kill_ms": kill_info.get("waited_ms"),
                "worker_events": wp.events, "worker_events_dropped": wp.events_dropped,
            }
            if isinstance(partial.get("usage"), dict) and partial["usage"].get("llm_calls"):
                out["usage"] = partial["usage"]
        _cleanup_worker(harness, wp)
        return out
    # normal exit: reap any lingering descendants first so reader pipes reach EOF
    try:
        wp.proc.wait(timeout=1.0)
    except Exception:
        pass
    try:
        os.killpg(wp.pgid, signal.SIGKILL)
    except Exception:
        pass
    for pid in list(wp.descendants):
        _kill_pid(pid, signal.SIGKILL)
    if wp._out_thread is not None:
        try:
            wp._out_thread.join(timeout=0.5)
        except Exception:
            pass
    if wp._err_thread is not None:
        try:
            wp._err_thread.join(timeout=0.5)
        except Exception:
            pass
    with wp._stderr_lock:
        stderr_tail = wp.stderr_tail[-1000:]
    result = _read_json_file(wp.result_path)
    rc = wp.proc.returncode
    _cleanup_worker(harness, wp)
    if not isinstance(result, dict):
        return {"ok": False, "err": "worker_no_result rc=%s" % rc,
                "say": ("worker_no_result rc=%s" % rc) + ((": " + stderr_tail[-400:]) if stderr_tail else ""),
                "steps": 0, "worker": True, "worker_pid": wp.pgid,
                "worker_exit": rc, "stderr_tail": stderr_tail, "engine": "worker_error"}
    out = dict(result)
    out["worker"] = True
    out["worker_pid"] = wp.pgid
    out["worker_exit"] = rc
    out["worker_events"] = wp.events
    out["worker_events_dropped"] = wp.events_dropped
    if stderr_tail and "stderr_tail" not in out:
        out["stderr_tail"] = stderr_tail
    return out


def run_subagent_worker(harness, text, sid, max_steps, model, timeout=None):
    """Run a subagent in a killable process group; None means fall back to threads."""
    ok, _why = worker_available(harness, sid)
    if not ok:
        return None
    try:
        spec = build_worker_spec(harness, text, sid, max_steps, model, timeout=timeout)
    except Exception:
        return None
    _mode = str(spec.get("permission_mode") or "").strip()
    if _mode and _mode not in ("yolo", "plan"):
        return None
    try:
        wp = spawn_worker(harness, spec)
    except Exception:
        return None
    try:
        return wait_worker(harness, wp, timeout)
    except Exception as exc:
        try:
            kill_worker_group(wp, reason="wait_error", grace=0.05)
        except Exception:
            pass
        try:
            _cleanup_worker(harness, wp)
        except Exception:
            pass
        return {"ok": False, "err": "worker_error: %s" % str(exc)[:200],
                "say": "Worker error: %s" % str(exc)[:200], "steps": 0,
                "worker": True, "worker_pid": int(getattr(wp, "pgid", 0) or 0)}


def shutdown_all_workers(grace=0.2):
    """Kill all tracked worker groups (atexit/best-effort)."""
    with _WORKERS_LOCK:
        workers = list(_WORKERS.values())
    for wp in workers:
        try:
            kill_worker_group(wp, reason="shutdown", grace=grace)
        except Exception:
            pass
        try:
            _cleanup_worker(None, wp)
        except Exception:
            pass
    return len(workers)


atexit.register(shutdown_all_workers)
