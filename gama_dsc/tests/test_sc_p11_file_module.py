"""Offline characterization tests for gama_sc_p11_file.sc_p11_file and harness wrapper g._sc_p11_file."""
import os
import re
import types

import pytest

import gama_sc_p11_file as m
import gama_harness as g


EXPORT_RE = re.compile(r"(?:^|\b)export\s+na\b", re.I)
MAIL_RE = re.compile(r"(?:zadnji|zadnjih|posljednji)\s+(\d+)\s+(?:mailova|mail|mejlova|mejl)", re.I)
READ_RE = re.compile(r"^(procitaj|listaj|izlistaj)\s+(.+)$", re.I)


def _extract(rest):
    mm = re.search(r"[\"'`]?((?:/|~|\./|\.\./|[A-Za-z]:[\\/]|\\\\)[^\s\"'`]+|[\w./-]+\.[A-Za-z0-9]{1,8})", rest)
    if not mm:
        return ""
    return os.path.expanduser(mm.group(1).strip().strip(".,;:"))


_DEFAULT = object()


def _ns(call=_DEFAULT, **over):
    calls = []
    cands = []

    def sc_call(name, args):
        calls.append((name, args))
        if call is _DEFAULT:
            return {"ok": True}
        if isinstance(call, Exception):
            raise call
        return call(name, args) if callable(call) else call

    ns = types.SimpleNamespace(
        _SC_P11_EXPORT_RE=EXPORT_RE,
        _SC_P11_MAIL_RE=MAIL_RE,
        _SC_P11_READ_RE=READ_RE,
        _re=re,
        _sc_call=sc_call,
        _sc_candidate=lambda *a, **k: cands.append(a),
        _sc_extract_path=_extract,
        os=os,
    )
    for k, v in over.items():
        setattr(ns, k, v)
    ns.calls = calls
    ns.cands = cands
    return ns


# ---- export gate ----

def test_export_registers_candidate_and_returns_none():
    ns = _ns()
    assert m.sc_p11_file(ns, "export na excel") is None
    assert ns.cands == [("file_export", "export na excel")]
    assert ns.calls == []


def test_export_wins_over_mail():
    ns = _ns()
    assert m.sc_p11_file(ns, "export na pdf zadnjih 3 mailova") is None
    assert ns.cands and ns.calls == []


# ---- mail gate ----

def test_mail_success_formats_lines():
    res = [{"date": "2024-01-01T10:00:00+00:00xx", "from": "a@b.c", "subject": "Hi"}, "junk"]
    ns = _ns(call={"ok": True, "results": res})
    out = m.sc_p11_file(ns, "zadnjih 3 mailova od marko")
    assert ns.calls == [("email_search", {"query": "marko", "limit": 3, "since_days": 30})]
    assert out["query"] == "marko"
    assert out["results"] == res
    assert out["say"].startswith("**Zadnjih 1 mailova za 'marko':**\n")
    assert "- 2024-01-01T10:00:00+ | a@b.c | Hi" in out["say"]


def test_mail_no_query_and_limit_clamped():
    ns = _ns(call={"results": [{"subject": "s"}]})
    out = m.sc_p11_file(ns, "zadnji 99 mail")
    assert ns.calls[0][1] == {"query": "", "limit": 20, "since_days": 30}
    assert out["say"] == "**Zadnjih 1 mailova:**\n-  |  | s"
    zero = _ns(call={"results": [{"subject": "s"}]})
    m.sc_p11_file(zero, "zadnji 0 mail")
    assert zero.calls[0][1]["limit"] == 1


@pytest.mark.parametrize("prefix", ["od", "sa", "iz"])
def test_mail_query_prefixes(prefix):
    ns = _ns(call={"results": []})
    out = m.sc_p11_file(ns, "zadnjih 5 mail %s ivan.k" % prefix)
    assert out["query"] == "ivan.k"


def test_mail_empty_results():
    ns = _ns(call={"ok": True, "results": []})
    out = m.sc_p11_file(ns, "zadnjih 4 mejlova")
    assert out == {"say": "No emails for query 'svi' (last 4).", "results": [], "query": ""}


