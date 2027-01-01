"""Behavioral characterization for slice-5 fastpath modules moved to gama_core.fastpath.

Uses only fake harness objects, temp dirs and the stdlib; no network/processes/DB/mail.
"""
import importlib
import re
import sys
import time
import types
from decimal import Decimal

import pytest

NAMES = [
    "try_fast_pct",
    "try_fast_pdv",
    "try_fast_file_linecount",
    "try_fast_binary_check",
    "try_fast_csv_report",
    "try_fast_log_tail",
    "try_fast_schedule_list",
    "try_fast_counts",
]


def _mod(name):
    return importlib.import_module("gama_core.fastpath." + name)


@pytest.mark.parametrize("name", NAMES)
def test_root_alias_is_package_module(name):
    pkg = _mod(name)
    root = importlib.import_module("gama_" + name)
    assert root is pkg
    assert sys.modules["gama_" + name] is pkg
    assert callable(getattr(pkg, name))


class _TL:
    off = None


def _fold(s):
    return s


def _harness(**kw):
    logs = []
    base = dict(
        _TL_FAST=_TL(),
        _agent_first=lambda: False,
        _fastpath_off=lambda: False,
        _re=re,
        os=__import__("os"),
        time=time,
        log=lambda *a, **k: logs.append(a),
        _folda=_fold,
    )
    base.update(kw)
    h = types.SimpleNamespace(**base)
    h.logs = logs
    return h


# ---------------------------------------------------------------- pct
def test_pct_success_and_number_formats():
    f = _mod("try_fast_pct").try_fast_pct
    h = _harness()
    r = f(h, "Koliko je 20% od 150?")
    assert r["ok"] and r["engine"] == "fast-pct"
    assert "**30.00**" in r["say"]
    assert r["trajectory"][0]["args"] == {"pct": "20", "base": "150"}
    # comma decimal percent, dot thousands base
    assert "**155.00**" in f(h, "15,5% od 1.000")["say"]
    # ROUND_HALF_UP: 0.5% of 1.01 = 0.00505 -> 0.01
    assert "**0.01**" in f(h, "0.5% od 1.01")["say"]


def test_pct_negative_cases():
    f = _mod("try_fast_pct").try_fast_pct
    h = _harness()
    assert f(h, "nema postotka ovdje") is None
    assert f(h, "20% od 150 pdv") is None          # pdv belongs to another path
    assert f(h, "20% od 150 plus 5") is None       # residual arithmetic
    assert f(h, "10 ljudi, 20% od 150") is None    # residual digit
    assert f(h, None) is None


def test_pct_gating_and_errors():
    f = _mod("try_fast_pct").try_fast_pct
    assert f(_harness(_agent_first=lambda: True), "20% od 150") is None
    h = _harness()
    h._TL_FAST.off = True
    assert f(h, "20% od 150") is None
    # _agent_first raising is swallowed and processing continues
    def boom():
        raise RuntimeError("x")
    assert f(_harness(_agent_first=boom), "50% od 10")["say"].endswith("**5.00**")


# ---------------------------------------------------------------- pdv
def _num_sr(x):
    x = str(x)
    if "," in x:
        x = x.replace(".", "").replace(",", ".")
    return Decimal(x)


def _pdv_h(allow=True):
    return _harness(_fmt_sr=lambda d: "%.2f" % d, _num_sr=_num_sr,
                    _turn_allows=lambda k, t: allow)


def test_pdv_single_amount():
    f = _mod("try_fast_pdv").try_fast_pdv
    r = f(_pdv_h(), "pdv 17% na 100")
    assert r["say"] == "117.00"
    assert r["fastpath"] == "pdv" and r["engine"] == "fast-pdv"
    assert r["trajectory"][0]["args"] == {"neto": "100", "stopa": "17"}


def test_pdv_multi_table_dedup_and_rate_skip():
    f = _mod("try_fast_pdv").try_fast_pdv
    r = f(_pdv_h(), "pdv 17% na 100, 200, 100, 17")
    assert r["fastpath"] == "pdv_multi"
    assert r["trajectory"][0]["args"]["amounts"] == ["100", "200"]
    lines = r["say"].split("\n")
    assert lines[0].startswith("| Osnovica (KM) | PDV 17% (KM)")
    assert "| 100.00 | 17.00 | 117.00 |" in lines
    assert lines[-1] == "| **Ukupno** | **51.00** | **351.00** |"


