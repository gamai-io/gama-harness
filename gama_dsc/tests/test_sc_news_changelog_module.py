"""Offline characterization tests for gama_sc_news_changelog.sc_news_changelog."""
import datetime as dt
import os
import re
import sys
import types

import pytest

import gama_sc_news_changelog as mod


def _ns(workdir):
    return types.SimpleNamespace(WORKDIR=str(workdir), _re=re, os=os)


@pytest.fixture
def env(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    wd = tmp_path / "wd"
    wd.mkdir()
    return types.SimpleNamespace(wd=wd, home=home, h=_ns(wd))


def _write(env, text):
    (env.wd / "CHANGELOG.md").write_text(text, encoding="utf-8")


def _ago(days):
    return (dt.date.today() - dt.timedelta(days=days)).isoformat()


def _mem(env, text):
    d = env.home / ".agents/memory/transakcije"
    d.mkdir(parents=True)
    (d / (dt.date.today().isoformat() + ".md")).write_text(text, encoding="utf-8")


def test_missing_changelog_returns_none(env):
    assert mod.sc_news_changelog(env.h, "novosti") is None


def test_unreadable_changelog_returns_none(env):
    (env.wd / "CHANGELOG.md").mkdir()  # directory -> open raises
    assert mod.sc_news_changelog(env.h, "novosti") is None


def test_no_header_match_returns_none(env):
    _write(env, "# Changelog\n\n## Unreleased\n- x\n")
    assert mod.sc_news_changelog(env.h, "") is None


@pytest.mark.parametrize("sep", ["—", "-", "–"])
def test_header_separators(env, sep):
    _write(env, "## [1.2.3] %s 2024-05-06\n- a\n" % sep)
    r = mod.sc_news_changelog(env.h, "")
    assert r["version"] == "1.2.3" and r["date"] == "2024-05-06"
    assert r["source"] == "CHANGELOG.md"


def test_header_without_brackets_or_bad_date_no_match(env):
    _write(env, "## 1.0 - 2024-05-06\n- a\n")
    assert mod.sc_news_changelog(env.h, "") is None
    _write(env, "## [1.0] - 2024-5-6\n- a\n")
    assert mod.sc_news_changelog(env.h, "") is None


def test_bullets_listed_and_capped_at_five(env):
    body = "".join("- item%d\n" % i for i in range(8))
    _write(env, "## [2.0] - 2024-01-01\n" + body)
    r = mod.sc_news_changelog(env.h, "")
    assert r["say"].startswith("Najnovije izdanje **2.0** (2024-01-01):\n")
    assert r["say"].splitlines()[1:6] == ["- item%d" % i for i in range(5)]
    assert "item5" not in r["say"]


def test_only_first_section_and_non_bullets_ignored(env):
    _write(env, "## [2.0] - 2024-01-01\ntext\n  - indented\n* star\n"
                "## [1.0] - 2023-01-01\n- old\n")
    r = mod.sc_news_changelog(env.h, "")
    assert "- indented" in r["say"]
    assert "old" not in r["say"] and "star" not in r["say"]


def test_no_bullets_message(env):
    _write(env, "## [2.0] - 2024-01-01\njust text\n")
    r = mod.sc_news_changelog(env.h, "")
    assert r["say"] == "Najnovije izdanje: **2.0** (2024-01-01)."


def test_latest_is_first_match(env):
    _write(env, "## [3.0] - 2024-03-03\n- c\n## [2.0] - 2024-02-02\n- b\n")
    assert mod.sc_news_changelog(env.h, "")["version"] == "3.0"


def test_invalid_utf8_replaced(env):
    (env.wd / "CHANGELOG.md").write_bytes(b"## [1.0] - 2024-01-01\n- caf\xff ok\n")
    r = mod.sc_news_changelog(env.h, "")
    assert "caf" in r["say"] and "�" in r["say"]


def test_window_old_release_says_no_new_changes(env):
    _write(env, "## [1.0] - 2000-01-01\n- a\n")
    r = mod.sc_news_changelog(env.h, "sta ima novo zadnja 3 dana")
    assert r == dict(
        say="No new changes in the last 3 dana. Latest release: **1.0** (2000-01-01).",
        source="CHANGELOG.md", version="1.0", date="2000-01-01")


def test_window_days_fresh_returns_bullets(env):
    _write(env, "## [1.0] - %s\n- a\n" % _ago(2))
    r = mod.sc_news_changelog(env.h, "zadnjih 5 dana")
    assert r["say"].startswith("Najnovije izdanje **1.0**")
    assert "- a" in r["say"]


def test_window_days_boundary(env):
    _write(env, "## [1.0] - %s\n- a\n" % _ago(3))
    assert "No new changes" not in mod.sc_news_changelog(env.h, "zadnja 3 dana")["say"]
    _write(env, "## [1.0] - %s\n- a\n" % _ago(4))
    assert "No new changes" in mod.sc_news_changelog(env.h, "zadnja 3 dana")["say"]


def test_window_one_day_min_is_one(env):
    _write(env, "## [1.0] - %s\n- a\n" % _ago(1))
    assert "No new changes" not in mod.sc_news_changelog(env.h, "zadnji 0 dana")["say"]


@pytest.mark.parametrize("unit", ["sata", "sat", "h"])
def test_window_hours_requires_today(env, unit):
    _write(env, "## [1.0] - %s\n- a\n" % _ago(1))
    r = mod.sc_news_changelog(env.h, "zadnjih 5 %s" % unit)
    assert "No new changes in the last 5 %s" % unit in r["say"]
    _write(env, "## [1.0] - %s\n- a\n" % _ago(0))
    r = mod.sc_news_changelog(env.h, "zadnjih 5 %s" % unit)
    assert "No new changes" not in r["say"]


def test_window_hours_ge_24_uses_day_rule(env):
    _write(env, "## [1.0] - %s\n- a\n" % _ago(1))
    assert "No new changes" not in mod.sc_news_changelog(env.h, "zadnjih 48 h")["say"]


def test_window_units_d_and_dan(env):
    _write(env, "## [1.0] - 2000-01-01\n- a\n")
    assert "last 2 d." in mod.sc_news_changelog(env.h, "zadnja 2 d")["say"]
    assert "last 1 dan." in mod.sc_news_changelog(env.h, "zadnji 1 dan")["say"]


def test_window_no_match_variants(env):
    _write(env, "## [1.0] - 2000-01-01\n- a\n")
    for t in ["zadnja dana", "poslednja 3 dana", "zadnja 3 minuta", ""]:
        assert "No new changes" not in mod.sc_news_changelog(env.h, t)["say"]


def test_window_whitespace_before_unit_optional(env):
    _write(env, "## [1.0] - 2000-01-01\n- a\n")
    assert "No new changes in the last 3 dana" in \
        mod.sc_news_changelog(env.h, "zadnja 3dana")["say"]


def test_memory_count_appended(env):
    _write(env, "## [1.0] - 2024-01-01\n- a\n")
    _mem(env, "- one\n  - two\nnot\n- three\n")
    r = mod.sc_news_changelog(env.h, "")
    assert r["say"].endswith("\nDanas u zajedničkoj memoriji: 3 zapisa.")


def test_memory_zero_entries_not_appended(env):
    _write(env, "## [1.0] - 2024-01-01\n- a\n")
    _mem(env, "nothing\n")
    assert "memoriji" not in mod.sc_news_changelog(env.h, "")["say"]


def test_memory_missing_not_appended(env):
    _write(env, "## [1.0] - 2024-01-01\n- a\n")
    assert "memoriji" not in mod.sc_news_changelog(env.h, "")["say"]


def test_memory_error_swallowed(env):
    _write(env, "## [1.0] - 2024-01-01\n- a\n")

    def boom(p):
        raise RuntimeError("boom")

    class FakeOs:
        path = types.SimpleNamespace(join=os.path.join, expanduser=boom)

    h = types.SimpleNamespace(WORKDIR=str(env.wd), _re=re, os=FakeOs)
    r = mod.sc_news_changelog(h, "")
    assert r["say"].startswith("Najnovije izdanje **1.0**")


def test_old_window_result_has_no_memory_line(env):
    _write(env, "## [1.0] - 2000-01-01\n- a\n")
    _mem(env, "- x\n")
    assert "memoriji" not in mod.sc_news_changelog(env.h, "zadnja 1 dan")["say"]


def test_result_shape_keys(env):
    _write(env, "## [1.0] - 2024-01-01\n- a\n")
    r = mod.sc_news_changelog(env.h, "")
    assert set(r) == {"say", "source", "version", "date"}
    assert isinstance(r["say"], str)


def test_harness_wrapper_forwards(monkeypatch):
    import gama_harness as gh
    seen = {}

    def fake(h, t):
        seen["args"] = (h, t)
        return dict(say="x")

    monkeypatch.setattr(gh, "_sc_news_changelog_core", fake)
    assert gh._sc_news_changelog("abc") == dict(say="x")
    assert seen["args"] == (sys.modules[gh.__name__], "abc")


def test_harness_wrapper_passes_none_through(monkeypatch):
    import gama_harness as gh
    monkeypatch.setattr(gh, "_sc_news_changelog_core", lambda h, t: None)
    assert gh._sc_news_changelog("q") is None