def test_mail_empty_results_with_query():
    ns = _ns(call={"results": None})
    out = m.sc_p11_file(ns, "zadnjih 2 mejl od abc")
    assert out["say"] == "No emails for query 'abc' (last 2)."


def test_mail_results_truncated_to_n():
    res = [{"subject": "s%d" % i} for i in range(5)]
    ns = _ns(call={"results": res})
    out = m.sc_p11_file(ns, "zadnji 2 mail")
    assert out["results"] == res[:2]
    assert out["say"].count("\n- ") == 2


@pytest.mark.parametrize("r", [None, "str", [], {"ok": False, "results": [1]}])
def test_mail_bad_result_shapes_return_none(r):
    assert m.sc_p11_file(_ns(call=r), "zadnji 2 mail") is None


def test_mail_call_exception_returns_none():
    assert m.sc_p11_file(_ns(call=RuntimeError("x")), "zadnji 2 mail") is None


def test_mail_int_failure_falls_back_to_five():
    class BadRe:
        def search(self, t):
            class M:
                def group(self, i):
                    return "abc"
            return M()

    ns = _ns(call={"results": []}, _SC_P11_MAIL_RE=BadRe())
    m.sc_p11_file(ns, "anything")
    assert ns.calls[0][1]["limit"] == 5


# ---- read / list gate ----

def test_read_regex_requires_start_and_verb():
    ns = _ns()
    assert m.sc_p11_file(ns, "molim procitaj /tmp/x.txt") is None
    assert m.sc_p11_file(ns, "citaj /tmp/x.txt") is None
    assert m.sc_p11_file(ns, "hello") is None
    assert m.sc_p11_file(ns, "") is None
    assert ns.calls == []


def test_read_no_path_returns_none():
    ns = _ns()
    assert m.sc_p11_file(ns, "procitaj nesto bez putanje") is None
    assert ns.calls == []


