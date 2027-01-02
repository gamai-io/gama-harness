"""Tool-driven plan/act mode (PLAN_MODE_V2).

Minimal-safe companion to the existing plan()/exit_plan() tools.  It lets the
model explicitly enter/exit plan mode, inspect status, and update ONLY the
current session's plan artifact.  Live harness helpers are resolved with
getattr fallbacks so characterization tests can use a tiny fake harness.
"""
import os as _os_std
import re as _re_std
import time as _time_std

_PLAN_ID_RE = _re_std.compile(r"^[A-Za-z0-9_.-]{1,80}$")
_MAX_PLAN_BYTES = 64000
_VALID_ACTIONS = ("enter", "exit", "update", "status")


def _mod(harness, name, default):
    v = getattr(harness, name, None)
    return v if v is not None else default


def _sid_of(harness, args):
    sid = str(args.get("sid") or "").strip()
    if not sid:
        try:
            fn = getattr(harness, "_cur_sid_now", None)
            if callable(fn):
                sid = str(fn() or "")
        except Exception:
            sid = ""
    return (sid or "default")[:120]


def _plans_root(harness):
    root = str(getattr(harness, "PLANS_DIR", "") or "")
    if root:
        return root
    data = str(getattr(harness, "DATA_DIR", "") or "")
    if data:
        return _os_std.path.join(data, "plans")
    fn = getattr(harness, "_plan_path", None)
    if callable(fn):
        try:
            return _os_std.path.dirname(str(fn("_probe_")))
        except Exception:
            pass
    return ""


def _set_sid_mode(harness, sid, mode):
    fn = getattr(harness, "_plan_sid_set", None)
    if callable(fn):
        try:
            return bool(fn(sid, mode))
        except Exception:
            return False
    modes = getattr(harness, "PLAN_MODES", None)
    if isinstance(modes, dict):
        lock = getattr(harness, "PLAN_MODES_LOCK", None)
        try:
            if lock is not None:
                with lock:
                    modes[sid] = mode
            else:
                modes[sid] = mode
            save = getattr(harness, "_plan_modes_save", None)
            if callable(save):
                try:
                    save()
                except Exception:
                    pass
            return True
        except Exception:
            return False
    return False


def _get_sid_mode(harness, sid):
    fn = getattr(harness, "_plan_sid_mode", None)
    if callable(fn):
        try:
            return str(fn(sid) or "").strip().lower()
        except Exception:
            return ""
    modes = getattr(harness, "PLAN_MODES", None)
    if isinstance(modes, dict):
        try:
            return str(modes.get(sid) or "").strip().lower()
        except Exception:
            return ""
    return ""


def _set_ctx_mode(harness, mode):
    fn = getattr(harness, "_plan_mode_set", None)
    if callable(fn):
        try:
            fn(mode)
            return True
        except Exception:
            return False
    cv = getattr(harness, "_PLAN_MODE_V", None)
    if cv is not None:
        try:
            cv.set(mode)
            return True
        except Exception:
            return False
    return False


def _get_ctx_mode(harness):
    cv = getattr(harness, "_PLAN_MODE_V", None)
    if cv is not None:
        try:
            return str(cv.get() or "").strip().lower()
        except Exception:
            pass
    fn = getattr(harness, "_plan_mode_active", None)
    if callable(fn):
        try:
            return "plan" if fn() else ""
        except Exception:
            return ""
    return ""


def _is_active(harness, sid):
    fn = getattr(harness, "_plan_mode_active", None)
    if callable(fn):
        try:
            if fn():
                return True
        except Exception:
            pass
    ctx = _get_ctx_mode(harness)
    if ctx:
        return ctx == "plan"
    return _get_sid_mode(harness, sid) == "plan"


def _norm_steps(raw):
    out = []
    if isinstance(raw, list):
        for it in raw[:100]:
            if isinstance(it, dict):
                text = str(it.get("text") or it.get("task") or "").strip()
                st = str(it.get("status") or "todo").strip().lower()
            else:
                text, st = str(it).strip(), "todo"
            if not text:
                continue
            if st not in ("todo", "doing", "done"):
                st = "todo"
            out.append({"text": text[:500], "status": st})
    return out


def _plan_path_for(harness, pid):
    fn = getattr(harness, "_plan_path", None)
    if callable(fn):
        try:
            p = str(fn(pid) or "")
            if p:
                return p
        except Exception:
            pass
    root = _plans_root(harness)
    if not root:
        return ""
    return _os_std.path.join(root, "%s.md" % pid)


