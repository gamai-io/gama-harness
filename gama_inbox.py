# -*- coding: utf-8 -*-
"""gama_inbox.py — GAMA-INBOX v1 (F4 2026-10-10).

Notifikacijski inbox: PRAG (nivo) + DEDUP (isti tekst u N sati) + QUIET HOURS
(nocu 22-7 -> ne salji odmah, nego u dnevni digest). Bez zavisnosti.

API:
  should_send(text, level=1.0, urgent=False) -> {"send":bool,"reason":str}
  queue(text)      -> stavi u digest (quiet)
  digest(clear=True)-> {"items":[...], "count":n}
  quiet_now()      -> bool
"""
import os
import io
import json
import time
import hashlib

DIR = os.environ.get("GAMA_INBOX_DIR", "/var/lib/gama")
STATE = os.path.join(DIR, "inbox_state.json")
QUEUE = os.path.join(DIR, "inbox_digest.jsonl")
QT_START = int(os.environ.get("GAMA_QUIET_START", "22"))
QT_END = int(os.environ.get("GAMA_QUIET_END", "7"))
DEDUP_H = float(os.environ.get("GAMA_INBOX_DEDUP_H", "6"))
THRESH = float(os.environ.get("GAMA_INBOX_THRESH", "0.6"))


def _ensure():
    try:
        os.makedirs(DIR, exist_ok=True)
    except Exception:
        pass


def quiet_now(ts=None):
    h = time.localtime(ts or time.time()).tm_hour
    if QT_START <= QT_END:
        return QT_START <= h < QT_END   # QUIET_ORDERED_V1
    return h >= QT_START or h < QT_END  # preko ponoci


def _load():
    try:
        with open(STATE, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _save(d):
    _ensure()
    try:
        tmp = STATE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f)
        os.replace(tmp, STATE)
    except Exception:
        pass


def _h(text):
    return hashlib.md5(str(text)[:500].encode("utf-8", "ignore")).hexdigest()


def queue(text, kind="info", ts=None):
    _ensure()
    try:
        with open(QUEUE, "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": ts or time.time(), "kind": kind, "text": str(text)[:2000]}, ensure_ascii=False) + "\n")
        return True
    except Exception:
        return False


def should_send(text, level=1.0, urgent=False):
    # GLOBAL MUTE (2026-10-19): sva obavjestenja iskljucena dok postoji MUTE_ALERTS
    import os as _os
    if _os.path.exists("/opt/gama-harness/MUTE_ALERTS") or _os.environ.get("GAMA_NOTIFY","")=="0":
        return {"send": False, "reason": "muted"}
    d = _load()
    h = _h(text)
    now = time.time()
    last = float(d.get(h) or 0)
    if now - last < DEDUP_H * 3600:
        return {"send": False, "reason": "dedup"}
    if float(level) < THRESH and not urgent:
        return {"send": False, "reason": "below_threshold"}
    if quiet_now() and not urgent:
        queue(text)
        d[h] = now
        _save(d)
        return {"send": False, "reason": "quiet_queued"}
    return {"send": True, "reason": "immediate", "pending_hash": h}  # DEDUP_AFTER_SEND_V1 (stampa se u mark_sent)


def mark_sent(text=None, pending_hash=None):
    """DEDUP_AFTER_SEND_V1: potvrdi dostavu pa tek onda stampaj dedup."""
    try:
        d = _load()
        h = pending_hash or _h(text)
        d[h] = time.time()
        _save(d)
        return True
    except Exception:
        return False


def digest(clear=False):
    items = []
    try:
        with open(QUEUE, encoding="utf-8") as f:
            for ln in f:
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    items.append(json.loads(ln))
                except Exception:
                    pass
    except Exception:
        pass
    if clear:
        try:
            os.remove(QUEUE)
        except Exception:
            pass
    return {"ok": True, "count": len(items), "items": items}


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "digest":
        print(json.dumps(digest(), ensure_ascii=False, indent=1))
    elif len(sys.argv) > 1 and sys.argv[1] == "quiet":
        print(json.dumps({"quiet": quiet_now()}, ensure_ascii=False))
    else:
        print(json.dumps(should_send(" ".join(sys.argv[1:]) or "test"), ensure_ascii=False))
