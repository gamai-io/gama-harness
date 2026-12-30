"""Board task queue tool extracted from gama_harness (NATIVE_TOOLS_3_V1)."""
from __future__ import annotations


def board_tool(args, board_path, lock, id_re, max_board, load_fn, save_fn, time_mod=None, os_mod=None):
    """NATIVE_TOOLS_3_V1: post|claim|update|list|done nad _board.json (claim atomicki)."""
    import os as _osd, time as _timed
    os = os_mod if os_mod is not None else _osd
    time = time_mod if time_mod is not None else _timed
    _act = str(args.get("action") or "list").strip().lower()
    if _act not in ("post", "claim", "update", "list", "done"):
        return {"ok": False, "err": "action must be post|claim|update|list|done"}
    _id = str(args.get("id") or "").strip()
    if _act in ("claim", "update", "done") and not id_re.match(_id or ""):
        return {"ok": False, "err": "id je obavezan"}
    if _act == "post":
        _task = str(args.get("task") or args.get("text") or "").strip()
        if not _task:
            return {"ok": False, "err": "task je obavezan"}
        _id = _id if id_re.match(_id or "") else "b-%s" % os.urandom(4).hex()
        _rec = {"id": _id, "task": _task[:2000], "owner": str(args.get("owner") or "")[:80],
                "status": "open", "ts": time.time(), "heartbeat": time.time(),
                "note": str(args.get("note") or "")[:1000], "proof": str(args.get("proof") or "")[:2000]}
        with lock:
            _d = load_fn(board_path, {"tasks": {}})
            _t = _d.get("tasks") if isinstance(_d.get("tasks"), dict) else {}
            if _id in _t:
                return {"ok": False, "err": "task '%s' already exists" % _id}
            _t[_id] = _rec
            if len(_t) > max_board:
                _ord = sorted(_t.items(), key=lambda kv: float((kv[1] or {}).get("ts") or 0))
                for _k, _v in _ord[:max(0, len(_t) - max_board)]:
                    if (_v or {}).get("status") == "done":
                        _t.pop(_k, None)
            _d["tasks"] = _t
            save_fn(board_path, _d)
        return {"ok": True, "task": _rec, "count": len(_t)}
    if _act == "claim":
        _owner = str(args.get("owner") or "agent")[:80]
        with lock:
            _d = load_fn(board_path, {"tasks": {}})
            _t = _d.get("tasks") if isinstance(_d.get("tasks"), dict) else {}
            _rec = _t.get(_id)
            if not isinstance(_rec, dict):
                return {"ok": False, "err": "unknown task: %s" % _id}
            _st = str(_rec.get("status") or "open")
            if _st == "done":
                return {"ok": False, "err": "zadatak je zavrsen", "task": _rec}
            _cur = str(_rec.get("owner") or "")
            if _st == "claimed" and _cur and _cur != _owner:
                return {"ok": False, "err": "task already claimed by '%s'" % _cur, "task": _rec}
            _rec["owner"] = _owner
            _rec["status"] = "claimed"
            _rec["heartbeat"] = time.time()
            if args.get("note"):
                _rec["note"] = str(args.get("note"))[:1000]
            _t[_id] = _rec
            _d["tasks"] = _t
            save_fn(board_path, _d)
        return {"ok": True, "task": _rec}
    if _act == "done":
        with lock:
            _d = load_fn(board_path, {"tasks": {}})
            _t = _d.get("tasks") if isinstance(_d.get("tasks"), dict) else {}
            _rec = _t.get(_id)
            if not isinstance(_rec, dict):
                return {"ok": False, "err": "unknown task: %s" % _id}
            _rec["status"] = "done"
            _rec["heartbeat"] = time.time()
            _rec["done_ts"] = time.time()
            if args.get("proof"):
                _rec["proof"] = str(args.get("proof"))[:2000]
            if args.get("note"):
                _rec["note"] = str(args.get("note"))[:1000]
            if args.get("owner"):
                _rec["owner"] = str(args.get("owner"))[:80]
            _t[_id] = _rec
            _d["tasks"] = _t
            save_fn(board_path, _d)
        return {"ok": True, "task": _rec}
    if _act == "update":
        _st = str(args.get("status") or "").strip().lower()
        if _st and _st not in ("open", "claimed", "done", "blocked"):
            return {"ok": False, "err": "status must be open|claimed|done|blocked"}
        with lock:
            _d = load_fn(board_path, {"tasks": {}})
            _t = _d.get("tasks") if isinstance(_d.get("tasks"), dict) else {}
            _rec = _t.get(_id)
            if not isinstance(_rec, dict):
                return {"ok": False, "err": "unknown task: %s" % _id}
            if _st:
                _rec["status"] = _st
            if args.get("owner"):
                _rec["owner"] = str(args.get("owner"))[:80]
            if args.get("note") is not None:
                _rec["note"] = str(args.get("note"))[:1000]
            if args.get("proof") is not None:
                _rec["proof"] = str(args.get("proof"))[:2000]
            _rec["heartbeat"] = time.time()
            _t[_id] = _rec
            _d["tasks"] = _t
            save_fn(board_path, _d)
        return {"ok": True, "task": _rec}
    # list
    _want = str(args.get("status") or args.get("filter") or "").strip().lower()
    with lock:
        _t = (load_fn(board_path, {"tasks": {}}).get("tasks") or {})
    _rows = []
    for _k, _v in (_t or {}).items():
        if not isinstance(_v, dict):
            continue
        if _want and _want != "all" and str(_v.get("status")) != _want:
            continue
        _rows.append(dict(_v))
    _ord = {"open": 0, "claimed": 1, "blocked": 2, "done": 3}
    _rows.sort(key=lambda x: (_ord.get(str(x.get("status")), 9), float(x.get("ts") or 0)))
    return {"ok": True, "count": len(_rows),
            "open": sum(1 for r in _rows if r.get("status") == "open"),
            "claimed": sum(1 for r in _rows if r.get("status") == "claimed"),
            "done": sum(1 for r in _rows if r.get("status") == "done"),
            "tasks": _rows[:200]}
