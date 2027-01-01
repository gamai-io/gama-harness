"""Offline characterization tests for gama_try_fast_file_pattern_count and the harness wrapper."""
import os as real_os
import re as real_re
import sys
import time as real_time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import gama_try_fast_file_pattern_count as mod  # noqa: E402
from gama_try_fast_file_pattern_count import try_fast_file_pattern_count  # noqa: E402


def make_h(logs=None, **over):
    logs = [] if logs is None else logs
    ns = dict(
        _TL_FAST=types.SimpleNamespace(),
        _re=real_re,
        log=lambda m: logs.append(m),
        os=real_os,
        time=real_time,
    )
    ns.update(over)
    h = types.SimpleNamespace(**ns)
    h.logs = logs
    return h


def mk(tmp_path, lines, name="app.log"):
    p = tmp_path / name
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(p)


LOG = ["INFO start", "ERROR one", "info mid", "error two", "WARN x", "Error three", "ok"]


# ---------- gates ----------

def test_fastpath_off_returns_none(tmp_path):
    p = mk(tmp_path, LOG)
    h = make_h(_TL_FAST=types.SimpleNamespace(off=True))
    assert try_fast_file_pattern_count(h, "koliko ERROR linija u %s" % p) is None


def test_off_false_or_other_does_not_block(tmp_path):
    p = mk(tmp_path, LOG)
    h = make_h(_TL_FAST=types.SimpleNamespace(off=False))
    assert try_fast_file_pattern_count(h, "koliko ERROR linija u %s" % p)["ok"] is True


def test_text_too_long(tmp_path):
    p = mk(tmp_path, LOG)
    t = "koliko ERROR linija u %s " % p + "x" * 700
    assert try_fast_file_pattern_count(make_h(), t) is None


def test_text_none_and_empty():
    assert try_fast_file_pattern_count(make_h(), None) is None
    assert try_fast_file_pattern_count(make_h(), "") is None


def test_no_path(tmp_path):
    assert try_fast_file_pattern_count(make_h(), "koliko ERROR linija") is None


def test_nonexistent_path():
    assert try_fast_file_pattern_count(make_h(), "koliko ERROR linija u /nonexistent/zzz.log") is None


def test_directory_not_file(tmp_path):
    assert try_fast_file_pattern_count(make_h(), "koliko ERROR linija u %s" % tmp_path) is None


def test_no_pattern_keyword(tmp_path):
    p = mk(tmp_path, LOG)
    assert try_fast_file_pattern_count(make_h(), "koliko linija u %s" % p) is None


def test_no_intent_words(tmp_path):  # name avoids "count"/"last" leaking into tmp_path
    p = mk(tmp_path, LOG)
    assert try_fast_file_pattern_count(make_h(), "ERROR linija u %s" % p) is None


def test_no_unit_word(tmp_path):
    p = mk(tmp_path, LOG)
    assert try_fast_file_pattern_count(make_h(), "koliko ERROR u %s" % p) is None


# ---------- path extraction ----------

def test_trailing_punctuation_stripped(tmp_path):
    p = mk(tmp_path, LOG)
    r = try_fast_file_pattern_count(make_h(), "koliko ERROR linija ima u %s?" % p)
    assert r["files"] == [p]


def test_first_existing_path_used(tmp_path):
    p = mk(tmp_path, LOG)
    r = try_fast_file_pattern_count(make_h(), "koliko ERROR linija /no/such/file i %s" % p)
    assert r["files"] == [p]


def test_first_of_two_existing_paths(tmp_path):
    p1 = mk(tmp_path, LOG, "a.log")
    p2 = mk(tmp_path, ["error"], "b.log")
    r = try_fast_file_pattern_count(make_h(), "koliko ERROR linija %s %s" % (p1, p2))
    assert r["files"] == [p1]


def test_size_limit(tmp_path, monkeypatch):
    p = mk(tmp_path, LOG)
    monkeypatch.setattr(real_os.path, "getsize", lambda _p: 300_000_001)
    assert try_fast_file_pattern_count(make_h(), "koliko ERROR linija %s" % p) is None


def test_size_exactly_limit_allowed(tmp_path, monkeypatch):
    p = mk(tmp_path, LOG)
    monkeypatch.setattr(real_os.path, "getsize", lambda _p: 300_000_000)
    assert try_fast_file_pattern_count(make_h(), "koliko ERROR linija %s" % p) is not None


def test_getsize_error_returns_none(tmp_path, monkeypatch):
    p = mk(tmp_path, LOG)

    def boom(_p):
        raise OSError("x")

    monkeypatch.setattr(real_os.path, "getsize", boom)
    assert try_fast_file_pattern_count(make_h(), "koliko ERROR linija %s" % p) is None


# ---------- results ----------

