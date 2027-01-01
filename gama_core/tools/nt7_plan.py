"""Extracted from gama_harness (gama_nt7_plan); live harness context resolved at call time."""


def nt7_plan(harness, args):
    """NATIVE_TOOLS_7_V1: native plan mode -> todo_write storage + plan artefakt."""
    h = harness
    _TODO_FILE = h._TODO_FILE
    _cur_sid_now = h._cur_sid_now
    _nt_todo_write = h._nt_todo_write
    _plan_make = h._plan_make
    _a = args if isinstance(args, dict) else {}
    _goal = " ".join(str(_a.get("goal") or "").split())[:1000]
    if not _goal:
        return {"ok": False, "err": "goal je obavezan"}
    _sid = str(_a.get("sid") or "").strip()
    if not _sid:
        try:
            _sid = str(_cur_sid_now() or "")
        except Exception:
            _sid = ""
    _sid = (_sid or "default")[:120]
    _raw = _a.get("steps")
    _items = []
    if isinstance(_raw, list):
        for _it in _raw[:100]:
            if isinstance(_it, dict):
                _t = str(_it.get("text") or _it.get("task") or "").strip()
                _st = str(_it.get("status") or "todo").strip().lower()
            else:
                _t, _st = str(_it).strip(), "todo"
            if not _t:
                continue
            if _st not in ("todo", "doing", "done"):
                _st = "todo"
            _items.append({"text": _t[:500], "status": _st})
    if not _items:
        _items = [{"text": "Procitati relevantne fajlove i utvrditi trenutno stanje.", "status": "todo"},
                  {"text": "Definisati opseg i fajlove za izmjenu.", "status": "todo"},
                  {"text": "Izvesti izmjene i verifikovati dokazom (test/komanda).", "status": "todo"}]
    _todo = _nt_todo_write({"items": _items, "sid": _sid})
    if not _todo.get("ok"):
        return {"ok": False, "err": "todo_write: %s" % str(_todo.get("err"))[:200]}
    _pf = _plan_make(_sid, _goal + "\n" + "\n".join(_x["text"] for _x in _items))
    _done = sum(1 for _x in _items if _x["status"] == "done")
    _next = next((_x["text"] for _x in _items if _x["status"] != "done"), "")
    _res = {"ok": True, "sid": _sid, "goal": _goal, "plan_mode": "plan",
            "steps": _items, "items": _todo.get("items") or _items,
            "count": len(_items), "done": _done, "next": _next,
            "path": _pf.get("path") if _pf.get("ok") else "", "todos": _TODO_FILE}
    if not _pf.get("ok"):
        _res["plan_note"] = str(_pf.get("err") or "plan artefakt nije upisan")[:200]
    return _res