def test_pdv_boundaries_and_negatives():
    f = _mod("try_fast_pdv").try_fast_pdv
    h = _pdv_h()
    assert f(h, "pdv 0% na 100") is None
    assert f(h, "pdv 17% na 17") is None            # only amount equals the rate
    assert f(h, "pdv 17% na 0") is None
    assert f(h, "pdv 17% bez iznosa") is None
    assert f(h, "bez stope na 100") is None
    assert f(h, "procitaj fajl pdv 17% na 100") is None
    assert f(_pdv_h(allow=False), "pdv 17% na 100") is None
    # more than 8 amounts are capped
    r = f(h, "pdv 10% na " + " ".join(str(i) for i in range(20, 40)))
    assert len(r["trajectory"][0]["args"]["amounts"]) == 8
    # decimal comma amount
    assert f(h, "pdv 17% na 1.000,50")["say"] == "1170.59"


def test_pdv_helper_error_returns_none():
    f = _mod("try_fast_pdv").try_fast_pdv
    def bad(_x):
        raise ValueError("bad")
    h = _harness(_fmt_sr=str, _num_sr=bad, _turn_allows=lambda k, t: True)
    assert f(h, "pdv 17% na 100") is None


# ---------------------------------------------------------------- linecount
def test_linecount_success_empty_first_last(tmp_path):
    f = _mod("try_fast_file_linecount").try_fast_file_linecount
    h = _harness()
    p = tmp_path / "a.txt"
    p.write_text("prva\n\nzadnja\n\n", encoding="utf-8")
    r = f(h, "koliko linija ima %s ? prva i zadnja" % p)
    assert r["ok"] and r["fastpath"] == "file_stats"
    assert "**4 linija**" in r["say"] and "**%d bajtova**" % p.stat().st_size in r["say"]
    assert "Prva linija: `prva`" in r["say"]
    assert "Zadnja linija: `zadnja`" in r["say"]   # trailing blank lines skipped
    assert r["proof"]["note"].startswith("lines=4")
    assert h.logs

    e = tmp_path / "empty.txt"
    e.write_bytes(b"")
    r = f(h, "broj redova u %s" % e)
    assert "**0 linija**" in r["say"] and "(prazan fajl)" in r["say"]


def test_linecount_negative(tmp_path):
    f = _mod("try_fast_file_linecount").try_fast_file_linecount
    h = _harness()
    assert f(h, "bez kljucne rijeci %s" % tmp_path) is None
    assert f(h, "koliko linija ima /nonexistent/zzz.txt") is None
    assert f(h, "koliko linija ima %s" % tmp_path) is None   # directory, not file
    assert f(h, None) is None
    h._TL_FAST.off = True
    p = tmp_path / "b.txt"
    p.write_text("x\n")
    assert f(h, "koliko linija %s" % p) is None


def test_linecount_no_trailing_newline_and_errors(tmp_path):
    f = _mod("try_fast_file_linecount").try_fast_file_linecount
    p = tmp_path / "c.txt"
    p.write_bytes(b"a\nb")
    assert "**2 linija**" in f(_harness(), "koliko linija %s." % p)["say"]
    # broken log callable -> exception swallowed, None returned
    def badlog(*a, **k):
        raise RuntimeError("log down")
    assert f(_harness(log=badlog), "koliko linija %s" % p) is None


# ---------------------------------------------------------------- binary check
def test_binary_check_kinds(tmp_path):
    f = _mod("try_fast_binary_check").try_fast_binary_check
    h = _harness()
    cases = {
        "a.png": (b"\x89PNG\r\n\x1a\n" + b"abc", "PNG slika"),
        "a.jpg": (b"\xff\xd8\xff\xe0text", "JPEG slika"),
        "a.zip": (b"PK\x03\x04hello", "ZIP/DOCX/XLSX arhiv"),
        "a.bin": (b"text\x00more", "binary file"),
        "b.bin": (bytes([1, 2, 3, 4, 5, 6, 7, 8, 9, 65]), "binary file"),  # >30% control
    }
    for name, (data, kind) in cases.items():
        p = tmp_path / name
        p.write_bytes(data)
        r = f(h, "procitaj %s" % p)
        assert r["fastpath"] == "binary_check", name
        assert kind in r["say"] and "(%d bajtova)" % len(data) in r["say"]


