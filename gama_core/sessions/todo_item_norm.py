"""Extracted from gama_harness (_todo_item_norm) into gama_core.sessions.todo_item_norm; live harness context resolved at call time."""


def _todo_item_norm(harness, it):
    h = harness
    if isinstance(it, dict):
        _t = str(it.get("text") or it.get("task") or it.get("title") or "").strip()
        _done = it.get("done")
        _st = str(it.get("status") or "").strip().lower()
        if _done is None:
            _done = (_st == "done")
        if _st not in ("todo", "doing", "done"):
            _st = "done" if _done else "todo"
    else:
        _t, _done, _st = str(it).strip(), False, "todo"
    if not _t:
        return None
    return {"text": _t[:500], "done": bool(_done), "status": _st}

