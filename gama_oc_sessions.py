"""gama_oc_sessions.py — OC_SESSIONS_V1
Read-only bridge to opencode sessions (localnode opencode.db).
Does not modify the database; only lists and reads (mode=ro) so the harness/UI can see ALL opencode sessions.
"""
import os
import json
import time
import sqlite3

OC_DB = os.environ.get("GAMA_OC_DB") or os.path.expanduser("~/.local/share/opencode/opencode.db")


def _con():
    return sqlite3.connect("file:%s?mode=ro" % OC_DB, uri=True, timeout=20)


def available():
    return os.path.exists(OC_DB)


def list_sessions(hours=24, limit=60):
    """Lists opencode sessions active in the last `hours` hours (newest first)."""
    con = _con()
    try:
        c = con.cursor()
        now = int(time.time() * 1000)
        cut = now - int(float(hours) * 3600 * 1000)
        rows = c.execute(
            "SELECT id,title,directory,model,time_updated,cost FROM session "
            "WHERE time_updated>=? ORDER BY time_updated DESC LIMIT ?",
            (cut, int(limit))).fetchall()
        out = []
        _counts = {}
        try:  # OC_SESSIONS_GROUP_COUNT_V1: one grouped query instead of N+1 COUNT(*)
            _ids = [r[0] for r in rows]
            if _ids:
                _q = "SELECT session_id, COUNT(*) FROM message WHERE session_id IN (%s) GROUP BY session_id" % ",".join("?" for _ in _ids)
                for _sid, _n in c.execute(_q, _ids).fetchall():
                    _counts[_sid] = int(_n or 0)
        except Exception:
            _counts = {}
        for sid, title, d, model, tu, cost in rows:
            try:
                mn = (json.loads(model or "{}") or {}).get("id")
            except Exception:
                mn = model
            n = _counts.get(sid)
            if n is None:
                try:
                    n = c.execute("SELECT COUNT(*) FROM message WHERE session_id=?", (sid,)).fetchone()[0]
                except Exception:
                    n = 0
            out.append({"id": sid, "title": title or sid, "ts": int(tu or 0),
                        "msgs": int(n), "dir": d or "", "model": mn})
        return out
    finally:
        con.close()


def get_session(sid, max_msgs=120, max_len=2500, tail=True):
    """History of a single opencode session: [{role, text}] from text parts.
    tail=True returns the LAST max_msgs messages (newest end) instead of the oldest."""
    con = _con()
    try:
        c = con.cursor()
        if tail:
            msgs = c.execute(
                "SELECT id,data,time_created FROM message WHERE session_id=? "
                "ORDER BY time_created DESC, id DESC LIMIT ?", (sid, int(max_msgs))).fetchall()
            msgs = list(reversed(msgs))
        else:
            msgs = c.execute(
                "SELECT id,data,time_created FROM message WHERE session_id=? "
                "ORDER BY time_created ASC, id ASC LIMIT ?", (sid, int(max_msgs))).fetchall()
        out = []
        for mid, mdata, _tc in msgs:
            try:
                role = (json.loads(mdata or "{}") or {}).get("role")
            except Exception:
                role = None
            parts = c.execute(
                "SELECT data FROM part WHERE message_id=? ORDER BY time_created", (mid,)).fetchall()
            txt = []
            for (pd,) in parts:
                try:
                    o = json.loads(pd)
                    if o.get("type") == "text" and o.get("text"):
                        txt.append(str(o["text"]))
                except Exception:
                    continue
            t = "\n".join(txt).strip()
            if not t:
                continue
            out.append({"role": role or "assistant", "text": t[:int(max_len)]})
        return out
    finally:
        con.close()


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "get":
        print(json.dumps(get_session(sys.argv[2]), ensure_ascii=False)[:2000])
    else:
        print(json.dumps(list_sessions(24, 20), ensure_ascii=False, indent=1))