def _fallback_make(harness, sid, text):
    root = _plans_root(harness)
    if not root:
        return {"ok": False, "err": "plan storage unavailable"}
    os_mod = _mod(harness, "os", _os_std)
    time_mod = _mod(harness, "time", _time_std)
    try:
        _now = time_mod.time()
    except Exception:
        _now = _time_std.time()
    try:
        _rand = os_mod.urandom(3).hex()
    except Exception:
        _rand = "%06x" % int((_now * 1000000) % 0xFFFFFF)
    pid = "plan-%s-%s" % (_time_std.strftime("%Y%m%d-%H%M%S", _time_std.localtime(_now)), _rand)
    path = _plan_path_for(harness, pid)
    body = "# Plan %s\n\n- **Sesija:** `%s`\n- **Mod:** plan (bez pisanja i akcija)\n\n## Cilj\n\n%s\n" % (
        pid, str(sid), str(text or "(bez teksta)")[:1000])
    try:
        os_mod.makedirs(root, exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(body)
        os_mod.replace(tmp, path)
    except Exception as e:
        return {"ok": False, "err": "plan write: %s" % str(e)[:140]}
    try:
        fn = getattr(harness, "_PLAN_BY_SID", None)
        lock = getattr(harness, "_PLAN_BY_SID_LOCK", None)
        if isinstance(fn, dict):
            rec = {"plan_id": pid, "path": path, "ts": _now}
            if lock is not None:
                with lock:
                    fn[str(sid or "")[:120]] = rec
            else:
                fn[str(sid or "")[:120]] = rec
    except Exception:
        pass
    return {"ok": True, "plan_id": pid, "path": path}


def _current(harness, sid):
    fn = getattr(harness, "_plan_current", None)
    if callable(fn):
        try:
            rec = fn(sid)
            return dict(rec) if isinstance(rec, dict) else None
        except Exception:
            return None
    by = getattr(harness, "_PLAN_BY_SID", None)
    lock = getattr(harness, "_PLAN_BY_SID_LOCK", None)
    if isinstance(by, dict):
        try:
            if lock is not None:
                with lock:
                    rec = by.get(str(sid or "")[:120])
            else:
                rec = by.get(str(sid or "")[:120])
            return dict(rec) if isinstance(rec, dict) else None
        except Exception:
            return None
    return None


def _valid_pid(harness, pid):
    fn = getattr(harness, "_plan_id_ok", None)
    if callable(fn):
        try:
            if fn(pid):
                return True
        except Exception:
            pass
        return False
    p = str(pid or "")
    return bool(_PLAN_ID_RE.match(p)) and ".." not in p


def _inside_root(root, path):
    try:
        rr = _os_std.path.realpath(root)
        rp = _os_std.path.realpath(path)
    except Exception:
        return False
    return rp == rr or rp.startswith(rr + _os_std.sep)


def _enter(harness, args, sid):
    _set_sid_mode(harness, sid, "plan")
    _set_ctx_mode(harness, "plan")
    goal = " ".join(str(args.get("goal") or "").split())[:1000]
    steps = _norm_steps(args.get("steps"))
    plan_txt = str(args.get("plan") or args.get("content") or "").strip()
    if not plan_txt and (goal or steps):
        parts = []
        if goal:
            parts.append(goal)
        for st in steps:
            parts.append(st["text"])
        plan_txt = "\n".join(parts)
    explicit = bool(plan_txt or goal or steps)
    rec = _current(harness, sid)
    made = None
    if explicit or not rec:
        text = plan_txt or "Plan mode"
        make_fn = getattr(harness, "_plan_make", None)
        if callable(make_fn):
            try:
                made = make_fn(sid, text)
            except Exception as e:
                made = {"ok": False, "err": str(e)[:160]}
        else:
            made = _fallback_make(harness, sid, text)
        if isinstance(made, dict) and made.get("ok"):
            rec = {"plan_id": made.get("plan_id") or "", "path": made.get("path") or made.get("plan_path") or ""}
        elif not rec:
            rec = {}
    pid = str((rec or {}).get("plan_id") or "")
    path = str((rec or {}).get("path") or "")
    if pid and not path:
        path = _plan_path_for(harness, pid)
    out = {"ok": True, "action": "enter", "sid": sid, "mode": "plan", "plan_mode": "plan",
           "plan_id": pid, "plan_path": path, "path": path}
    if goal:
        out["goal"] = goal
    if steps:
        out["steps"] = steps
    if isinstance(made, dict) and not made.get("ok"):
        out["plan_note"] = str(made.get("err") or "plan artefact not created")[:200]
    return out


def _exit(harness, args, sid):
    rec = _current(harness, sid) or {}
    pid = str(rec.get("plan_id") or "")
    path = str(rec.get("path") or (_plan_path_for(harness, pid) if pid else ""))
    # SECURITY: model-initiated exit cannot self-approve out of plan mode.
    # Only the operator approval endpoint (POST /plan/<id>/build {sid}) or
    # another explicit user action may switch plan -> act.
    cur = _get_sid_mode(harness, sid) or _get_ctx_mode(harness)
    if _is_active(harness, sid) or cur == "plan":
        return {"ok": True, "action": "exit", "sid": sid, "mode": "plan",
                "plan_mode": "plan", "needs_approval": True, "approved": False,
                "plan_id": pid, "plan_path": path,
                "hint": "Plan approval required: POST /plan/%s/build {sid} (user approval)." % (pid or "<id>")}
    return {"ok": True, "action": "exit", "sid": sid, "mode": "act", "plan_mode": "act",
            "plan_id": pid, "plan_path": path}


def _status(harness, args, sid):
    active = _is_active(harness, sid)
    ctx = _get_ctx_mode(harness)
    sid_mode = _get_sid_mode(harness, sid)
    if active or ctx == "plan" or sid_mode == "plan":
        mode = "plan"
    else:
        mode = sid_mode or ctx or "act"
    rec = _current(harness, sid) or {}
    pid = str(rec.get("plan_id") or "")
    path = str(rec.get("path") or "")
    if not path and pid:
        path = _plan_path_for(harness, pid)
    return {"ok": True, "action": "status", "sid": sid, "mode": mode, "plan_mode": mode,
            "active": bool(active), "has_plan": bool(pid and path),
            "plan_id": pid, "plan_path": path}


def _find_step_lines(text):
    lines = text.splitlines()
    start, end = 0, len(lines)
    _heading = -1
    for i, line in enumerate(lines):
        if line.strip().lower().startswith("## koraci"):
            _heading = i  # prefer the latest Koraci section (append semantics)
    if _heading >= 0:
        start = _heading + 1
    if start:
        for j in range(start, len(lines)):
            if lines[j].startswith("## "):
                end = j
                break
    cand = []
    box_re = _re_std.compile(r"^\s*(?:[-*]\s+)?\[[ xX~]\]\s+")
    num_re = _re_std.compile(r"^\s*\d+[.)]\s+(?:\[[ xX~]\]\s+)?\S")
    for i in range(start, end):
        if box_re.match(lines[i]) or num_re.match(lines[i]):
            cand.append(i)
    if not cand:
        for i, line in enumerate(lines):
            if box_re.match(line):
                cand.append(i)
    return lines, cand


def _step_mark(status):
    st = str(status or "").strip().lower()
    if st in ("done", "complete", "completed", "finished", "x", "true", "1", "yes"):
        return "x", "done"
    if st in ("doing", "in_progress", "in-progress", "progress", "active", "started", "~"):
        return "~", "doing"
    return " ", "todo"


def _apply_step_status(text, step_index, status):
    try:
        idx_raw = int(step_index)
    except Exception:
        return None, "step_index must be an integer"
    lines, cand = _find_step_lines(text)
    if not cand:
        return None, "no steps found in plan"
    n = len(cand)
    if idx_raw == 0:
        idx = 0
    else:
        idx = idx_raw - 1
    if idx < 0 or idx >= n:
        return None, "step_index out of range (0..%d or 1..%d)" % (n - 1, n)
    li = cand[idx]
    mark, norm_st = _step_mark(status)
    line = lines[li]
    m_box = _re_std.match(r"^(\s*(?:[-*]\s+|\d+[.)]\s+)?)(\[[^\]]\])(\s+)(.*)$", line)
    if m_box:
        lines[li] = m_box.group(1) + "[" + mark + "]" + m_box.group(3) + m_box.group(4)
    else:
        m_num = _re_std.match(r"^(\s*\d+[.)]\s+)(.*)$", line)
        if m_num:
            lines[li] = m_num.group(1) + "[" + mark + "] " + m_num.group(2)
        else:
            lines[li] = ("- [" + mark + "] " + line.strip())
    out = "\n".join(lines)
    if text.endswith("\n"):
        out += "\n"
    return (out, norm_st), None


def _replace_steps_section(text, steps):
    block = "\n".join("%d. %s" % (i, s["text"]) for i, s in enumerate(steps, 1)) if steps else ""
    if _re_std.search(r"(?m)^## Koraci\s*$", text):
        pat = _re_std.compile(r"(?ms)(^## Koraci\s*\n)(.*?)(?=^## |\Z)")
        def _rep(m):
            return m.group(1) + "\n" + block + "\n\n"
        return pat.sub(_rep, text, count=1)
    if not block:
        return text
    sep = "" if (not text or text.endswith("\n")) else "\n"
    return text + sep + "\n## Koraci\n\n" + block + "\n"


def _update(harness, args, sid):
    os_mod = _mod(harness, "os", _os_std)
    root = _plans_root(harness)
    if not root:
        return {"ok": False, "err": "plan storage unavailable"}
    root = str(root)
    rec = _current(harness, sid)
    if not rec:
        return {"ok": False, "err": "no current plan artifact for this session"}
    pid = str(args.get("plan_id") or rec.get("plan_id") or "").strip()
    rec_pid = str(rec.get("plan_id") or "").strip()
    if not pid or (rec_pid and pid != rec_pid):
        return {"ok": False, "err": "plan_id does not belong to current session plan"}
    if not _valid_pid(harness, pid):
        return {"ok": False, "err": "invalid plan_id"}
    rec_path = str(rec.get("path") or "")
    path = rec_path or _plan_path_for(harness, pid)
    if not path:
        return {"ok": False, "err": "plan path unavailable"}
    if not _inside_root(root, path):
        return {"ok": False, "err": "plan path is outside plan storage"}
    try:
        if _os_std.path.realpath(path) != _os_std.path.realpath(_os_std.path.join(root, "%s.md" % pid)):
            return {"ok": False, "err": "plan path does not match plan_id"}
    except Exception:
        return {"ok": False, "err": "plan path validation failed"}
    if args.get("path"):
        try:
            if _os_std.path.realpath(str(args.get("path"))) != _os_std.path.realpath(path):
                return {"ok": False, "err": "path does not belong to current session plan"}
        except Exception:
            return {"ok": False, "err": "invalid path"}
    cur_text = ""
    if os_mod.path.isfile(path):
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                cur_text = f.read()
        except Exception as e:
            return {"ok": False, "err": "plan read: %s" % str(e)[:140]}
        m_sid = _re_std.search(r"- \*\*Sesija:\*\*\s*`([^`]*)`", cur_text)
        if m_sid and str(m_sid.group(1)) != str(sid):
            return {"ok": False, "err": "plan artifact does not belong to current session"}
    new_text = cur_text
    did = False
    if "content" in args or "replace" in args:
        val = args.get("content") if "content" in args else args.get("replace")
        new_text = str(val if val is not None else "")
        did = True
    if "append" in args and args.get("append") is not None:
        add = str(args.get("append"))
        if new_text and not new_text.endswith("\n"):
            new_text += "\n"
        new_text += add
        did = True
    old_s = args.get("old")
    if old_s is None:
        old_s = args.get("old_string")
    new_s = args.get("new")
    if new_s is None:
        new_s = args.get("new_string")
    if old_s is not None:
        old_s = str(old_s)
        new_s = "" if new_s is None else str(new_s)
        if not old_s:
            return {"ok": False, "err": "old text is required"}
        if old_s not in new_text:
            return {"ok": False, "err": "old text not found in current plan"}
        if args.get("replace_all"):
            new_text = new_text.replace(old_s, new_s)
        else:
            new_text = new_text.replace(old_s, new_s, 1)
        did = True
    if "steps" in args and args.get("steps") is not None:
        st = _norm_steps(args.get("steps"))
        if not st:
            return {"ok": False, "err": "steps empty after normalization"}
        new_text = _replace_steps_section(new_text, st)
        did = True
    if "step_index" in args and args.get("step_index") is not None:
        res, err = _apply_step_status(new_text, args.get("step_index"), args.get("status"))
        if err:
            return {"ok": False, "err": err}
        new_text, norm_st = res
        did = True
    else:
        norm_st = None
    if not did:
        return {"ok": False, "err": "nothing to update (use content/append/old+new/step_index/steps)"}
    size = len(new_text.encode("utf-8"))
    if size > _MAX_PLAN_BYTES:
        return {"ok": False, "err": "plan update too large (max %d bytes)" % _MAX_PLAN_BYTES}
    try:
        parent = _os_std.path.dirname(path)
        if parent:
            os_mod.makedirs(parent, exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(new_text)
            try:
                f.flush()
                os_mod.fsync(f.fileno())
            except Exception:
                pass
        os_mod.replace(tmp, path)
    except Exception as e:
        try:
            if os_mod.path.exists(path + ".tmp"):
                os_mod.remove(path + ".tmp")
        except Exception:
            pass
        return {"ok": False, "err": "plan write: %s" % str(e)[:140]}
    out = {"ok": True, "action": "update", "sid": sid, "plan_id": pid, "plan_path": path,
           "path": path, "bytes": size, "chars": len(new_text)}
    if norm_st:
        out["status"] = norm_st
    return out


def plan_mode(harness, args):
    """PLAN_MODE_V2: explicit enter|exit|update|status over the current session plan."""
    a = args if isinstance(args, dict) else {}
    action = str(a.get("action") or "status").strip().lower()
    if action not in _VALID_ACTIONS:
        return {"ok": False, "err": "action must be: %s" % "|".join(_VALID_ACTIONS)}
    sid = _sid_of(harness, a)
    if action == "enter":
        return _enter(harness, a, sid)
    if action == "exit":
        return _exit(harness, a, sid)
    if action == "update":
        return _update(harness, a, sid)
    return _status(harness, a, sid)


_plan_mode = plan_mode
