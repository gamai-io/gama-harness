"""Offline characterization tests for gama_try_fast_log_tail.try_fast_log_tail and harness wrapper."""
import os
import re
import time
import types

import pytest

import gama_try_fast_log_tail as m
import gama_harness as g


def _ns(logs=None):
    logs = [] if logs is None else logs
    return types.SimpleNamespace(
        _re=re, os=os, time=time,
        log=lambda msg, lvl="info": logs.append((msg, lvl)),
    ), logs


def _write(tmp_path, content, name="app.log"):
    p = tmp_path / name
    if isinstance(content, str):
        content = content.encode("utf-8")
    p.write_bytes(content)
    return str(p)


def _lines(n, lvl="INFO"):
    return "".join("2026-11-23 10:00:%02d,123 %s msg%d\n" % (i % 60, lvl, i) for i in range(n))


def test_intent_negative_no_log_ext():
    ns, _ = _ns()
    assert m.try_fast_log_tail(ns, "zadnjih 10 linija /tmp/x.txt error") is None


def test_intent_negative_no_keyword(tmp_path):
    ns, _ = _ns()
    p = _write(tmp_path, _lines(5))
    assert m.try_fast_log_tail(ns, "hello %s" % p) is None


def test_too_long_text(tmp_path):
    ns, _ = _ns()
    p = _write(tmp_path, _lines(5))
    assert m.try_fast_log_tail(ns, "error %s %s" % (p, "x" * 700)) is None


def test_missing_file_and_no_path():
    ns, _ = _ns()
    assert m.try_fast_log_tail(ns, "error u /nonexistent/zzz.log") is None
    assert m.try_fast_log_tail(ns, "error u x.log") is None


def test_non_string_text(tmp_path):
    ns, _ = _ns()
    assert m.try_fast_log_tail(ns, None) is None
    p = _write(tmp_path, _lines(3))

    class T:
        def __str__(self):
            return "tail %s" % p
    assert m.try_fast_log_tail(ns, T())["ok"] is True


def test_empty_file(tmp_path):
    ns, _ = _ns()
    p = _write(tmp_path, "")
    r = m.try_fast_log_tail(ns, "error %s" % p)
    assert r["log"] == dict(path=p, lines=0, errors=0, warnings=0, first_ts="", last_ts="")
    assert "nema ERROR" in r["say"]


def test_no_errors_shape(tmp_path):
    ns, logs = _ns()
    p = _write(tmp_path, _lines(5) + "2026-11-23 10:01:00 WARNING w\n")
    r = m.try_fast_log_tail(ns, "ima li error u %s" % p)
    assert r["ok"] and r["fastpath"] == "log_tail" and r["engine"] == "fast" and r["steps"] == 1
    assert r["verified"] is True
    assert r["verify"] == dict(verdict="confirmed", reason="log_tail_local")
    assert r["log"]["lines"] == 6 and r["log"]["errors"] == 0 and r["log"]["warnings"] == 1
    assert r["log"]["first_ts"] == "2026-11-23 10:00:00"
    assert "**nema ERROR ni Traceback**" in r["say"] and "Zadnja 3 reda" in r["say"]
    assert r["evidence_sources"] == [dict(tool="run", ok=True, note="tail -n 200 %s" % p)]
    assert r["trajectory"] == [dict(tool="run", args=dict(cmd="tail -n 200 %s" % p), ok=True)]
    assert isinstance(r["ms"], int) and r["ms"] >= 0
    assert logs == []


def test_errors_and_traceback(tmp_path):
    ns, _ = _ns()
    body = _lines(2) + "2026-11-23 10:02:00 ERROR boom\n2026-11-23 10:02:01 CRITICAL bad\nTraceback (most recent call last)\n"
    for i in range(5):
        body += "2026-11-23 10:03:0%d ERROR e%d\n" % (i, i)
    p = _write(tmp_path, body)
    r = m.try_fast_log_tail(ns, "error %s" % p)
    assert r["log"]["errors"] == 8
    assert "**8 ERROR/Traceback**" in r["say"]
    assert "Prvih 5:" in r["say"] and r["say"].count("\n- ") == 5
    assert "boom" in r["say"]


def test_requested_lines_and_clamping(tmp_path):
    ns, _ = _ns()
    p = _write(tmp_path, _lines(100))
    r = m.try_fast_log_tail(ns, "zadnjih 30 linija %s" % p)
    assert r["log"]["lines"] == 30 and "tail -n 30 " in r["evidence_sources"][0]["note"]
    assert m.try_fast_log_tail(ns, "zadnjih 3 linija %s" % p)["log"]["lines"] == 10
    assert "tail -n 10 " in m.try_fast_log_tail(ns, "tail last 3 lines %s" % p)["evidence_sources"][0]["note"]
    assert m.try_fast_log_tail(ns, "tail %s" % p)["log"]["lines"] == 100
    r = m.try_fast_log_tail(ns, "zadnjih 999999 %s" % p)
    assert "tail -n 50000 " in r["evidence_sources"][0]["note"]
    assert r["log"]["lines"] == 100


def test_large_file_truncation(tmp_path):
    ns, _ = _ns()
    p = _write(tmp_path, _lines(5000))
    r = m.try_fast_log_tail(ns, "zadnjih 20 linija %s" % p)
    assert r["log"]["lines"] == 20
    assert r["log"]["last_ts"].startswith("2026-11-23")
    assert "msg4999" in r["say"]


def test_unicode_and_invalid_bytes(tmp_path):
    ns, _ = _ns()
    data = "2026-11-23 10:00:00 INFO šđčćž\n".encode("utf-8") + b"2026-11-23 10:00:01 INFO \xff\xfe bad\n"
    p = _write(tmp_path, data)
    r = m.try_fast_log_tail(ns, "error %s" % p)
    assert r["log"]["lines"] == 2
    assert "�" in r["say"]


def test_first_existing_path_chosen(tmp_path):
    ns, _ = _ns()
    p = _write(tmp_path, _lines(3))
    r = m.try_fast_log_tail(ns, "error /no/such.log %s" % p)
    assert r["log"]["path"] == p


def test_exception_logs_and_returns_none(tmp_path):
    ns, logs = _ns()
    p = _write(tmp_path, _lines(3))

    class BadTime:
        @staticmethod
        def time():
            raise RuntimeError("clock")
    ns.time = BadTime
    assert m.try_fast_log_tail(ns, "error %s" % p) is None
    assert len(logs) == 1 and logs[0][1] == "warn"
    assert logs[0][0].startswith("LOG_TAIL_FP_V1 greska: clock")


def test_wrapper_forwarding(monkeypatch):
    if getattr(g.try_fast_log_tail, "__name__", "") != "try_fast_log_tail":
        pytest.skip("overridden by external-profile fastpath")
    seen = []
    monkeypatch.setattr(g, "try_fast_log_tail_core", lambda h, t: seen.append((h, t)) or "R")
    assert g.try_fast_log_tail("txt") == "R"
    assert seen == [(g, "txt")]
