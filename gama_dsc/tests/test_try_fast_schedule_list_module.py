"""Offline characterization tests for gama_try_fast_schedule_list.try_fast_schedule_list and the harness wrapper."""
import re
import sys
import types
import unicodedata
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_try_fast_schedule_list import try_fast_schedule_list  # noqa: E402


def make_h(result=None, folda=None, exc=None):
    calls = []

    def nt3(args):
        calls.append(args)
        if exc is not None:
            raise exc
        return result

    def default_fold(s):
        return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")

    h = types.SimpleNamespace(
        _folda=folda or default_fold,
        _nt3_schedule=nt3,
        _re=re,
    )
    h.calls = calls
    return h


def job(**kw):
    d = dict(name="j1", in_s=30, every_s=60, text="do thing", status="active", enabled=True)
    d.update(kw)
    return d


# ---------- intent regex ----------

@pytest.mark.parametrize("text", [
    "lista zakazanih poslova", "prikaži schedule", "pokaži poslove", "pregled zakazanih",
    "LISTU ZAKAZANIH POSLOVA", "daj mi listu poslova",
    "koji su zakazani poslovi", "ima li zakazano nesto schedule", "šta je zakazano",
])
def test_intent_positive(text):
    h = make_h(dict(jobs=[]))
    r = try_fast_schedule_list(h, text)
    assert r is not None and r["fastpath"] == "schedule_list"
    assert h.calls == [dict(action="list")]


@pytest.mark.parametrize("text", [
    "", None, "zdravo", "lista namirnica", "koji je dan", "zakazani", "poslovi",
    "dodaj zakazani posao", "schedule", "pokazi vreme",
])
def test_intent_negative(text):
    h = make_h(dict(jobs=[]))
    assert try_fast_schedule_list(h, text) is None
    assert h.calls == []


def test_intent_unicode_via_folda():
    def folda(s):
        return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    h = make_h(dict(jobs=[]), folda=folda)
    assert try_fast_schedule_list(h, "Prikaži zakazane poslove")["ok"] is True
    assert try_fast_schedule_list(h, "ŠTA JE ZAKAZANO schedule")["ok"] is True


def test_intent_unicode_without_fold_sa():
    h = make_h(dict(jobs=[]))
    assert try_fast_schedule_list(h, "šta je zakazano")["ok"] is True


def test_asked_requires_both_parts():
    h = make_h(dict(jobs=[]))
    assert try_fast_schedule_list(h, "koji poslovi") is None
    assert try_fast_schedule_list(h, "zakazano poslovi") is None


# ---------- _folda variants / errors ----------

def test_folda_receives_lowercased_str():
    seen = []

    def folda(s):
        seen.append(s)
        return s
    h = make_h(dict(jobs=[]), folda=folda)
    try_fast_schedule_list(h, "LISTA Zakazanih")
    assert seen == ["lista zakazanih"]


def test_folda_non_str_text():
    h = make_h(dict(jobs=[]))
    assert try_fast_schedule_list(h, 123) is None
    assert try_fast_schedule_list(h, None) is None


def test_folda_can_change_intent():
    h = make_h(dict(jobs=[]), folda=lambda s: "lista zakazanih poslova")
    assert try_fast_schedule_list(h, "xyz")["ok"] is True
    h = make_h(dict(jobs=[]), folda=lambda s: "")
    assert try_fast_schedule_list(h, "lista zakazanih poslova") is None


def test_folda_exception_propagates():
    def folda(s):
        raise ValueError("boom")
    h = make_h(dict(jobs=[]), folda=folda)
    with pytest.raises(ValueError):
        try_fast_schedule_list(h, "lista zakazanih")
    assert h.calls == []


# ---------- _nt3_schedule results ----------

@pytest.mark.parametrize("res", [None, {}, dict(jobs=None), dict(jobs=[]), dict(ok=False), "", 0])
def test_empty_results(res):
    h = make_h(res)
    r = try_fast_schedule_list(h, "lista zakazanih poslova")
    assert r["ok"] is True and r["steps"] == 1
    assert r["say"].startswith("Nema zakazanih **harness** poslova (0).")
    assert r["trajectory"] == [dict(tool="schedule", args=dict(action="list"), ok=True)]