def test_binary_check_negative(tmp_path):
    f = _mod("try_fast_binary_check").try_fast_binary_check
    h = _harness()
    txt = tmp_path / "t.txt"
    txt.write_text("obican tekst\n")
    assert f(h, "procitaj %s" % txt) is None
    pdf = tmp_path / "x.pdf"
    pdf.write_bytes(b"%PDF-1.4\x00\x00")
    assert f(h, "procitaj %s" % pdf) is None           # PDF has own path
    empty = tmp_path / "e"
    empty.write_bytes(b"")
    assert f(h, "procitaj %s" % empty) is None
    png = tmp_path / "p.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\n")
    assert f(h, "nesto drugo %s" % png) is None        # no read verb
    assert f(h, "procitaj /nonexistent/file.bin") is None
    h._TL_FAST.off = True
    assert f(h, "procitaj %s" % png) is None


def test_binary_check_boundary_ctrl_ratio(tmp_path):
    f = _mod("try_fast_binary_check").try_fast_binary_check
    h = _harness()
    # exactly 30% control chars -> not > 0.30 -> None; 40% -> detected
    p = tmp_path / "r30"
    p.write_bytes(b"\x01" * 3 + b"a" * 7)
    assert f(h, "procitaj %s" % p) is None
    q = tmp_path / "r40"
    q.write_bytes(b"\x01" * 4 + b"a" * 6)
    assert f(h, "procitaj %s" % q)["ok"]


# ---------------------------------------------------------------- csv report
def _csv_prompt(c, o):
    return "Od %s napravi report %s sa rows, total amount, paid" % (c, o)


def test_csv_report_success(tmp_path):
    f = _mod("try_fast_csv_report").try_fast_csv_report
    c = tmp_path / "in.csv"
    c.write_text("﻿id,Amount,Status\n1,10.10,paid\n2,\"5,555\",PAID\n3,abc,open\n4,,paid\n",
                 encoding="utf-8")
    o = tmp_path / "sub" / "report.md"
    r = f(_harness(), _csv_prompt(c, o))
    assert r["ok"] and r["fastpath"] == "csv_report" and r["file"] == str(o)
    # abc / empty amounts ignored; 5,555 -> 5.555 ; 10.10+5.555 = 15.655 -> 15.66
    assert o.read_text() == "rows=4\ntotal=15.66\npaid=3\n"
    assert r["say"] == "rows=4\ntotal=15.66\npaid=3"


def test_csv_report_negative(tmp_path):
    f = _mod("try_fast_csv_report").try_fast_csv_report
    h = _harness()
    c = tmp_path / "in.csv"
    c.write_text("id,amount\n1,5\n")                   # no status column
    o = tmp_path / "report.md"
    assert f(h, _csv_prompt(c, o)) is None
    assert not o.exists()
    assert f(h, _csv_prompt(tmp_path / "missing.csv", o)) is None
    assert f(h, "report za %s amount paid rows" % c) is None          # no output path
    assert f(h, "x" * 801) is None
    assert f(h, "report amount paid rows in.csv") is None
    assert f(h, None) is None
    assert f(_harness(_fastpath_off=lambda: True), _csv_prompt(c, o)) is None


def test_csv_report_empty_rows_and_redova(tmp_path):
    f = _mod("try_fast_csv_report").try_fast_csv_report
    c = tmp_path / "e.csv"
    c.write_text("amount,status\n")
    o = tmp_path / "out.txt"
    r = f(_harness(), "report %s -> %s amount paid redova" % (c, o))
    assert o.read_text() == "rows=0\ntotal=0.00\npaid=0\n"
    assert r["ok"]


# ---------------------------------------------------------------- log tail
def _log(tmp_path, lines, name="app.log"):
    p = tmp_path / name
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p


def test_log_tail_with_errors(tmp_path):
    f = _mod("try_fast_log_tail").try_fast_log_tail
    lines = ["2026-01-01 10:00:%02d INFO ok %d" % (i % 60, i) for i in range(20)]
    lines[5] = "2026-01-01 10:00:05 ERROR boom"
    lines[6] = "2026-01-01 10:00:06 WARNING careful"
    lines[7] = "Traceback (most recent call last):"
    p = _log(tmp_path, lines)
    r = f(_harness(), "zadnjih 20 linija %s ima li ERROR" % p)
    assert r["fastpath"] == "log_tail" and r["verified"]
    assert r["log"]["errors"] == 2 and r["log"]["warnings"] == 1
    assert r["log"]["lines"] == 20 and r["log"]["first_ts"] == "2026-01-01 10:00:00"
    assert "**2 ERROR/Traceback**" in r["say"]


