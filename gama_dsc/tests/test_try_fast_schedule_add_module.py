"""Offline characterization tests for gama_try_fast_schedule_add.try_fast_schedule_add."""
import os
import re
import sys
import time as _real_time
import unicodedata
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import gama_try_fast_schedule_add as mod  # noqa: E402

NOW = _real_time.mktime((2026, 6, 15, 10, 0, 0, 0, 0, -1))


def _fold(s):
    s = s.replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def make_h(sched=None, now=NOW):
    calls = []
    logs = []

    def _sched(arg):
        calls.append(arg)
        if callable(sched):
            return sched(arg)
        if sched is not None:
            return sched
        return {"ok": True, "job": {"name": arg["name"]}, "name": arg["name"], "next_in_s": 60}

    fake_time = SimpleNamespace(
        time=lambda: now,
        localtime=_real_time.localtime,
        mktime=_real_time.mktime,
        strftime=_real_time.strftime,
    )
    h = SimpleNamespace(
        _folda=_fold, _nt3_schedule=_sched, _re=re, log=logs.append,
        os=os, re=re, time=fake_time,
    )
    h.calls = calls
    h.logs = logs
    return h


def run(text, **kw):
    h = make_h(**kw)
    return mod.try_fast_schedule_add(h, text), h


@pytest.mark.parametrize("text", [
    "", "bok kako si", "koliko je 2+2", "zakazi", "schedule",
    "prikazi zakazane poslove sutra", "lista schedule danas", "koje podsjetnike ima li",
])
def test_none_cases(text):
    r, h = run(text)
    assert r is None
    assert h.calls == []


def test_non_string_input_coerced():
    r, h = run(None)
    assert r is None


def test_tomorrow_time_colon():
    r, h = run("zakaži sutra 09:30 provjeri mail")
    assert r["ok"] is True and r["fastpath"] == "schedule_add" and r["steps"] == 1
    a = h.calls[0]
    assert a["action"] == "add" and a["at"] == "2026-06-16T09:30:00"
    assert a["text"] == "provjeri mail"
    assert "every_s" not in a
    assert r["once"] is True and r["dedup"] is False
    assert r["job_id"] == a["name"] and a["name"].startswith("auto-20260616-0930-")
    assert r["trajectory"] == [{"tool": "schedule", "args": a, "ok": True}]
    assert "Zakazano jednokratno" in r["say"]


def test_day_after_tomorrow_dot_time():
    r, h = run("zakazi prekosutra 14.15 sastanak")
    assert h.calls[0]["at"] == "2026-06-17T14:15:00"
    assert h.calls[0]["text"] == "sastanak"


def test_today_future_hour_u():
    r, h = run("podsjeti me danas u 15h na kavu")
    assert h.calls[0]["at"] == "2026-06-15T15:00:00"
    assert h.calls[0]["text"] == "na kavu"


def test_past_time_rolls_to_next_day():
    r, h = run("schedule danas 08:00 report")
    assert h.calls[0]["at"] == "2026-06-16T08:00:00"


def test_default_time_nine_when_only_day():
    r, h = run("zakazi sutra pranje")
    assert h.calls[0]["at"] == "2026-06-16T09:00:00"
    assert h.calls[0]["text"] == "pranje"


@pytest.mark.parametrize("text,delta", [
    ("podsjeti me za 5 minuta da nazovem", 300),
    ("remind me za 2 sata backup", 7200),
    ("zakazi za 3 dana izvjestaj", 3 * 86400),
    ("podsjeti za 1 h lijek", 3600),
])
def test_relative(text, delta):
    r, h = run(text)
    exp = _real_time.strftime("%Y-%m-%dT%H:%M:%S", _real_time.localtime(NOW + delta))
    assert h.calls[0]["at"] == exp
    assert r["ok"] is True


def test_relative_task_stripped():
    r, h = run("podsjeti me za 5 minuta da nazovem")
    assert h.calls[0]["text"] == "da nazovem"


def test_recurring_hourly():
    r, h = run("zakazi svaki sat provjeri server")
    a = h.calls[0]
    assert a["every_s"] == 3600 and r["once"] is False
    assert "ponavljanje svakih 3600s" in r["say"]
    assert a["text"] == "provjeri server"


