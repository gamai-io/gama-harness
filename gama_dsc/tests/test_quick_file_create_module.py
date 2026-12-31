"""Offline characterization tests for gama_quick_file_create.quick_file_create and harness wrapper.

Note: pytest's tmp_path contains 'pytest' / 'test_' which the module's deny-regex rejects,
so a clean temp dir (/tmp/qfcdir<pid>_N) is created and removed per test instead.
"""
import contextvars
import io
import itertools
import os
import re
import shutil
import sys
import types

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from gama_quick_file_create import quick_file_create  # noqa: E402

_ctr = itertools.count()


def _lang(t):
    return "en" if re.search(r"(?i)\b(create|make|write|with|file)\b", t) else "bs"


@pytest.fixture
def d():
    p = "/tmp/qfcdir%d_%d" % (os.getpid(), next(_ctr))
    os.makedirs(p)
    yield p
    shutil.rmtree(p, ignore_errors=True)


@pytest.fixture
def ns():
    cv = contextvars.ContextVar("sid", default="")
    log = {"marks": [], "diffs": []}
    return types.SimpleNamespace(
        _CUR_SID_V=cv,
        _emit_diff_event=lambda p, a, b: log["diffs"].append((p, a, b)),
        _lang_of_text=_lang,
        _re=re,
        _read_mark=lambda sid, p: log["marks"].append((sid, p)),
        os=os,
        log=log,
    )


def test_length_gates(ns):
    assert quick_file_create(ns, None) is None
    assert quick_file_create(ns, "") is None
    assert quick_file_create(ns, "short") is None
    assert quick_file_create(ns, "/tmp/x create file a.txt with " + "x" * 400) is None


@pytest.mark.parametrize("bad", [
    "create file /tmp/x a.py with hello world",
    "/tmp/qq create file a.txt with pdf text hello",
    "/tmp/qq napravi fajl a.txt sa tekstom nemoj hello",
    "/tmp/qq create file a.txt with class Foo",
    "/tmp/qq create file a.txt with don't hello",
    "/tmp/qq napravi fajl a.txt sa tekstom aplikacija",
])
def test_deny_regex(ns, bad):
    assert quick_file_create(ns, bad) is None


def test_no_match(ns, d):
    assert quick_file_create(ns, "hello there, please do something nice for me %s" % d) is None
    assert quick_file_create(ns, "%s delete fajl a.txt sa tekstom hello" % d) is None
    assert quick_file_create(ns, "%s napravi fajl noext sa tekstom hello" % d) is None
    assert os.listdir(d) == []


def test_dir_must_exist(ns):
    assert quick_file_create(ns, "/tmp/qfc_nonexistent_zz napravi fajl a.txt sa tekstom hello") is None


def test_bs_basic(ns, d):
    ns._CUR_SID_V.set("S1")
    r = quick_file_create(ns, "%s napravi fajl a.txt sa tekstom hello world" % d)
    p = os.path.join(d, "a.txt")
    assert open(p).read() == "hello world"
    assert r["ok"] is True and r["engine"] == "file_io" and r["fastpath"] == "quick_file_create"
    assert r["steps"] == 1 and r["verified"] is True
    assert r["path"] == p and r["file"] == p
    assert r["say"].startswith("Fajl je napravljen i verifikovan: `%s` (11 B)." % p)
    assert "Sadrzaj:\n```\nhello world\n```" in r["say"]
    assert r["trajectory"] == [
        {"tool": "fs_write", "args": {"path": p, "content": "hello world"}, "ok": True}]
    assert ns.log["marks"] == [("S1", p)]
    assert ns.log["diffs"] == [(p, "", "hello world")]


def test_en_basic_and_prefix(ns, d):
    r = quick_file_create(ns, "in folder %s create a file note.md with content: hi there" % d)
    assert r is not None
    assert r["say"].startswith("File created and verified: `")
    assert "Content:\n```\nhi there\n```" in r["say"]
    assert open(os.path.join(d, "note.md")).read() == "hi there"
    assert ns.log["marks"][0][0] == ""


@pytest.mark.parametrize("verb", ["napravi", "napisi", "kreiraj", "upisi", "create", "make", "write"])
def test_verbs(ns, d, verb):
    r = quick_file_create(ns, "%s %s me file v.txt with text abc" % (d, verb))
    assert r is not None and open(os.path.join(d, "v.txt")).read() == "abc"


def test_quoted_content(ns, d):
    r = quick_file_create(ns, "%s napravi fajl q.txt sa tekstom \"ab cd\", pa nesto drugo" % d)
    assert r["trajectory"][0]["args"]["content"] == "ab cd"
    assert open(os.path.join(d, "q.txt")).read() == "ab cd"


