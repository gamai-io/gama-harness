"""Offline characterization tests for gama_prose_task.prose_task."""
import os
import re
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import gama_prose_task as M  # noqa: E402


def _route(owner="prose", allow=True):
    return lambda text: {"allow_fastpath": allow, "owner": owner}


def _h(route=None, **kw):
    ns = types.SimpleNamespace(_re=re, _turn_route=route or _route(), os=os)
    for k, v in kw.items():
        setattr(ns, k, v)
    return ns


@pytest.fixture(autouse=True)
def fake_turnplan(monkeypatch):
    tp = types.ModuleType("gama_turnplan")
    tp.classify = lambda text: {}
    monkeypatch.setitem(sys.modules, "gama_turnplan", tp)
    return tp


def run(text, **kw):
    return M.prose_task(_h(**kw), text)


# ---- length / empty / non-string ----
@pytest.mark.parametrize("v", [None, "", 0, False, []])
def test_empty_falsy(v):
    assert run(v) is False


def test_too_long():
    assert run("napisi tekst " + "a" * 1200) is False


def test_non_string_is_stringified():
    assert run(12345) is False


def test_returns_bool():
    assert run("napisi tri razloga") is True
    assert run("pdf") is False


# ---- route gates ----
def test_route_no_allow_fastpath():
    assert run("napisi tri razloga", route=_route(allow=False)) is False


def test_route_owner_not_prose():
    assert run("napisi tri razloga", route=_route(owner="tools")) is False


def test_route_exception_is_ignored():
    def boom(t):
        raise RuntimeError("x")
    assert run("napisi tri razloga", route=boom) is True


def test_route_receives_original_text():
    seen = []

    def r(t):
        seen.append(t)
        return {"allow_fastpath": True, "owner": "prose"}
    run("Napisi Tri Razloga", route=r)
    assert seen == ["Napisi Tri Razloga"]


# ---- guards ----
def test_recall_guard():
    assert run("napisi tri razloga iz sjećanja") is False
    assert run("šta si zapamtio, navedi tri razloga") is False
    assert run("podsjeti me na tri savjeta") is False


def test_turnplan_write_blocks(fake_turnplan):
    fake_turnplan.classify = lambda t: {"allow_write": True, "kind": "code_fix"}
    assert run("napisi tri razloga") is False
    fake_turnplan.classify = lambda t: {"allow_write": True, "artifact": "mail"}
    assert run("napisi tri razloga") is False


def test_turnplan_write_other_kind_allows(fake_turnplan):
    fake_turnplan.classify = lambda t: {"allow_write": True, "kind": "chat", "artifact": "none"}
    assert run("napisi tri razloga") is True


def test_turnplan_no_write_allows(fake_turnplan):
    fake_turnplan.classify = lambda t: {"allow_write": False, "kind": "code_fix"}
    assert run("napisi tri razloga") is True


def test_turnplan_exception_ignored(fake_turnplan):
    def boom(t):
        raise RuntimeError
    fake_turnplan.classify = boom
    assert run("napisi tri razloga") is True


@pytest.mark.parametrize("t", [
    "napisi pdf o tome", "napravi excel tabelu", "napisi mail kupcu", "napisi sql upit",
    "zakazi sastanak", "napisi fajl", "napisi dokument", "napisi nacrt teksta",
])
def test_file_tool_keywords_block(t):
    assert run(t) is False


def test_existing_file_path_blocks(tmp_path):
    f = tmp_path / "big"
    f.write_text("x")
    assert run("objasni tekst %s" % f) is False


def test_nonexistent_path_not_blocking_by_isfile():
    # path outside tmp/root/home/... prefixes, doesn't exist, no ext
    assert run("napisi tri razloga /zzz/nema") is True


@pytest.mark.parametrize("t", [
    "napisi tri razloga u /tmp/x", "napisi tekst u /home/a", "objasni /root/b tekst",
])
def test_abs_dirs_block(t):
    assert run(t) is False


@pytest.mark.parametrize("t", ["napisi izvjestaj.md", "objasni tekst a.py", "napisi tri razloga x.JSON"])
def test_extension_blocks(t):
    assert run(t) is False


# ---- prose branches ----
def test_fuzzy_typos():
    assert run("nmisi mi tri rzloga zsto je test vazn") is True


def test_fuzzy_verb_only_not_enough():
    # verb matches, noun does not; falls through to other branches (none match)
    assert run("napisi zzzz qqqq") is False


def test_question_short():
    assert run("kako radi motor?") is True
    assert run("What is love") is True
    assert run("why sky blue") is True


def test_question_with_excluded_word():
    assert run("koliko ima kupaca") is False
    assert run("kako je stanje") is False


def test_question_too_long_falls_through():
    t = "kako " + "x " * 100
    assert len(t) > 180
    assert run(t) is False


def test_dali_isplati():
    assert run("dali se isplati kupiti auto") is True
    assert run("je li bolje putovati vlakom") is True


def test_list_request():
    assert run("daj mi tri savjeta za spavanje") is True
    assert run("give me 3 tips for sleep") is True
    assert run("nabroji prednosti jogurta") is True


def test_verb_plus_noun():
    assert run("write a short poem about autumn and rain in the long dark night of the year, please make it rhyme nicely and be warm") is True
    assert run("sastavi pismo prijatelju o praznicima") is True
    assert run("prevedi tekst na engleski") is True


def test_short_directive_start():
    assert run("objasni relativnost") is True
    assert run("explain gravity") is True
    assert run("šta je entropija") is True


def test_directive_long_not_matched():
    t = "objasni " + "x" * 220
    assert run(t) is False


def test_no_match_returns_false():
    assert run("hello there") is False
    assert run("izbrisi sve") is False


def test_case_insensitive():
    assert run("NAPISI TRI RAZLOGA") is True


# ---- error handling ----
def test_missing_harness_attrs_raise_before_try():
    # attribute lookups happen outside the try block
    with pytest.raises(AttributeError):
        M.prose_task(types.SimpleNamespace(), "x")


def test_internal_exception_returns_false():
    class BadRe:
        def search(self, *a, **k):
            raise RuntimeError("boom")
        findall = search
    h = _h()
    h._re = BadRe()
    assert M.prose_task(h, "napisi tri razloga") is False


# ---- wrapper forwarding ----
def test_harness_wrapper_source_forwards():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8", errors="replace")
    assert "from gama_prose_task import prose_task as _prose_task_core" in src
    assert re.search(
        r"def _prose_task\(text\):\n\s+return _prose_task_core\(sys\.modules\[__name__\], text\)", src)


def test_wrapper_forwarding_semantics(monkeypatch):
    calls = []
    monkeypatch.setattr(M, "prose_task", lambda h, t: calls.append((h, t)) or True)
    mod = types.ModuleType("fakeh")
    exec("from gama_prose_task import prose_task as _core\n"
         "import sys\n"
         "def _prose_task(text):\n    return _core(sys.modules[__name__], text)\n", mod.__dict__)
    sys.modules["fakeh"] = mod
    try:
        assert mod._prose_task("hi") is True
    finally:
        del sys.modules["fakeh"]
    assert calls == [(mod, "hi")]