def test_count_result_shape(tmp_path):
    p = mk(tmp_path, LOG)
    h = make_h()
    r = try_fast_file_pattern_count(h, "koliko ERROR linija u %s" % p)
    assert r["ok"] is True and r["steps"] == 1
    assert r["engine"] == "file_count" and r["fastpath"] == "file_pattern_count"
    assert r["files"] == [p] and r["verified"] is True
    pr = r["proof"]
    assert pr["verified"] is True and pr["checks"] == ["stream count"] and pr["edited"] == []
    assert pr["note"].startswith("ERROR=3 last_line=6 ")
    lines = r["say"].split("\n")
    assert lines[0] == "**`app.log`** — pojam `ERROR`"
    assert lines[1] == "- Ukupno pogodaka: **3** (od 7 linija)"
    assert lines[2] == "- Prvi: linija 2 — `ERROR one`"
    assert len(lines) == 3


def test_last_only(tmp_path):
    p = mk(tmp_path, LOG)
    r = try_fast_file_pattern_count(make_h(), "zadnji ERROR u %s koliko puta" .replace("koliko", "x") % p)
    lines = r["say"].split("\n")
    assert lines[1] == "- Zadnji: **linija 6** — `Error three`"
    assert not any("Ukupno" in l or "Prvi" in l for l in lines)


def test_count_and_last(tmp_path):
    p = mk(tmp_path, LOG)
    r = try_fast_file_pattern_count(make_h(), "koliko puta ERROR i zadnji u %s" % p)
    lines = r["say"].split("\n")
    assert "Ukupno pogodaka: **3**" in lines[1]
    assert lines[2] == "- Zadnji: **linija 6** — `Error three`"
    assert lines[3] == "- Prvi: linija 2 — `ERROR one`"


def test_case_insensitive_match(tmp_path):
    p = mk(tmp_path, ["a ERROR", "b error", "c Error", "d fine"])
    r = try_fast_file_pattern_count(make_h(), "koliko ERROR redova %s" % p)
    assert "**3**" in r["say"] and "(od 4 linija)" in r["say"]


def test_pattern_lowercased_in_query_uppercased_in_output(tmp_path):
    p = mk(tmp_path, ["warning here", "none"])
    r = try_fast_file_pattern_count(make_h(), "count warning times %s" % p)
    assert "pojam `WARNING`" in r["say"]
    assert "**1**" in r["say"]


def test_warn_variants(tmp_path):
    p = mk(tmp_path, ["warn a", "b"])
    r = try_fast_file_pattern_count(make_h(), "broj warn linija %s" % p)
    assert "pojam `WARN`" in r["say"] and "**1**" in r["say"]


def test_substring_match_counts_superstring(tmp_path):
    p = mk(tmp_path, ["errors galore", "noerror"])
    r = try_fast_file_pattern_count(make_h(), "koliko error linija %s" % p)
    assert "**2**" in r["say"]


def test_no_matches_count(tmp_path):
    p = mk(tmp_path, ["a", "b", "c"])
    r = try_fast_file_pattern_count(make_h(), "koliko ERROR linija %s" % p)
    lines = r["say"].split("\n")
    assert lines[1] == "- Ukupno pogodaka: **0** (od 3 linija)"
    assert lines[2] == "- Nema pogodaka za `ERROR`."
    assert r["proof"]["note"].startswith("ERROR=0 last_line=0 ")


def test_no_matches_last_only(tmp_path):
    p = mk(tmp_path, ["a"])
    r = try_fast_file_pattern_count(make_h(), "zadnji ERROR linija %s" % p)
    assert r["say"].split("\n") == ["**`app.log`** — pojam `ERROR`", "- Nema pogodaka za `ERROR`."]


def test_empty_file(tmp_path):
    p = tmp_path / "e.log"
    p.write_text("")
    r = try_fast_file_pattern_count(make_h(), "koliko ERROR linija %s" % p)
    assert "**0** (od 0 linija)" in r["say"]


def test_line_text_truncated(tmp_path):
    p = mk(tmp_path, ["ERROR " + "x" * 400])
    r = try_fast_file_pattern_count(make_h(), "koliko ERROR zadnji linija %s" % p)
    zadnji = [l for l in r["say"].split("\n") if l.startswith("- Zadnji")][0]
    prefix = "- Zadnji: **linija 1** — `"
    assert zadnji == prefix + ("ERROR " + "x" * 400)[:160] + "`"
    prvi = [l for l in r["say"].split("\n") if l.startswith("- Prvi")][0]
    assert len(prvi) == len("- Prvi: linija 1 — ``") + 160


def test_invalid_utf8_replaced(tmp_path):
    p = tmp_path / "b.log"
    p.write_bytes(b"ok\n\xff\xfe ERROR bad\nERROR\n")
    r = try_fast_file_pattern_count(make_h(), "koliko ERROR linija %s" % p)
    assert "**2** (od 3 linija)" in r["say"]


def test_no_trailing_newline_counted(tmp_path):
    p = tmp_path / "n.log"
    p.write_text("a\nERROR")
    r = try_fast_file_pattern_count(make_h(), "koliko ERROR linija %s" % p)
    assert "**1** (od 2 linija)" in r["say"]