def test_trailing_show_clause_stripped(ns, d):
    quick_file_create(ns, "%s napravi fajl s.txt sa tekstom zdravo svijete i pokazi mi sadrzaj" % d)
    assert open(os.path.join(d, "s.txt")).read() == "zdravo svijete"
    r2 = quick_file_create(ns, "%s create file e.txt with text hello and show it" % d)
    assert r2["ok"]
    assert open(os.path.join(d, "e.txt")).read() == "hello"


def test_leading_show_phrase_is_literal_content(ns, d):
    r = quick_file_create(ns, "%s napravi fajl z.txt sa tekstom i pokazi mi to" % d)
    assert r is not None and open(os.path.join(d, "z.txt")).read() == "i pokazi mi to"


def test_long_content_within_gate(ns, d):
    head = "%s napravi fajl l.txt sa tekstom " % d
    body = "y" * (400 - len(head))
    r = quick_file_create(ns, head + body)
    assert r is not None
    assert r["trajectory"][0]["args"]["content"] == body


def test_overwrites_existing(ns, d):
    p = os.path.join(d, "o.txt")
    with open(p, "w") as f:
        f.write("old content")
    r = quick_file_create(ns, "%s napravi fajl o.txt sa tekstom new" % d)
    assert open(p).read() == "new"
    assert "(3 B)" in r["say"]
    assert ns.log["diffs"] == [(p, "", "new")]


def test_utf8_size(ns, d):
    r = quick_file_create(ns, "%s napravi fajl u.txt sa tekstom čćž" % d)
    assert "(6 B)" in r["say"]


def test_readback_mismatch_returns_none(ns, d, monkeypatch):
    real_open = open

    def fake_open(p, mode="r", *a, **k):
        if "w" not in mode:
            return io.StringIO("different")
        return real_open(p, mode, *a, **k)

    monkeypatch.setattr("builtins.open", fake_open)
    assert quick_file_create(ns, "%s napravi fajl m.txt sa tekstom hello" % d) is None
    assert ns.log["marks"] == [] and ns.log["diffs"] == []


def test_readback_exception_returns_none(ns, d, monkeypatch):
    real_open = open

    def fake_open(p, mode="r", *a, **k):
        if "w" not in mode:
            raise OSError("boom")
        return real_open(p, mode, *a, **k)

    monkeypatch.setattr("builtins.open", fake_open)
    assert quick_file_create(ns, "%s napravi fajl m.txt sa tekstom hello" % d) is None


def test_write_error_returns_none(ns, d, monkeypatch):
    def fake_open(p, mode="r", *a, **k):
        raise PermissionError("denied")

    monkeypatch.setattr("builtins.open", fake_open)
    assert quick_file_create(ns, "%s napravi fajl w.txt sa tekstom hello" % d) is None


def test_makedirs_error_returns_none(ns, d):
    def bad_makedirs(*a, **k):
        raise OSError("x")

    ns.os = types.SimpleNamespace(path=os.path, makedirs=bad_makedirs)
    assert quick_file_create(ns, "%s napravi fajl w.txt sa tekstom hello" % d) is None
    assert not os.path.exists(os.path.join(d, "w.txt"))


def test_hook_failures_ignored(ns, d):
    def bad_mark(*a):
        raise RuntimeError("m")

    ns._read_mark = bad_mark
    r = quick_file_create(ns, "%s napravi fajl h.txt sa tekstom hello" % d)
    assert r["ok"] is True
    assert ns.log["diffs"] == []  # diff skipped after mark raised

    def bad_diff(*a):
        raise RuntimeError("d")

    ns._read_mark = lambda s, p: None
    ns._emit_diff_event = bad_diff
    r = quick_file_create(ns, "%s napravi fajl h2.txt sa tekstom hello" % d)
    assert r["ok"] is True


def test_missing_dep_raises():
    with pytest.raises(AttributeError):
        quick_file_create(types.SimpleNamespace(), "x" * 20)


def test_lang_exception_returns_none(ns, d):
    def bad(t):
        raise RuntimeError("l")

    ns._lang_of_text = bad
    assert quick_file_create(ns, "%s napravi fajl k.txt sa tekstom hello" % d) is None


def test_wrapper_forwarding():
    import gama_quick_file_create as m
    src = open(os.path.join(ROOT, "gama_harness.py"), encoding="utf-8").read()
    assert "from gama_quick_file_create import quick_file_create as _quick_file_create_core" in src
    assert "return _quick_file_create_core(sys.modules[__name__], text)" in src
    assert callable(m.quick_file_create)
