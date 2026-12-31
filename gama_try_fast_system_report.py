"""Extracted from gama_harness (gama_try_fast_system_report); live harness context resolved at call time."""


def try_fast_system_report(harness, text):
    """SYS_REPORT_FP_V1 (2026-10-21, T2_sys M12): 'make a PDF report on system status'
    -> PDF with REAL numbers (health, fleet, 24h telemetry, disk, restart). NO placeholders."""
    h = harness
    _LAST_FILE = h._LAST_FILE
    _folda = h._folda
    _re = h._re
    _sys_health_snapshot = h._sys_health_snapshot
    log = h.log
    make_doc = h.make_doc
    make_pdf = h.make_pdf
    try:
        t = _folda(str(text or "").lower())
        if not _re.search(r"\b(izvjestaj|report|izvestaj)\b", t):
            return None
        if not _re.search(r"\b(sistem\w*|sustav\w*|stanj\w*|zdravlj\w*|health\w*|infrastruktur\w*)\b", t):
            return None
        if _re.search(r"\b(posalji|mail|mejl|whatsapp|prebaci|export)\b", t):
            return None
        _sn = _sys_health_snapshot()
        _tel = _sn.get("tel") or {}
        title = "Izvještaj o stanju sistema"
        paras = ["Generisano: %s" % _sn.get("ts"),
                 "Izvor: zivi sistemski podaci (harness /health, remote, telemetrija, disk, journal).",
                 "",
                 "## Zdravlje harnessa",
                 "| Stavka | Vrijednost |",
                 "| --- | --- |",
                 "| Status | UP (v9.4-fast-swarm) |",
                 "| Alata ukupno | %s |" % _sn.get("alati"),
                 "| MCP servera (zivih/ukupno) | %s / %s |" % (_sn.get("mcp_alive"), _sn.get("mcp_total")),
                 "| Aktivnih zahtjeva (busy) | %s |" % _sn.get("busy"),
                 "",
                 "## remote",
                 "| Stavka | Vrijednost |",
                 "| --- | --- |",
                 "| Online | %s / %s |" % (_sn.get("remote_online"), _sn.get("remote_total")),
                 "| Nedostupni | %s |" % (", ".join(_sn.get("fails") or []) or "nema"),
                 "",
                 "## Telemetrija (24h)",
                 "| Metrika | Vrijednost |",
                 "| --- | --- |",
                 "| Zahtjeva | %s |" % _tel.get("count"),
                 "| Uspjesnost | %s%% |" % (round(float(_tel.get("ok_rate") or 0) * 100.0, 1) if _tel.get("ok_rate") is not None else "n/a"),
                 "| p50 | %s ms |" % (_tel.get("p50") if _tel.get("p50") is not None else "n/a"),
                 "| p95 | %s ms |" % (_tel.get("p95") if _tel.get("p95") is not None else "n/a"),
                 "| Fallback | %s%% |" % (round(float(_tel.get("fallback_rate") or 0) * 100.0, 1) if _tel.get("fallback_rate") is not None else "n/a"),
                 "",
                 "## Disk",
                 "| Stavka | Vrijednost |",
                 "| --- | --- |",
                 "| Ukupno | %s GB |" % _sn.get("disk_total_gb"),
                 "| Slobodno | %s GB |" % _sn.get("disk_free_gb"),
                 "| Iskoristeno | %s%% |" % _sn.get("disk_pct"),
                 "",
                 "## Restart",
                 "| Stavka | Vrijednost |",
                 "| --- | --- |",
                 "| Startova harnessa (24h) | %s |" % _sn.get("restarts_24h"),
                 "| Zadnji start | %s |" % (_sn.get("last_start") or "n/a"),
                 ""]
        _md = make_doc("docx", title, paras)
        if not (_md and _md.get("ok")):
            return {"ok": False, "say": "Report was not created: %s" % str((_md or {}).get("err"))[:200],
                    "err": str((_md or {}).get("err"))[:200], "steps": 0, "fastpath": "sys_report", "trajectory": []}
        dx = _md.get("path")
        _res = make_pdf(docx_path=dx)
        if not (_res and _res.get("ok")):
            return {"ok": False, "say": "PDF was not created: %s" % str((_res or {}).get("err"))[:200],
                    "err": str((_res or {}).get("err"))[:200], "steps": 0, "fastpath": "sys_report", "trajectory": []}
        f = _res.get("file")
        _LAST_FILE[0] = f
        log("SYS_REPORT_FP_V1: %s (alati=%s remote=%s/%s tel=%s)" % (
            f, _sn.get("alati"), _sn.get("remote_online"), _sn.get("remote_total"), _tel.get("count")))
        return {"ok": True, "fastpath": "sys_report", "engine": "doc", "steps": 1, "file": f, "files": [f],
                "say": ("PDF izvještaj o stanju sistema napravljen (stvarni podaci: %s alata, remote %s/%s, "
                        "%s zahtjeva u 24h, disk %s%%).\n\n[FILE: %s]\nPreuzmi: /download?path=%s") % (
                    _sn.get("alati"), _sn.get("remote_online"), _sn.get("remote_total"),
                    _tel.get("count"), _sn.get("disk_pct"), f, f),
                "trajectory": [{"tool": "make_doc", "args": {"title": title}, "ok": True},
                               {"tool": "make_pdf", "args": {"title": title}, "ok": True, "file": f}]}
    except Exception as _e:
        log("SYS_REPORT_FP_V1 greska: %s" % str(_e)[:150])
        return None