def test_recurring_daily_with_time():
    r, h = run("zakazi svaki dan 07:00 backup")
    a = h.calls[0]
    assert a["every_s"] == 86400 and a["at"] == "2026-06-16T07:00:00"
    assert r["once"] is False


def test_recurring_dnevno_and_every():
    r, h = run("schedule dnevno 20:00 report")
    assert h.calls[0]["every_s"] == 86400
    r, h = run("schedule every day 20:00 report")
    assert h.calls[0]["every_s"] == 86400


def test_no_task_returns_error_shape():
    r, h = run("zakazi sutra 09:00")
    assert r == {"ok": False, "say": 'Nisam zakazao: nedostaje zadatak. Npr: "zakazi sutra 09:00 2+2".',
                 "err": "no task", "steps": 0, "fastpath": "schedule_add", "trajectory": []}
    assert h.calls == []


def test_schedule_failure_response():
    r, h = run("zakazi sutra 09:00 x", sched={"ok": False, "err": "disk full"})
    assert r["ok"] is False and r["err"] == "disk full"
    assert r["say"] == "Nisam zakazao: disk full"
    assert r["steps"] == 0 and r["trajectory"] == []


def test_schedule_failure_none_result():
    r, h = run("zakazi sutra 09:00 x", sched=lambda a: None)
    assert r["ok"] is False and r["err"] == "None"


def test_schedule_failure_err_truncated():
    r, h = run("zakazi sutra 09:00 x", sched={"ok": False, "err": "e" * 500})
    assert len(r["err"]) == 200


def test_dedup_response():
    res = {"ok": True, "dedup": True, "id": "job-1", "job": {"a": 1}}
    r, h = run("zakazi sutra 09:00 x", sched=res)
    assert r["ok"] is True and r["dedup"] is True and r["job_id"] == "job-1"
    assert r["job"] == {"a": 1}
    assert "Već zakazano" in r["say"] and "job-1" in r["say"]
    assert any("dedup=True" in line for line in h.logs)


def test_once_say_contains_next_in_and_log():
    res = {"ok": True, "name": "nm", "next_in_s": 1234}
    r, h = run("zakazi sutra 09:00 x", sched=res)
    assert "za ~1234s" in r["say"] and r["job_id"] == "nm" and r["job"] == {}
    assert h.logs[0].startswith("SCHEDULE_ADD_FP_V1: name=nm at=2026-06-16T09:00:00 once=True")


def test_negative_next_in_clamped():
    r, h = run("zakazi sutra 09:00 x", sched={"ok": True, "next_in_s": -5})
    assert "za ~0s" in r["say"]


def test_long_task_truncated_text():
    r, h = run("zakazi sutra 09:00 " + "a" * 3000)
    assert len(h.calls[0]["text"]) == 2000


def test_exception_in_schedule_returns_none_and_logs():
    def boom(a):
        raise RuntimeError("kaboom")
    r, h = run("zakazi sutra 09:00 x", sched=boom)
    assert r is None
    assert any("SCHEDULE_ADD_FP_V1 greska: kaboom" in line for line in h.logs)


def test_mktime_failure_returns_none():
    h = make_h()

    def bad(*a):
        raise OverflowError("x")
    h.time.mktime = bad
    assert mod.try_fast_schedule_add(h, "zakazi sutra 09:00 x") is None


def test_wrapper_delegation(monkeypatch):
    import gama_harness as gh
    if getattr(gh.try_fast_schedule_add, "__name__", "") != "try_fast_schedule_add":
        pytest.skip("external profile overrides try_fast_schedule_add")
    seen = {}

    def fake(harness, text):
        seen["a"] = (harness, text)
        return {"sentinel": 1}

    monkeypatch.setattr(gh, "try_fast_schedule_add_core", fake)
    assert gh.try_fast_schedule_add("zakazi sutra x") == {"sentinel": 1}
    assert seen["a"][0] is sys.modules[gh.__name__]
    assert seen["a"][1] == "zakazi sutra x"
