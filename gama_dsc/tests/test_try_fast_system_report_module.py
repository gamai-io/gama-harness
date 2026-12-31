"""Offline characterization tests for gama_try_fast_system_report.try_fast_system_report and the harness wrapper."""
import re
import sys
import types
import unicodedata
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_try_fast_system_report import try_fast_system_report  # noqa: E402


def fold(s):
    s = s.replace("đ", "dj").replace("Đ", "Dj")
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


FULL_SNAP = {
    "ts": "2026-12-31 10:00:00", "alati": 321, "mcp_alive": 4, "mcp_total": 5, "busy": 2,
    "remote_online": 3, "remote_total": 4, "fails": ["hostA", "hostB"],
    "tel": {"count": 77, "ok_rate": 0.9567, "p50": 120, "p95": 900, "fallback_rate": 0.05},
    "disk_total_gb": 100, "disk_free_gb": 40, "disk_pct": 60,
    "restarts_24h": 3, "last_start": "2026-12-31 08:00",
}


def make_h(snap=None, doc=None, pdf=None, snap_exc=None):
    logs, calls = [], {"doc": [], "pdf": [], "snap": 0}
    snap = FULL_SNAP if snap is None else snap
    doc = {"ok": True, "path": "/tmp/r.docx"} if doc is None else doc
    pdf = {"ok": True, "file": "/tmp/r.pdf"} if pdf is None else pdf

    def snapshot():
        calls["snap"] += 1
        if snap_exc:
            raise snap_exc
        return snap

    def make_doc(kind, title, paras):
        calls["doc"].append((kind, title, paras))
        return doc

    def make_pdf(**kw):
        calls["pdf"].append(kw)
        return pdf

    h = types.SimpleNamespace(
        _LAST_FILE=[None], _folda=fold, _re=re, _sys_health_snapshot=snapshot,
        log=lambda m, *a, **k: logs.append(m), make_doc=make_doc, make_pdf=make_pdf)
    h.logs, h.calls = logs, calls
    return h


@pytest.mark.parametrize("text", [
    "napravi PDF izvještaj o stanju sistema",
    "system health report",
    "izvestaj o zdravlju sustava",
    "Report infrastruktura",
    "IZVJEŠTAJ STANJE SISTEMA",
])
def test_intent_positive(text):
    h = make_h()
    r = try_fast_system_report(h, text)
    assert r["ok"] is True and r["fastpath"] == "sys_report"
    assert h.calls["snap"] == 1


@pytest.mark.parametrize("text", [
    "", None, "napravi izvještaj o prodaji", "stanje sistema", "report",
    "izvještaj o stanju sistema i pošalji na mail",
    "report health posalji", "system health report whatsapp", "health report export",
    "izvjestaj sistem prebaci", "izvjestaj sistem mejl",
])
def test_intent_negative(text):
    h = make_h()
    assert try_fast_system_report(h, text) is None
    assert h.calls["snap"] == 0 and h.calls["doc"] == []
    assert h._LAST_FILE == [None]


def test_success_shape_and_side_effects():
    h = make_h()
    r = try_fast_system_report(h, "izvještaj o stanju sistema")
    f = "/tmp/r.pdf"
    assert set(r) == {"ok", "fastpath", "engine", "steps", "file", "files", "say", "trajectory"}
    assert r["engine"] == "doc" and r["steps"] == 1 and r["file"] == f and r["files"] == [f]
    assert "321 alata, remote 3/4, 77 zahtjeva u 24h, disk 60%" in r["say"]
    assert "[FILE: %s]" % f in r["say"] and "/download?path=%s" % f in r["say"]
    title = "Izvještaj o stanju sistema"
    assert r["trajectory"] == [{"tool": "make_doc", "args": {"title": title}, "ok": True},
                               {"tool": "make_pdf", "args": {"title": title}, "ok": True, "file": f}]
    assert h._LAST_FILE[0] == f
    assert h.calls["pdf"] == [{"docx_path": "/tmp/r.docx"}]
    kind, t, paras = h.calls["doc"][0]
    assert kind == "docx" and t == title
    assert h.logs == ["SYS_REPORT_FP_V1: /tmp/r.pdf (alati=321 remote=3/4 tel=77)"]


def test_paragraph_contents_full_snapshot():
    h = make_h()
    try_fast_system_report(h, "health report")
    paras = h.calls["doc"][0][2]
    assert paras[0] == "Generisano: 2026-12-31 10:00:00"
    for expected in ["| Alata ukupno | 321 |", "| MCP servera (zivih/ukupno) | 4 / 5 |",
                     "| Aktivnih zahtjeva (busy) | 2 |", "| Online | 3 / 4 |",
                     "| Nedostupni | hostA, hostB |", "| Zahtjeva | 77 |",
                     "| Uspjesnost | 95.7% |", "| p50 | 120 ms |", "| p95 | 900 ms |",
                     "| Fallback | 5.0% |", "| Ukupno | 100 GB |", "| Slobodno | 40 GB |",
                     "| Iskoristeno | 60% |", "| Startova harnessa (24h) | 3 |",
                     "| Zadnji start | 2026-12-31 08:00 |"]:
        assert expected in paras
    for hdr in ["## Zdravlje harnessa", "## remote", "## Telemetrija (24h)", "## Disk", "## Restart"]:
        assert hdr in paras


