"""Extracted from gama_harness (gama_cache_clear); live harness context resolved at call time."""


def cache_clear(harness, args=None):
    """CORE_E_CACHE_CLEAR_V1: backup + DELETE + VACUUM; only with confirm=true."""
    h = harness
    _semcache_state = h._semcache_state
    log = h.log
    os = h.os
    shutil = h.shutil
    time = h.time
    args = args or {}
    if args.get("confirm") is not True:
        return {"ok": False, "confirm_required": True,
                "err": "cache_clear: confirm=true is required (clears semantic cache)"}
    try:
        SC, dbp, ttl, thr, mx = _semcache_state()
    except Exception as e:
        return {"ok": False, "err": "cache_clear: %s" % str(e)[:200]}
    if not dbp or not os.path.exists(dbp):
        return {"ok": True, "cleared": False, "removed": 0, "db": dbp, "note": "DB ne postoji"}
    try:
        size_before = int(os.path.getsize(dbp))
    except Exception:
        size_before = 0
    backup = "%s.bak_%s" % (dbp, time.strftime("%Y%m%d_%H%M%S"))
    try:
        shutil.copy2(dbp, backup)
    except Exception as e:
        return {"ok": False, "err": "cache_clear backup: %s" % str(e)[:200]}
    removed = 0
    try:
        import sqlite3
        c = sqlite3.connect(dbp, timeout=10)
        try:
            try:
                removed = int(c.execute("SELECT COUNT(*) FROM sc").fetchone()[0])
            except Exception:
                removed = 0
            c.execute("DELETE FROM sc")
            c.commit()
            try:
                c.execute("VACUUM")
            except Exception:
                pass
        finally:
            try:
                c.close()
            except Exception:
                pass
    except Exception as e:
        return {"ok": False, "err": "cache_clear: %s" % str(e)[:200], "backup": backup}
    try:
        size_after = int(os.path.getsize(dbp))
    except Exception:
        size_after = 0
    try:
        log("CACHE_CLEAR_V1: removed=%d backup=%s" % (removed, backup))
    except Exception:
        pass
    return {"ok": True, "cleared": True, "removed": removed, "db": dbp, "backup": backup,
            "size_before": size_before, "size_after": size_after}