def test_read_file_success(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("hello")
    ns = _ns(call={"ok": True, "text": "hello", "lines": 1, "path": "/shown"})
    out = m.sc_p11_file(ns, "procitaj %s" % f)
    assert ns.calls == [("fs_read", {"path": str(f), "limit": 2000})]
    assert out["path"] == str(f)
    assert out["text"] == "hello"
    assert out["say"] == "Pročitao sam /shown (1 linija):\n```\nhello\n```"


def test_read_file_limit_and_fallback_path(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("x")
    ns = _ns(call={"text": "y" * 5000})
    out = m.sc_p11_file(ns, "Procitaj %s prvih 7 linija" % f)
    assert ns.calls[0][1]["limit"] == 7
    assert len(out["text"]) == 4000
    assert "(0 linija)" in out["say"] and str(f) in out["say"]


def test_read_zadnjih_limit(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("x")
    ns = _ns(call={"text": ""})
    m.sc_p11_file(ns, "procitaj %s zadnjih 30 linija" % f)
    assert ns.calls[0][1]["limit"] == 30


def test_read_missing_file_returns_none(tmp_path):
    ns = _ns()
    assert m.sc_p11_file(ns, "procitaj %s" % (tmp_path / "nope.txt")) is None
    assert ns.calls == []


def test_read_directory_not_file_returns_none(tmp_path):
    ns = _ns()
    assert m.sc_p11_file(ns, "procitaj %s" % tmp_path) is None
    assert ns.calls == []


@pytest.mark.parametrize("r", [None, "x", {"ok": False, "text": "t"}])
def test_read_bad_result_returns_none(tmp_path, r):
    f = tmp_path / "a.txt"
    f.write_text("x")
    assert m.sc_p11_file(_ns(call=r), "procitaj %s" % f) is None


def test_read_call_exception_returns_none(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("x")
    assert m.sc_p11_file(_ns(call=ValueError("boom")), "procitaj %s" % f) is None


def test_isdir_exception_returns_none(tmp_path):
    class BadOs:
        class path:
            @staticmethod
            def isdir(p):
                raise OSError("x")

            isfile = isdir

    ns = _ns(os=BadOs)
    assert m.sc_p11_file(ns, "procitaj %s" % tmp_path) is None


@pytest.mark.parametrize("verb", ["listaj", "izlistaj", "LISTAJ"])
def test_list_dir_success(tmp_path, verb):
    ns = _ns(call={"ok": True, "paths": ["/a/b.txt", "/a/c.txt"]})
    out = m.sc_p11_file(ns, "%s %s" % (verb, tmp_path))
    if verb == "LISTAJ":  # verb compared case-sensitively -> falls to file branch (dir -> None)
        assert out is None
        return
    assert ns.calls == [("fs_glob", {"pattern": "*", "path": str(tmp_path)})]
    assert out["items"] == ["/a/b.txt", "/a/c.txt"]
    assert out["path"] == str(tmp_path)
    assert out["say"] == "Folder **%s** ima 2 stavki:\n- b.txt\n- c.txt" % tmp_path


def test_list_dir_key_fallbacks_and_dict_items(tmp_path):
    ns = _ns(call={"matches": {"/x/1": 1, "/x/2": 2}})
    out = m.sc_p11_file(ns, "listaj %s" % tmp_path)
    assert out["items"] == ["/x/1", "/x/2"]
    ns = _ns(call={"files": ["/f"]})
    assert m.sc_p11_file(ns, "listaj %s" % tmp_path)["items"] == ["/f"]
    ns = _ns(call={"results": ["/r"]})
    assert m.sc_p11_file(ns, "listaj %s" % tmp_path)["items"] == ["/r"]
    ns = _ns(call={})
    out = m.sc_p11_file(ns, "listaj %s" % tmp_path)
    assert out["items"] == [] and "ima 0 stavki" in out["say"]


def test_list_dir_caps_items(tmp_path):
    ns = _ns(call={"paths": ["/p/%d" % i for i in range(80)]})
    out = m.sc_p11_file(ns, "listaj %s" % tmp_path)
    assert len(out["items"]) == 50
    assert "ima 50 stavki" in out["say"]
    assert out["say"].count("\n- ") == 25


def test_list_non_dir_returns_none(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("x")
    ns = _ns()
    assert m.sc_p11_file(ns, "listaj %s" % f) is None
    assert ns.calls == []


@pytest.mark.parametrize("r", [None, "x", {"ok": False}])
def test_list_bad_result_returns_none(tmp_path, r):
    assert m.sc_p11_file(_ns(call=r), "listaj %s" % tmp_path) is None


def test_list_call_exception_returns_none(tmp_path):
    assert m.sc_p11_file(_ns(call=RuntimeError("x")), "listaj %s" % tmp_path) is None


# ---- raw vs t, wrapper ----

def test_raw_is_ignored(tmp_path):
    ns = _ns(call={"results": []})
    a = m.sc_p11_file(ns, "zadnji 2 mail", raw="RAW OTHER")
    b = m.sc_p11_file(_ns(call={"results": []}), "zadnji 2 mail")
    assert a == b


def test_wrapper_forwards_default_and_keyword(monkeypatch):
    seen = []

    def fake(harness, t, raw=None):
        seen.append((harness, t, raw))
        return {"ok": 1}

    monkeypatch.setattr(g, "_sc_p11_file_core", fake)
    assert g._sc_p11_file("abc") == {"ok": 1}
    assert g._sc_p11_file("abc", raw="R") == {"ok": 1}
    assert g._sc_p11_file("abc", "P") == {"ok": 1}
    assert seen == [(g, "abc", None), (g, "abc", "R"), (g, "abc", "P")]
    import sys
    assert seen[0][0] is sys.modules[g.__name__]


def test_wrapper_live_context(monkeypatch):
    monkeypatch.setattr(g, "_sc_candidate", lambda *a, **k: None)
    assert g._sc_p11_file("export na excel") is None
    assert g._sc_p11_file("nothing relevant here") is None


def test_wrapper_uses_live_sc_call(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "_sc_call", lambda n, a: calls.append((n, a)) or {"results": []})
    out = g._sc_p11_file("zadnjih 3 mailova od ana", raw="x")
    assert calls == [("email_search", {"query": "ana", "limit": 3, "since_days": 30})]
    assert out["query"] == "ana"