def test_log_tail_clean_and_window_clamp(tmp_path):
    f = _mod("try_fast_log_tail").try_fast_log_tail
    lines = ["2026-01-01 10:00:00 INFO line %d" % i for i in range(50)]
    p = _log(tmp_path, lines)
    r = f(_harness(), "zadnjih 3 linija %s error?" % p)
    assert r["log"]["lines"] == 10                 # n clamped to min 10
    assert "nema ERROR ni Traceback" in r["say"]
    assert r["say"].count("\n- ") == 3
    r = f(_harness(), "tail %s" % p)               # default 200 > file length
    assert r["log"]["lines"] == 50


def test_log_tail_large_file_seek(tmp_path):
    f = _mod("try_fast_log_tail").try_fast_log_tail
    lines = ["2026-01-01 10:00:00 INFO %s" % ("x" * 500) for _ in range(100)]
    lines[-1] = "2026-01-01 10:00:01 ERROR last"
    p = _log(tmp_path, lines)
    assert p.stat().st_size > 10 * 400
    r = f(_harness(), "zadnjih 10 %s" % p)
    # tail reads a fixed n*400 byte window: starting mid-line yields 9 split segments for 500-char lines
    assert r["log"]["lines"] == 9 and r["log"]["errors"] == 1


def test_log_tail_negative(tmp_path):
    f = _mod("try_fast_log_tail").try_fast_log_tail
    h = _harness()
    p = _log(tmp_path, ["a"])
    assert f(h, "zadnjih 10 linija nesto.txt") is None
    assert f(h, "zadnjih 10 %s" % (tmp_path / "missing.log")) is None
    assert f(h, "bez trigger rijeci %s" % p) is None
    assert f(h, "tail %s %s" % (p, "x" * 600)) is None
    d = tmp_path / "dir.log"
    d.mkdir()
    assert f(h, "tail %s" % d) is None


def test_log_tail_read_error_is_logged(tmp_path, monkeypatch):
    mod = _mod("try_fast_log_tail")
    p = _log(tmp_path, ["a", "b"])
    h = _harness()
    real_os = h.os

    class _BadPath:
        isfile = staticmethod(real_os.path.isfile)

        @staticmethod
        def getsize(_p):
            raise OSError("nope")
    class _BadOS:
        path = _BadPath()
    h.os = _BadOS
    assert mod.try_fast_log_tail(h, "tail %s" % p) is None
    assert any("greska" in a[0] for a in h.logs)


# ---------------------------------------------------------------- schedule list
def _sched_h(result=None, exc=None):
    calls = []

    def sched(args):
        calls.append(args)
        if exc:
            raise exc
        return result

    h = _harness(_nt3_schedule=sched)
    h.calls = calls
    return h


def test_schedule_list_jobs_rendering():
    f = _mod("try_fast_schedule_list").try_fast_schedule_list
    jobs = [
        {"name": "a", "in_s": 30, "every_s": 60, "text": "t1"},
        {"name": "b", "status": "done", "once": True, "text": "line1\nline2"},
        {"name": "c", "status": "cancelled", "every_s": 5, "text": "x"},
        {"name": "d", "status": "running", "every_s": 5, "text": "x", "enabled": False},
        {"name": "e", "in_s": -5, "every_s": 9, "text": "y"},
        {"name": "f", "in_s": "bad", "once": True, "text": "z"},
    ]
    h = _sched_h({"jobs": jobs})
    r = f(h, "Pokaži listu zakazanih poslova")
    assert h.calls == [{"action": "list"}]
    say = r["say"]
    assert r["ok"] and say.startswith("Zakazani harness poslovi (6):")
    assert '**a** — za 30s (svakih 60s) — "t1"' in say
    assert '**b** — izvršeno (jednokratno) — "line1 line2"' in say
    assert "otkazano" in say and "izvršava se sada" in say and "[neaktivno]" in say
    assert "**e** — za 0s" in say and "**f** — za 0s (jednokratno)" in say


def test_schedule_list_empty_caps_and_errors():
    f = _mod("try_fast_schedule_list").try_fast_schedule_list
    r = f(_sched_h({"jobs": []}), "lista zakazanih poslova")
    assert "Nema zakazanih **harness** poslova (0)" in r["say"]
    assert f(_sched_h(None), "lista zakazanih poslova")["ok"]
    many = [{"name": "j%d" % i, "every_s": 1, "text": "t"} for i in range(15)]
    r = f(_sched_h({"jobs": many}), "prikazi zakazane poslove")
    assert "(15)" in r["say"] and r["say"].count("\n- ") == 10
    r = f(_sched_h(exc=RuntimeError("db down")), "lista poslova")
    assert r["ok"] is False and r["steps"] == 0 and "db down" in r["say"]


