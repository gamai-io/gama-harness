"""Offline characterization tests for gama_try_fast_recap.try_fast_recap and harness wrapper g.try_fast_recap."""
import re
import types

import pytest

import gama_try_fast_recap as mod
import gama_harness as g


class FakeResp:
    def __init__(self, data):
        self._d = data

    def json(self):
        return self._d


class FakeRequests:
    def __init__(self, data=None, exc=None):
        self.data = data
        self.exc = exc
        self.calls = []

    def get(self, url, timeout=None):
        self.calls.append((url, timeout))
        if self.exc:
            raise self.exc
        return FakeResp(self.data)


def make_h(tmp_path, events=None, exc=None, off=False, full=False, fastcheck=None, **over):
    logs = []
    req = FakeRequests({"events": events} if events is not None else {}, exc)
    ns = dict(
        _GAMA_AGENTS_DIR=str(tmp_path),
        _fastcheck=fastcheck or (lambda s: s),
        _fastpath_off=lambda: off,
        _profile_full=lambda: full,
        _re=re,
        log=logs.append,
        requests=req,
    )
    ns.update(over)
    h = types.SimpleNamespace(**ns)
    h.logs = logs
    h.req = req
    return h


def write_mem(tmp_path, sub, name, body):
    d = tmp_path / "memory" / sub
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_text(body, encoding="utf-8")


Q = "sta smo nadogradili juce"


def test_fastpath_off_returns_none(tmp_path):
    h = make_h(tmp_path, off=True, events=[{"t": "1", "where": "w", "what": "x"}])
    assert mod.try_fast_recap(h, Q) is None
    assert h.req.calls == []


def test_profile_full_memory_keywords_return_none(tmp_path):
    for kw in ("memorij", "gamai lab", "gamailab", "nodev2", "sigil", "gama_shell", "gama shell"):
        h = make_h(tmp_path, full=True)
        assert mod.try_fast_recap(h, "recap " + kw) is None
        assert h.req.calls == []


def test_profile_not_full_memory_keyword_does_not_block(tmp_path):
    h = make_h(tmp_path, full=False, events=[{"t": "1", "where": "w", "what": "x"}])
    r = mod.try_fast_recap(h, "recap sigil")
    assert r and r["ok"]


def test_business_words_return_none(tmp_path):
    for w in ("kupc", "konto", "faktur", "racun", "račun", "cijen", "zalih", "lager",
              "artikl", "ponud", "promet", "ulaz robe"):
        h = make_h(tmp_path, events=[{"t": "1", "where": "w", "what": "x"}])
        assert mod.try_fast_recap(h, "recap " + w) is None, w


def test_no_intent_returns_none(tmp_path):
    h = make_h(tmp_path, events=[{"t": "1", "where": "w", "what": "x"}])
    for txt in ("", None, "hello world", "koliko je sati"):
        assert mod.try_fast_recap(h, txt) is None
    assert h.req.calls == []


def test_intent_patterns_match(tmp_path):
    for txt in ("sta smo uradili", "sto je radilo", "sta se mijenjalo", "nadogradnje", "sta je novo",
                "recap", "rezime", "sta se radilo", "istorija izmjena", "istorija sistema",
                "istorij promjena"):
        h = make_h(tmp_path, events=[{"t": "1", "where": "w", "what": "x"}])
        r = mod.try_fast_recap(h, txt)
        assert r is not None, txt
        assert r["fastpath"] == "recap"


def test_fastcheck_applied_and_lowercased(tmp_path):
    seen = []

    def fc(s):
        seen.append(s)
        return "RECAP"

    h = make_h(tmp_path, fastcheck=fc, events=[{"t": "1", "where": "w", "what": "x"}])
    assert mod.try_fast_recap(h, "zzz")["ok"]
    assert seen == ["zzz"]


def test_text_none_coerced(tmp_path):
    h = make_h(tmp_path, fastcheck=lambda s: "recap" if s == "" else "x",
               events=[{"t": "1", "where": "w", "what": "x"}])
    assert mod.try_fast_recap(h, None)["ok"]


def test_result_shape_events_only_and_order(tmp_path):
    evs = [{"t": "t%d" % i, "where": "w%d" % i, "what": "what%d" % i} for i in range(10)]
    h = make_h(tmp_path, events=evs)
    r = mod.try_fast_recap(h, Q)
    assert set(r) == {"ok", "say", "steps", "fastpath", "engine"}
    assert r["ok"] is True and r["steps"] == 1 and r["fastpath"] == "recap" and r["engine"] == "recap"
    lines = r["say"].split("\n")
    assert lines[0] == ""
    assert lines[1] == "**Zadnje izmjene (change-log):**"
    body = lines[2:]
    assert len(body) == 8
    assert body[0] == "- `t7` [w7] what7"
    assert body[-1] == "- `t0` [w0] what0"
    assert h.req.calls == [("http://127.0.0.1:7123/events?n=15", 8)]


def test_event_defaults_and_truncation(tmp_path):
    h = make_h(tmp_path, events=[{}, {"t": "a", "what": "y" * 300}])
    r = mod.try_fast_recap(h, Q)
    body = r["say"].split("\n")[2:]
    assert body[0] == "- `a` [?] " + "y" * 110
    assert body[1] == "- `` [?] "


def test_requests_exception_no_lines_returns_none(tmp_path):
    h = make_h(tmp_path, exc=RuntimeError("down"))
    assert mod.try_fast_recap(h, Q) is None
    assert h.logs == []


