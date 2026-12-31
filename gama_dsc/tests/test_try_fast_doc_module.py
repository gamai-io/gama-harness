"""Offline characterization tests for gama_try_fast_doc.try_fast_doc and the harness wrapper."""
import re
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_try_fast_doc import try_fast_doc  # noqa: E402

Q_DOCX = 'napravi word dokument sa naslovom "Moj dokument" paragraf: Zdravo svijete'


class Env:
    def __init__(self):
        self.off = False
        self.logs = []
        self.make_calls = []
        self.make_ret = {"ok": True, "path": "/tmp/x.docx", "file_marker": "[FILE:/tmp/x.docx]"}
        self.make_exc = None
        self.fc_exc = None
        self.fc_calls = []

    def _fastpath_off(self):
        return self.off

    def _fastcheck(self, s):
        self.fc_calls.append(s)
        if self.fc_exc:
            raise self.fc_exc
        return s

    def log(self, msg):
        self.logs.append(msg)

    def make_doc(self, **kw):
        self.make_calls.append(kw)
        if self.make_exc:
            raise self.make_exc
        return self.make_ret

    def ns(self):
        return types.SimpleNamespace(_fastcheck=self._fastcheck, _fastpath_off=self._fastpath_off,
                                     _re=re, log=self.log, make_doc=self.make_doc)


@pytest.fixture
def env():
    return Env()


def run(env, text):
    return try_fast_doc(env.ns(), text)


# ---- gates ----
def test_fastpath_off_returns_none_without_calls(env):
    env.off = True
    assert run(env, Q_DOCX) is None
    assert env.fc_calls == [] and env.make_calls == []


def test_fastcheck_receives_raw_text(env):
    run(env, Q_DOCX)
    assert env.fc_calls == [Q_DOCX]


@pytest.mark.parametrize("text", [None, "", "   "])
def test_empty_text_none(env, text):
    assert run(env, text) is None
    assert env.make_calls == []


def test_fastcheck_exception_logged_and_none(env):
    env.fc_exc = ValueError("boom")
    assert run(env, Q_DOCX) is None
    assert env.logs == ["try_fast_doc greska: boom"]


# ---- intent regex ----
@pytest.mark.parametrize("text", [
    'napravi nesto sa naslovom "Abc"',
    'word dokument sa naslovom "Abc"',
    'napravi word "Abc" za kupca',
    'napravi word "Abc" ponudu',
    'napravi word "Abc" analiza',
    'napravi word "Abc" top 10',
    'napravi word "Abc" funkcija',
    'napravi word "Abc" refactor',
    'napravi word dokument bez detalja',
    'napravi excel kolone a,b',
])
def test_negative_intents(env, text):
    assert run(env, text) is None
    assert env.make_calls == []
    assert env.logs == []


def test_unicode_curly_quotes_title(env):
    r = run(env, "kreiraj docx “Naš dokument čšž”")
    assert r["ok"] is True
    assert env.make_calls[0]["title"] == "Naš dokument čšž"


def test_uppercase_keywords_lowercased(env):
    r = run(env, 'NAPRAVI WORD "Naslov"')
    assert r is not None and env.make_calls[0]["kind"] == "docx"


def test_title_via_naslovom(env):
    run(env, "napravi word naslovom: Moj naslov, kraj")
    assert env.make_calls[0]["title"] == "Moj naslov"


def test_default_title_when_only_paragraph(env):
    run(env, "napravi word dokument paragraf: tekst")
    c = env.make_calls[0]
    assert c["title"] == "GAMA dokument"
    assert c["paras"] == ["tekst"]


def test_default_paragraph(env):
    run(env, 'napravi word "Samo naslov"')
    assert env.make_calls[0]["paras"] == ["Dokument kreiran kroz GAMA vodju."]
    assert env.make_calls[0]["table"] is None


# ---- kind ----
def test_kind_docx_for_word(env):
    run(env, Q_DOCX)
    assert env.make_calls[0]["kind"] == "docx"