def test_schedule_list_negative_and_asked_form():
    f = _mod("try_fast_schedule_list").try_fast_schedule_list
    h = _sched_h({"jobs": []})
    assert f(h, "koliko je sati") is None
    assert f(h, "zakazani poslovi") is None          # no list word / question form
    assert f(h, None) is None
    assert h.calls == []
    assert f(h, "koji poslovi su zakazani")["ok"]    # 'asked' form
    assert len(h.calls) == 1


# ---------------------------------------------------------------- counts
class _Mgr:
    def status(self):
        return {"s1": {"alive": True}, "s2": {"alive": False}, "s3": None}


def _counts_h(workdir, mgr=None, bm=None):
    return _harness(
        MCP_TOOLS=[1, 2], PLUGINS=["p"], PLUGIN_TOOLS=[1, 2, 3], TOOLS=[1, 2, 3],
        WORKDIR=str(workdir), _MCPM=[mgr], _mcp_is_mgr=lambda m: m is not None,
        brain_map=lambda: bm, json=__import__("json"),
    )


def test_counts_tools_mcp_plugins():
    f = _mod("try_fast_counts").try_fast_counts
    h = _counts_h("/nonexistent", _Mgr())
    r = f(h, "Koliko imas alata?")
    assert r["fastpath"] == "count_tools"
    assert "**5** alata" in r["say"] and "3 native + 2 MCP" in r["say"]
    assert "MCP servera 3, zivih 1" in r["say"] and "Pluginova 1 (3 alata)" in r["say"]
    r = f(h, "koliko mcp servera")
    assert r["fastpath"] == "count_mcp" and "**1/3**" in r["say"]
    r = f(h, "koliko pluginova ima")
    assert r["fastpath"] == "count_plugins" and "**1** (3 tools)" in r["say"]


def test_counts_no_manager_gives_zero():
    f = _mod("try_fast_counts").try_fast_counts
    r = f(_counts_h("/x", None), "koliko mcp servera")
    assert "**0**" in r["say"] and "0/0" in r["say"]


def test_counts_sisters_fastest(tmp_path):
    f = _mod("try_fast_counts").try_fast_counts
    bm = {"sisters": {"alfa": True, "beta": False, "gama": 1}}
    h = _counts_h(tmp_path, bm=bm)
    r = f(h, "koje sestre ima")
    assert r["fastpath"] == "count_sisters" and "**2** — alfa, gama" in r["say"]
    r = f(h, "najbrza sestra")
    assert "Nema sisters_health.json" in r["say"]
    import json
    (tmp_path / "sisters_health.json").write_text(json.dumps({"ts": "T", "results": [
        {"name": "a", "ok": True, "ms": 50}, {"name": "b", "ok": True, "ms": 5},
        {"name": "c", "ok": False, "ms": 1}, {"name": "d", "ok": True, "ms": None}, "junk"]}))
    assert "**b** (5 ms, T)" in f(h, "najbrza sestra")["say"]
    (tmp_path / "sisters_health.json").write_text(json.dumps({"results": []}))
    assert "Nema mjerenja" in f(h, "najbrza sestra")["say"]
    r = f(_counts_h(tmp_path, bm=None), "koje sestre")
    assert "**0** — nijedna" in r["say"]


def test_counts_negative_cases():
    f = _mod("try_fast_counts").try_fast_counts
    h = _counts_h("/x", _Mgr())
    assert f(h, "koliko alata " + "x" * 140) is None            # too long (>140)
    assert f(h, "koliko alata bez alata") is None
    assert f(h, "koliko alata? a plugina?") is None             # two question marks
    assert f(h, "koliko alata ima u fajl.py") is None
    assert f(h, "koliko alata je u /tmp/x") is None
    assert f(h, "kako si") is None
    assert f(h, "koliko ram memorije mcp") is None
    assert f(h, None) is None


def test_counts_manager_failure_and_exception():
    f = _mod("try_fast_counts").try_fast_counts

    class Bad:
        def status(self):
            raise RuntimeError("x")
    r = f(_counts_h("/x", Bad()), "koliko alata")
    assert "MCP servera 0, zivih 0" in r["say"]
    h = _counts_h("/x", _Mgr())
    h.TOOLS = None                                   # len(None) -> outer except -> None
    assert f(h, "koliko alata") is None
