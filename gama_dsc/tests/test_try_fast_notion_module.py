"""Offline characterization tests for gama_try_fast_notion and its wrapper."""
import re
import subprocess
import sys
import types

import pytest

import gama_try_fast_notion as m
import gama_harness as g

DEFAULT_PID = "41d9b192-07b6-8104-81b1-e11f0dd4ea6a"
BIN = "/usr/local/bin/gama-notion"


class _Completed:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


class _Sub:
    def __init__(self, results=None, error=None):
        self.results = list(results or [])
        self.error = error
        self.calls = []

    def run(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        if self.error:
            raise self.error
        return self.results.pop(0)


class _OS:
    def __init__(self, env=None):
        self.environ = dict(env or {})


def _ns(env=None):
    return types.SimpleNamespace(_re=re, os=_OS(env))


@pytest.fixture
def sub(monkeypatch):
    s = _Sub()
    monkeypatch.setattr(sys.modules["subprocess"], "run", s.run)
    return s


def test_no_notion_or_too_long(sub):
    assert m.try_fast_notion(_ns(), "pretraži nešto") is None
    assert m.try_fast_notion(_ns(), None) is None
    assert m.try_fast_notion(_ns(), "notion search " + "x" * 400) is None
    assert sub.calls == []


def test_notion_without_intent(sub):
    assert m.try_fast_notion(_ns(), "što je notion") is None
    assert sub.calls == []


def test_search_success(sub):
    sub.results = [_Completed(0, "hit1", "warn")]
    r = m.try_fast_notion(_ns(), "Pretraži Notion za GAMA plan i reci mi sve")
    assert r["ok"] is True and r["verified"] is True
    assert r["fastpath"] == "notion_search" and r["engine"] == "notion"
    assert "GAMA plan" in r["say"] and "hit1\nwarn" in r["say"]
    assert r["trajectory"] == [{"tool": "notion_search", "args": {"q": "GAMA plan"}, "ok": True}]
    args, kw = sub.calls[0]
    assert args[0] == [BIN, "search", "GAMA plan", "5"]
    assert kw["timeout"] == 40 and kw["capture_output"] and kw["text"]


def test_search_unicode_and_default_query(sub):
    sub.results = [_Completed(0, "x"), _Completed(0, "y")]
    r = m.try_fast_notion(_ns(), "traži notion")
    assert sub.calls[0][0][0][2] == "GAMA"
    r = m.try_fast_notion(_ns(), "nađi u notion za čćšž?")
    assert sub.calls[1][0][0][2] == "čćšž"
    assert r["fastpath"] == "notion_search"


def test_search_empty_output_none(sub):
    sub.results = [_Completed(0, "", "")]
    assert m.try_fast_notion(_ns(), "search notion foo") is None


def test_search_truncates(sub):
    sub.results = [_Completed(0, "a" * 5000)]
    r = m.try_fast_notion(_ns(), "search notion foo")
    assert r["say"].split("\n", 1)[1] == "a" * 2500


def test_read_with_uuid_and_hex32(sub):
    uid = "12345678-1234-1234-1234-123456789abc"
    sub.results = [_Completed(0, "content"), _Completed(0, "c2")]
    r = m.try_fast_notion(_ns(), "pročitaj notion " + uid.upper())
    assert r["fastpath"] == "notion_read"
    assert sub.calls[0][0][0] == [BIN, "read", uid]
    assert r["trajectory"][0]["args"] == {"id": uid}
    h32 = "0123456789abcdef0123456789abcdef"
    m.try_fast_notion(_ns(), "read notion " + h32)
    assert sub.calls[1][0][0] == [BIN, "read", h32]


def test_read_default_and_env_page(sub):
    sub.results = [_Completed(0, "c"), _Completed(0, "c")]
    m.try_fast_notion(_ns(), "read notion")
    assert sub.calls[0][0][0][2] == DEFAULT_PID
    r = m.try_fast_notion(_ns({"NOTION_HUB_PAGE_ID": "envpage"}), "sadržaj notion")
    assert sub.calls[1][0][0][2] == "envpage"
    assert "envpage" in r["say"]


def test_read_empty_and_truncate(sub):
    sub.results = [_Completed(0, ""), _Completed(0, "b" * 6000)]
    assert m.try_fast_notion(_ns(), "read notion") is None
    r = m.try_fast_notion(_ns(), "read notion")
    assert r["say"].split("\n", 1)[1] == "b" * 4000


def test_append_success(sub):
    sub.results = [_Completed(0, "ok")]
    r = m.try_fast_notion(_ns({"NOTION_HUB_PAGE_ID": "pg"}), "Dodaj u Notion: kupiti mlijeko")
    assert r["ok"] is True and r["verified"] is True
    assert r["fastpath"] == "notion_append"
    assert sub.calls[0][0][0] == [BIN, "append", "pg", "kupiti mlijeko"]
    assert r["say"] == "Dodano u Notion hub: kupiti mlijeko"
    assert r["trajectory"][0] == {"tool": "notion_append", "args": {"text": "kupiti mlijeko"}, "ok": True}


def test_append_failure(sub):
    sub.results = [_Completed(1, "out", "boom")]
    r = m.try_fast_notion(_ns(), "upiši u notion: nešto važno")
    assert r["ok"] is False and r["verified"] is False
    assert r["say"] == "Notion append greska: boom"
    assert r["trajectory"][0]["ok"] is False
    assert sub.calls[0][0][0][2] == DEFAULT_PID


def test_append_failure_falls_back_to_stdout(sub):
    sub.results = [_Completed(2, "outmsg", "")]
    r = m.try_fast_notion(_ns(), "dopisi notion: tekst ovdje")
    assert r["say"] == "Notion append greska: outmsg"


def test_append_too_short(sub):
    assert m.try_fast_notion(_ns(), "dodaj u notion: ab") is None
    assert sub.calls == []


def test_append_text_truncated(sub):
    # >400 chars is rejected before subprocess; 1500-char truncation is unreachable via this gate
    assert m.try_fast_notion(_ns(), "dodaj u notion: " + "z" * 2000) is None
    assert sub.calls == []


def test_priority_search_over_read(sub):
    sub.results = [_Completed(0, "s")]
    r = m.try_fast_notion(_ns(), "search notion read")
    assert r["fastpath"] == "notion_search"


def test_exception_returns_none(monkeypatch):
    def boom(*a, **k):
        raise OSError("no bin")
    monkeypatch.setattr(sys.modules["subprocess"], "run", boom)
    assert m.try_fast_notion(_ns(), "search notion foo") is None
    assert m.try_fast_notion(_ns(), "read notion") is None
    assert m.try_fast_notion(_ns(), "dodaj u notion: nešto tu") is None


def test_timeout_returns_none(monkeypatch):
    def boom(*a, **k):
        raise subprocess.TimeoutExpired("x", 40)
    monkeypatch.setattr(sys.modules["subprocess"], "run", boom)
    assert m.try_fast_notion(_ns(), "search notion foo") is None


def test_bad_harness_returns_none_or_raises():
    # attribute access on harness happens before the try block
    with pytest.raises(AttributeError):
        m.try_fast_notion(types.SimpleNamespace(), "notion")


def test_wrapper_forwarding(monkeypatch):
    if g.try_fast_notion.__name__ != "try_fast_notion" or \
            getattr(g.try_fast_notion, "__module__", None) != g.__name__:
        pytest.skip("wrapper overridden by external profile")
    seen = {}

    def fake(harness, text):
        seen["a"] = (harness, text)
        return {"sentinel": 1}

    monkeypatch.setattr(g, "try_fast_notion_core", fake)
    assert g.try_fast_notion("hello") == {"sentinel": 1}
    assert seen["a"] == (sys.modules[g.__name__], "hello")