def test_first_keyword_in_text_selected(tmp_path):
    p = mk(tmp_path, ["fatal x", "error y"])
    r = try_fast_file_pattern_count(make_h(), "koliko fatal ili error linija %s" % p)
    assert "pojam `FATAL`" in r["say"]


# ---------- logging ----------

def test_success_logged(tmp_path):
    p = mk(tmp_path, LOG)
    h = make_h()
    try_fast_file_pattern_count(h, "koliko ERROR linija %s" % p)
    assert len(h.logs) == 1
    assert h.logs[0].startswith("FILE_PATTERN_COUNT_V1: app.log pat=ERROR n=3 last=6 ")
    assert h.logs[0].endswith("ms")


def test_time_used_for_ms(tmp_path):
    p = mk(tmp_path, LOG)
    ticks = iter([100.0, 100.25])
    fake_time = types.SimpleNamespace(time=lambda: next(ticks))
    h = make_h(time=fake_time)
    r = try_fast_file_pattern_count(h, "koliko ERROR linija %s" % p)
    assert h.logs[0].endswith("n=3 last=6 250ms")
    assert r["proof"]["note"] == "ERROR=3 last_line=6 250ms"


def test_no_log_on_gate_returns(tmp_path):
    h = make_h()
    assert try_fast_file_pattern_count(h, "hello") is None
    assert h.logs == []


# ---------- errors ----------

def test_unreadable_file_logs_error(tmp_path, monkeypatch):
    p = mk(tmp_path, LOG)
    import builtins
    real_open = builtins.open

    def bad_open(path, *a, **k):
        if str(path) == p:
            raise PermissionError("denied")
        return real_open(path, *a, **k)

    monkeypatch.setattr(builtins, "open", bad_open)
    h = make_h()
    assert try_fast_file_pattern_count(h, "koliko ERROR linija %s" % p) is None
    assert h.logs == ["FILE_PATTERN_COUNT_V1 greska: denied"]


def test_error_message_truncated(tmp_path):
    p = mk(tmp_path, LOG)

    def bad_time():
        raise RuntimeError("y" * 300)

    h = make_h(time=types.SimpleNamespace(time=bad_time))
    assert try_fast_file_pattern_count(h, "koliko ERROR linija %s" % p) is None
    assert h.logs == ["FILE_PATTERN_COUNT_V1 greska: " + "y" * 120]


def test_log_failure_swallowed(tmp_path):
    p = mk(tmp_path, LOG)

    def bad_log(_m):
        raise RuntimeError("log dead")

    h = make_h(log=bad_log)
    # success-path log raises -> goes to except, whose log also raises -> None
    assert try_fast_file_pattern_count(h, "koliko ERROR linija %s" % p) is None


def test_missing_harness_attr_raises(tmp_path):
    h = types.SimpleNamespace(_TL_FAST=types.SimpleNamespace(), _re=real_re, log=lambda m: None, os=real_os)
    try:
        try_fast_file_pattern_count(h, "x")
    except AttributeError:
        return
    raise AssertionError("expected AttributeError for missing time dep")


def test_dependencies_resolved_at_call_time(tmp_path):
    p = mk(tmp_path, LOG)
    h = make_h()
    h._TL_FAST = types.SimpleNamespace(off=True)
    assert try_fast_file_pattern_count(h, "koliko ERROR linija %s" % p) is None
    h._TL_FAST = types.SimpleNamespace()
    assert try_fast_file_pattern_count(h, "koliko ERROR linija %s" % p) is not None


# ---------- wrapper ----------

def test_wrapper_source_delegates():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8", errors="replace") + "\n" + (
        ROOT / "gama_core" / "runtime" / "static_data.py").read_text(encoding="utf-8")
    assert "from gama_try_fast_file_pattern_count import try_fast_file_pattern_count as try_fast_file_pattern_count_core" in src
    assert ("def try_fast_file_pattern_count(text):\n"
            "    return try_fast_file_pattern_count_core(sys.modules[__name__], text)") in src
    assert '"try_fast_file_pattern_count"' in src


def test_wrapper_forwarding_with_stub(monkeypatch, tmp_path):
    """Re-create the wrapper shape against a fake module to check argument forwarding."""
    seen = []
    fake = types.ModuleType("fake_harness")

    def core(h, t):
        seen.append((h, t))
        return {"ok": True}

    ns = {"sys": sys, "__name__": "fake_harness", "try_fast_file_pattern_count_core": core}
    sys.modules["fake_harness"] = fake
    try:
        exec("def try_fast_file_pattern_count(text):\n"
             "    return try_fast_file_pattern_count_core(sys.modules[__name__], text)", ns)
        assert ns["try_fast_file_pattern_count"]("abc") == {"ok": True}
    finally:
        sys.modules.pop("fake_harness", None)
    assert seen == [(fake, "abc")]


def test_module_exports():
    assert callable(mod.try_fast_file_pattern_count)