def test_events_empty_or_missing_returns_none(tmp_path):
    for data in ({}, {"events": []}, {"events": None}, None):
        h = make_h(tmp_path)
        h.req.data = data
        assert mod.try_fast_recap(h, Q) is None


def test_requests_json_bad_shape_is_swallowed(tmp_path):
    h = make_h(tmp_path)
    h.req.data = ["not", "dict"]
    assert mod.try_fast_recap(h, Q) is None


def test_memory_hits_scored_and_formatted(tmp_path):
    write_mem(tmp_path, "gama", "a.md", "nothing here\nnadogradnja uradjena\nshella ostalo\n")
    write_mem(tmp_path, "transakcije", "b.md", "shell nadogradnja shella dva puta\n")
    h = make_h(tmp_path, exc=RuntimeError("x"))
    r = mod.try_fast_recap(h, "nadogradnja shella")
    lines = r["say"].split("\n")
    assert lines[0] == "**Iz memorije (najrelevantnije):**"
    assert lines[1] == "- `b.md` shell nadogradnja shella dva puta"
    assert "- `a.md` nadogradnja uradjena" in lines
    assert "- `a.md` shella ostalo" in lines
    assert "nothing here" not in r["say"]
    assert "change-log" not in r["say"]


def test_memory_prefix_match_for_long_keywords(tmp_path):
    write_mem(tmp_path, "gama", "a.md", "nadogradili smo sve\nirelevantno\n")
    h = make_h(tmp_path, exc=RuntimeError("x"))
    # "nadogradnja" (>=6 chars) matches via 5-char prefix "nadog"
    r = mod.try_fast_recap(h, "nadogradnja")
    assert "- `a.md` nadogradili smo sve" in r["say"]
    assert "irelevantno" not in r["say"]


def test_stopwords_not_keywords(tmp_path):
    write_mem(tmp_path, "gama", "a.md", "sistem juce danas\n")
    h = make_h(tmp_path, exc=RuntimeError("x"))
    assert mod.try_fast_recap(h, "sta je novo sistem juce danas") is None


def test_memory_dedup_and_limit_12(tmp_path):
    body = "\n".join("recap linija %d" % i for i in range(20)) + "\nrecap linija 1\n"
    write_mem(tmp_path, "gama", "a.md", body)
    h = make_h(tmp_path, exc=RuntimeError("x"))
    r = mod.try_fast_recap(h, "recap linija")
    items = [l for l in r["say"].split("\n") if l.startswith("- `a.md`")]
    assert len(items) == 12
    assert len(set(items)) == 12


def test_memory_line_truncated_220(tmp_path):
    write_mem(tmp_path, "gama", "a.md", "recap " + "z" * 400 + "\n")
    h = make_h(tmp_path, exc=RuntimeError("x"))
    r = mod.try_fast_recap(h, "recap")
    item = r["say"].split("\n")[1]
    assert item == "- `a.md` " + ("recap " + "z" * 400)[:220]


def test_memory_ignores_non_md_and_other_dirs(tmp_path):
    write_mem(tmp_path, "gama", "a.txt", "recap hit\n")
    write_mem(tmp_path, "other", "b.md", "recap hit\n")
    h = make_h(tmp_path, exc=RuntimeError("x"))
    assert mod.try_fast_recap(h, "recap") is None


def test_memory_unreadable_file_skipped(tmp_path):
    d = tmp_path / "memory" / "gama"
    d.mkdir(parents=True)
    (d / "dir.md").mkdir()  # open() on a directory raises
    write_mem(tmp_path, "gama", "ok.md", "recap fine\n")
    h = make_h(tmp_path, exc=RuntimeError("x"))
    r = mod.try_fast_recap(h, "recap")
    assert "- `ok.md` recap fine" in r["say"]


def test_memory_and_events_combined(tmp_path):
    write_mem(tmp_path, "gama", "a.md", "recap stvar\n")
    h = make_h(tmp_path, events=[{"t": "T", "where": "W", "what": "X"}])
    r = mod.try_fast_recap(h, "recap")
    assert r["say"] == ("**Iz memorije (najrelevantnije):**\n- `a.md` recap stvar\n"
                        "\n**Zadnje izmjene (change-log):**\n- `T` [W] X")


def test_outer_exception_logged_returns_none(tmp_path):
    def boom(s):
        raise ValueError("kaboom " + "x" * 300)

    h = make_h(tmp_path, fastcheck=boom)
    assert mod.try_fast_recap(h, Q) is None
    assert len(h.logs) == 1
    assert h.logs[0].startswith("try_fast_recap greska: kaboom")
    assert len(h.logs[0]) == len("try_fast_recap greska: ") + 120


def test_wrapper_forwards_args(monkeypatch):
    if getattr(g.try_fast_recap, "__name__", "") != "try_fast_recap":
        pytest.skip("external profile overrides try_fast_recap")
    seen = {}

    def fake(harness, text):
        seen.update(harness=harness, text=text)
        return {"ok": True, "sentinel": 1}

    monkeypatch.setattr(g, "try_fast_recap_core", fake)
    assert g.try_fast_recap("abc") == {"ok": True, "sentinel": 1}
    assert seen["harness"] is g and seen["text"] == "abc"


def test_wrapper_real_core_fastpath_off(monkeypatch):
    monkeypatch.setattr(g, "_fastpath_off", lambda: True)
    assert g.try_fast_recap("recap") is None