def test_snapshot_missing_telemetry_and_fails():
    snap = {"ts": "T", "alati": 1, "remote_online": 0, "remote_total": 0, "fails": [], "tel": None,
            "last_start": None}
    h = make_h(snap=snap)
    r = try_fast_system_report(h, "health report")
    paras = h.calls["doc"][0][2]
    assert "| Nedostupni | nema |" in paras
    assert "| Uspjesnost | n/a% |" in paras and "| p50 | n/a ms |" in paras
    assert "| p95 | n/a ms |" in paras and "| Fallback | n/a% |" in paras
    assert "| Zahtjeva | None |" in paras
    assert "| Zadnji start | n/a |" in paras
    assert "| Ukupno | None GB |" in paras
    assert r["ok"] is True and "None zahtjeva" in r["say"]


def test_snapshot_zero_rates_and_fails_none():
    snap = dict(FULL_SNAP, fails=None, tel={"count": 0, "ok_rate": 0, "p50": 0, "p95": 0, "fallback_rate": 0.0})
    h = make_h(snap=snap)
    try_fast_system_report(h, "health report")
    paras = h.calls["doc"][0][2]
    assert "| Uspjesnost | 0.0% |" in paras and "| p50 | 0 ms |" in paras
    assert "| Fallback | 0.0% |" in paras and "| Nedostupni | nema |" in paras


@pytest.mark.parametrize("doc", [None, {}, {"ok": False, "err": "boom"}])
def test_make_doc_failure(doc):
    h = make_h()
    h.make_doc = lambda *a, **k: doc
    r = try_fast_system_report(h, "health report")
    err = str((doc or {}).get("err"))[:200]
    assert r == {"ok": False, "say": "Report was not created: %s" % err, "err": err,
                 "steps": 0, "fastpath": "sys_report", "trajectory": []}
    assert h._LAST_FILE == [None] and h.logs == []


def test_make_doc_error_truncated():
    h = make_h(doc={"ok": False, "err": "x" * 500})
    r = try_fast_system_report(h, "health report")
    assert r["err"] == "x" * 200 and r["say"] == "Report was not created: " + "x" * 200
    assert h.calls["pdf"] == []


@pytest.mark.parametrize("pdf", [None, {"ok": False, "err": "nopdf"}, {}])
def test_make_pdf_failure(pdf):
    h = make_h()
    h.make_pdf = lambda **k: pdf
    r = try_fast_system_report(h, "health report")
    err = str((pdf or {}).get("err"))[:200]
    assert r == {"ok": False, "say": "PDF was not created: %s" % err, "err": err,
                 "steps": 0, "fastpath": "sys_report", "trajectory": []}
    assert h._LAST_FILE == [None] and h.logs == []


def test_doc_ok_without_path_passes_none():
    h = make_h(doc={"ok": True})
    r = try_fast_system_report(h, "health report")
    assert r["ok"] is True and h.calls["pdf"] == [{"docx_path": None}]


def test_last_file_updated_in_place():
    h = make_h()
    holder = h._LAST_FILE
    holder[0] = "old"
    try_fast_system_report(h, "health report")
    assert holder[0] == "/tmp/r.pdf" and h._LAST_FILE is holder


def test_exceptions_return_none_and_log():
    h = make_h(snap_exc=RuntimeError("snap broke"))
    assert try_fast_system_report(h, "health report") is None
    assert h.logs == ["SYS_REPORT_FP_V1 greska: snap broke"]

    h = make_h()

    def bad(*a, **k):
        raise ValueError("y" * 400)

    h.make_doc = bad
    assert try_fast_system_report(h, "health report") is None
    assert h.logs == ["SYS_REPORT_FP_V1 greska: " + "y" * 150]


def test_none_snapshot_logged():
    h = make_h()
    h._sys_health_snapshot = lambda: None
    assert try_fast_system_report(h, "health report") is None
    assert h.logs and h.logs[0].startswith("SYS_REPORT_FP_V1 greska:")


def test_non_string_text_coerced():
    h = make_h()
    assert try_fast_system_report(h, 12345) is None
    assert h.calls["snap"] == 0


# ---------- wrapper ----------

def test_wrapper_forwarding():
    harness_src = (ROOT / "gama_harness.py").read_text(encoding="utf-8", errors="replace")
    marker = ("def try_fast_system_report(text):\n"
              "    return try_fast_system_report_core(sys.modules[__name__], text)")
    if marker not in harness_src:
        pytest.skip("wrapper overridden by external profile (__name__ differs)")
    assert ("from gama_try_fast_system_report import try_fast_system_report "
            "as try_fast_system_report_core") in harness_src
    h = make_h()
    mod = types.ModuleType("_fake_sysrep_harness")
    mod.__dict__.update(vars(h))
    mod.sys = sys
    mod.try_fast_system_report_core = try_fast_system_report
    exec(marker, mod.__dict__)
    sys.modules[mod.__name__] = mod
    try:
        r = mod.try_fast_system_report("health report")
        assert r["ok"] is True and r["fastpath"] == "sys_report"
        assert mod._LAST_FILE[0] == "/tmp/r.pdf"
        assert mod.try_fast_system_report("nothing") is None
    finally:
        sys.modules.pop(mod.__name__, None)