def test_kind_xlsx_for_excel(env):
    run(env, 'napravi excel "Tab" ')
    assert env.make_calls[0]["kind"] == "xlsx"
    assert env.make_calls[0]["table"] is None


def test_kind_docx_wins_over_excel(env):
    run(env, 'napravi word i excel "Tab"')
    assert env.make_calls[0]["kind"] == "docx"


def test_xlsx_table_parsed(env):
    r = run(env, 'napravi excel "Tab" kolone: ime, godine redovi: Ana/20, Bob/30')
    assert r["ok"]
    c = env.make_calls[0]
    assert c["kind"] == "xlsx"
    assert c["table"] == {"cols": ["ime", "godine"], "rows": [["Ana", "20"], ["Bob", "30"]]}


def test_xlsx_table_without_title_triggers_via_cols_rows(env):
    run(env, "napravi xlsx kolone: a, b redovi: 1/2")
    c = env.make_calls[0]
    assert c["title"] == "GAMA dokument"
    assert c["table"] == {"cols": ["a", "b"], "rows": [["1", "2"]]}


def test_docx_ignores_table(env):
    run(env, "napravi word kolone: a, b redovi: 1/2")
    assert env.make_calls[0]["table"] is None


# ---- make_doc results ----
def test_success_result_shape(env):
    r = run(env, Q_DOCX)
    assert r == {
        "ok": True,
        "say": "Dokument napravljen: /tmp/x.docx\n[FILE:/tmp/x.docx]",
        "steps": 1, "fastpath": "doc", "file": "/tmp/x.docx", "files": ["/tmp/x.docx"],
        "trajectory": [{"tool": "make_doc", "args": {"kind": "docx", "title": "Moj dokument"},
                        "ok": True, "file": "/tmp/x.docx"}],
    }
    assert env.make_calls == [{"kind": "docx", "title": "Moj dokument",
                               "paras": ["Zdravo svijete"], "table": None}]
    assert env.logs == []


def test_success_without_marker(env):
    env.make_ret = {"ok": True, "path": "/p"}
    assert run(env, Q_DOCX)["say"] == "Dokument napravljen: /p\n"


def test_make_doc_not_ok_returns_none(env):
    env.make_ret = {"ok": False, "error": "x"}
    assert run(env, Q_DOCX) is None
    assert env.logs == []


def test_make_doc_empty_dict_returns_none(env):
    env.make_ret = {}
    assert run(env, Q_DOCX) is None


def test_make_doc_returns_none_logs_error(env):
    env.make_ret = None
    assert run(env, Q_DOCX) is None
    assert len(env.logs) == 1 and env.logs[0].startswith("try_fast_doc greska: ")


def test_make_doc_exception_logged(env):
    env.make_exc = RuntimeError("disk full")
    assert run(env, Q_DOCX) is None
    assert env.logs == ["try_fast_doc greska: disk full"]


def test_error_message_truncated_to_120(env):
    env.make_exc = RuntimeError("e" * 500)
    run(env, Q_DOCX)
    assert env.logs == ["try_fast_doc greska: " + "e" * 120]


# ---- harness wrapper ----
def test_harness_wrapper_forwards(monkeypatch):
    gh = pytest.importorskip("gama_harness")
    w = getattr(gh, "try_fast_doc", None)
    if w is None or getattr(w, "__module__", None) != gh.__name__ or w.__name__ != "try_fast_doc" \
            or "try_fast_doc_core" not in w.__code__.co_names:
        pytest.skip("external-profile fastpath overrides try_fast_doc wrapper")
    seen = []

    def fake_core(harness, text):
        seen.append((harness, text))
        return {"sentinel": text}

    monkeypatch.setattr(gh, "try_fast_doc_core", fake_core)
    assert gh.try_fast_doc("abc") == {"sentinel": "abc"}
    assert seen[0][0] is sys.modules[gh.__name__] and seen[0][1] == "abc"