def test_exception_result():
    h = make_h(exc=RuntimeError("x" * 500))
    r = try_fast_schedule_list(h, "lista zakazanih poslova")
    assert r["ok"] is False and r["steps"] == 0 and r["fastpath"] == "schedule_list"
    assert r["err"] == "x" * 160
    assert r["say"] == "Cannot read scheduled jobs: " + "x" * 160
    assert "trajectory" not in r


def test_exception_short():
    h = make_h(exc=KeyError("k"))
    r = try_fast_schedule_list(h, "lista zakazanih poslova")
    assert r["ok"] is False and r["err"] == "'k'"


def test_failure_result_with_jobs_still_listed():
    h = make_h(dict(ok=False, jobs=[job()]))
    r = try_fast_schedule_list(h, "lista zakazanih poslova")
    assert r["ok"] is True and "(1)" in r["say"]


# ---------- formatting ----------

def say_for(*jobs):
    return try_fast_schedule_list(make_h(dict(jobs=list(jobs))), "lista zakazanih poslova")["say"]


def test_basic_line():
    s = say_for(job())
    assert s == 'Zakazani harness poslovi (1):\n- **j1** — za 30s (svakih 60s) — "do thing"'


@pytest.mark.parametrize("status,when", [
    ("done", "izvršeno"), ("DONE", "izvršeno"), ("cancelled", "otkazano"),
    ("running", "izvršava se sada"), ("active", "za 5s"), ("weird", "za 5s"),
    (None, "za 5s"), ("", "za 5s"),
])
def test_status(status, when):
    assert "— %s (" % when in say_for(job(status=status, in_s=5))


def test_in_s_variants():
    assert "za 0s" in say_for(job(in_s=-5))
    assert "za 0s" in say_for(job(in_s=None))
    assert "za 0s" in say_for(job(in_s="abc"))
    assert "za 12s" in say_for(job(in_s="12"))
    assert "za 3s" in say_for(job(in_s=3.9))


def test_once_and_every():
    assert "(jednokratno)" in say_for(job(once=True))
    assert "(svakih Nones)" in say_for(job(every_s=None))


def test_disabled_flag():
    assert say_for(job(enabled=False)).endswith(" [neaktivno]")
    assert "[neaktivno]" not in say_for(job(enabled=True))
    assert "[neaktivno]" not in say_for(dict(name="n"))


def test_text_newline_and_truncation():
    s = say_for(job(text="a\nb" + "c" * 200))
    assert "\n" not in s.split("\n", 1)[1]
    assert '"a b' + "c" * 87 + '"' in s
    assert "c" * 88 not in s


def test_text_missing():
    assert '""' in say_for(job(text=None))


def test_max_ten_lines_count_total():
    jobs = [job(name="j%d" % i) for i in range(15)]
    s = say_for(*jobs)
    assert s.startswith("Zakazani harness poslovi (15):")
    assert len(s.split("\n")[1:]) == 10
    assert "**j9**" in s and "**j10**" not in s


# ---------- result shape ----------

def test_success_shape():
    r = try_fast_schedule_list(make_h(dict(jobs=[job()])), "lista zakazanih poslova")
    assert set(r) == {"ok", "say", "steps", "fastpath", "trajectory"}
    assert r["ok"] is True and r["steps"] == 1


# ---------- wrapper ----------

def test_wrapper_source_delegates():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8", errors="replace")
    assert "from gama_try_fast_schedule_list import try_fast_schedule_list as try_fast_schedule_list_core" in src
    if ("def try_fast_schedule_list(text):\n"
            "    return try_fast_schedule_list_core(sys.modules[__name__], text)") not in src:
        pytest.skip("harness wrapper overridden by external profile")


def test_wrapper_forwarding_behaviour():
    mod = types.ModuleType("fake_harness_schedule_list")
    mod.__dict__.update(vars(make_h(dict(jobs=[job()]))))
    mod.sys = sys
    mod.try_fast_schedule_list_core = try_fast_schedule_list
    exec("def try_fast_schedule_list(text):\n"
         "    return try_fast_schedule_list_core(sys.modules[__name__], text)\n", mod.__dict__)
    sys.modules[mod.__name__] = mod
    try:
        r = mod.try_fast_schedule_list("lista zakazanih poslova")
        assert r["fastpath"] == "schedule_list" and "**j1**" in r["say"]
        assert mod.calls == [dict(action="list")]
        assert mod.try_fast_schedule_list("zdravo") is None
    finally:
        sys.modules.pop(mod.__name__, None)
