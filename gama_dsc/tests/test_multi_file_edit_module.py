"""Offline characterization tests for gama_multi_file_edit.multi_file_edit and harness wrapper g.multi_file_edit."""
import os
import time
import types

import gama_harness as g
import gama_multi_file_edit as mfe


def _fuzzy(text, old, new, ra):
    """Simple exact fake of _fuzzy_apply."""
    if old == "FUZZ":
        return {"ok": True, "text": text.replace("fuzzy_src", new), "match": "fuzzy", "score": 0.9, "line": 2}
    n = text.count(old)
    if n == 0:
        return {"ok": False, "err": "old not found", "candidate": {"line": 3, "score": 0.5}}
    if n > 1 and not ra:
        return {"ok": False, "err": "ambiguous"}
    return {"ok": True, "text": text.replace(old, new) if ra else text.replace(old, new, 1), "match": "exact"}


def _ns(tmp_path, **kw):
    calls = {"ct_begin": [], "ct_end": [], "emit": [], "journal": [], "fc_checks": [],
             "fc_rec": [], "fmt": [], "bak": [], "ok": []}
    bakroot = tmp_path / "bak"
    bakroot.mkdir(exist_ok=True)

    def ct_begin(name, paths):
        calls["ct_begin"].append((name, list(paths)))
        return "H"

    def ct_end(h, ok):
        calls["ct_end"].append((h, ok))
        return {"id": "chg1"}

    def mfe_ok(p):
        calls["ok"].append(p)
        rp = os.path.realpath(p)
        return rp if rp.startswith(str(tmp_path)) and "/outside/" not in rp else None

    def bak_dir(ts):
        calls["bak"].append(ts)
        d = bakroot / ts
        d.mkdir(exist_ok=True)
        return str(d)

    def fc_checks(paths):
        calls["fc_checks"].append(list(paths))
        return {"chk": 1}

    def fc_rec(paths, chk):
        calls["fc_rec"].append((list(paths), chk))
        return kw.get("fc_warn")

    def fmt(p):
        calls["fmt"].append(p)
        f = kw.get("fmt")
        return f(p) if f else None

    ns = types.SimpleNamespace(
        _ct_begin=ct_begin, _ct_end=kw.get("ct_end", ct_end),
        _cwd_effective=lambda: str(tmp_path),
        _emit_diff_event=lambda p, a, b: calls["emit"].append((p, a, b)),
        _fc_checks_for_paths=fc_checks, _fc_record_writes=fc_rec,
        _fmt_after_write=fmt, _fuzzy_apply=_fuzzy,
        _journal_add=kw.get("journal", lambda p, a, b: calls["journal"].append((p, a, b))),
        _mfe_backup_dir=kw.get("bak_dir", bak_dir), _mfe_ok=mfe_ok, os=os, time=time,
    )
    return ns, calls


def _f(tmp_path, name, content, binary=False):
    p = tmp_path / name
    if binary:
        p.write_bytes(content)
    else:
        p.write_text(content, encoding="utf-8")
    return p


def test_invalid_args(tmp_path):
    ns, _ = _ns(tmp_path)
    for a in (None, "x", {}, {"edits": []}, {"edits": "no"}):
        r = mfe.multi_file_edit(ns, a)
        assert r == {"ok": False, "err": "edits must be a non-empty list of {path, old, new}",
                     "errors": ["edits prazan"], "changed": 0, "files": []}


def test_validation_errors_collected(tmp_path):
    ns, calls = _ns(tmp_path)
    (tmp_path / "outside").mkdir()
    out = _f(tmp_path / "outside", "o.txt", "x")
    d = tmp_path / "adir"
    d.mkdir()
    r = mfe.multi_file_edit(ns, {"edits": [
        "str", {"old": "a", "new": "b"}, {"path": "a.txt", "new": "b"},
        {"path": "a.txt", "old": "", "new": "b"}, {"path": "a.txt", "old": "a"},
        {"path": str(out), "old": "x", "new": "y"},
        {"path": "missing.txt", "old": "a", "new": "b"},
        {"path": "adir", "old": "a", "new": "b"},
    ]})
    assert r["ok"] is False and r["err"] == "validation failed - nothing was changed"
    assert r["changed"] == 0 and r["files"] == [] and r["dry_run"] is False
    e = r["errors"]
    assert e[0] == "edits[0]: nije objekat"
    assert e[1] == "edits[1]: nema path"
    assert e[2].startswith("edits[2]: nema old")
    assert e[3].startswith("edits[3]: nema old")
    assert e[4] == "edits[4]: nema new"
    assert e[5].startswith("edits[5]: path van dozvoljenih rootova")
    assert e[6].startswith("edits[6]: file does not exist")
    assert e[7].startswith("edits[7]: file does not exist")
    assert not calls["bak"] and not calls["ct_begin"]


def test_fuzzy_failure_with_candidate_and_without(tmp_path):
    ns, calls = _ns(tmp_path)
    p = _f(tmp_path, "a.txt", "hello\nhello\n")
    r = mfe.multi_file_edit(ns, {"edits": [
        {"path": "a.txt", "old": "nope", "new": "x"},
        {"path": "a.txt", "old": "hello", "new": "x"},
    ]})
    assert r["ok"] is False
    assert r["errors"][0] == "edits[0]: old not found u a.txt (najblizi: linija 3, score 0.5)"
    assert r["errors"][1] == "edits[1]: ambiguous u a.txt"
    assert p.read_text() == "hello\nhello\n"
    assert not calls["bak"]


def test_dry_run(tmp_path):
    ns, calls = _ns(tmp_path)
    p = _f(tmp_path, "a.txt", "abc\n")
    r = mfe.multi_file_edit(ns, {"dry_run": 1, "edits": [{"path": "a.txt", "old": "abc", "new": "xyz!"}]})
    assert r["ok"] and r["dry_run"] is True and r["changed"] == 0 and r["backup_dir"] is None
    fe = r["files"][0]
    assert fe["path"] == os.path.realpath(str(p)) or fe["path"].endswith("a.txt")
    assert fe["changed"] is False and fe["would_change"] is True and fe["ops"] == 1
    assert fe["bytes"] == len("xyz!\n") and fe["fuzzy"] is None
    assert p.read_text() == "abc\n"
    assert not calls["bak"] and not calls["ct_begin"] and not calls["journal"]


def test_dry_run_noop_edit_would_not_change(tmp_path):
    ns, _ = _ns(tmp_path)
    _f(tmp_path, "a.txt", "abc\n")
    r = mfe.multi_file_edit(ns, {"dry_run": True, "edits": [{"path": "a.txt", "old": "abc", "new": "abc"}]})
    assert r["files"][0]["would_change"] is False


def test_single_edit_success_backup_calls(tmp_path):
    ns, calls = _ns(tmp_path)
    p = _f(tmp_path, "a.txt", "one two\n")
    r = mfe.multi_file_edit(ns, {"edits": [{"path": "a.txt", "old": "two", "new": "2"}]})
    assert r["ok"] is True and r["dry_run"] is False and r["changed"] == 1
    assert r["format"] == [] and r["change_id"] == "chg1" and "file_conflict" not in r
    assert p.read_text() == "one 2\n"
    fe = r["files"][0]
    assert fe["changed"] is True and fe["bytes"] == len("one 2\n")
    assert "fuzzy" not in fe and "format" not in fe
    assert open(fe["backup"]).read() == "one two\n"
    assert os.path.dirname(fe["backup"]) == r["backup_dir"]
    assert len(calls["bak"]) == 1
    path = fe["path"]
    assert calls["ct_begin"] == [("multi_file_edit", [path])]
    assert calls["ct_end"] == [("H", True)]
    assert calls["journal"] == [(path, "one two\n", "one 2\n")]
    assert calls["emit"] == [(path, "one two\n", "one 2\n")]
    assert calls["fc_checks"] == [[path]]
    assert calls["fc_rec"] == [([path], {"chk": 1})]
    assert calls["fmt"] == [path]


def test_multiple_edits_same_file_and_multiple_files(tmp_path):
    ns, calls = _ns(tmp_path)
    a = _f(tmp_path, "a.txt", "x y z\n")
    (tmp_path / "sub").mkdir()
    b = _f(tmp_path / "sub", "a.txt", "q\n")
    r = mfe.multi_file_edit(ns, {"edits": [
        {"path": "a.txt", "old": "x", "new": "1"},
        {"path": str(b), "old": "q", "new": "w"},
        {"path": "a.txt", "old": "z", "new": "3"},
    ]})
    assert r["ok"] and r["changed"] == 2
    assert a.read_text() == "1 y 3\n" and b.read_text() == "w\n"
    assert r["files"][0]["path"].endswith("a.txt") and r["files"][1]["path"].endswith("sub/a.txt")
    names = sorted(os.path.basename(f["backup"]) for f in r["files"])
    assert names == ["a.txt", "a.txt.2"]
    assert open(r["files"][0]["backup"]).read() == "x y z\n"
    assert open(r["files"][1]["backup"]).read() == "q\n"
    assert len(calls["journal"]) == 2 and len(calls["emit"]) == 2


def test_replace_all(tmp_path):
    ns, _ = _ns(tmp_path)
    p = _f(tmp_path, "a.txt", "aa aa\n")
    r = mfe.multi_file_edit(ns, {"edits": [{"path": "a.txt", "old": "aa", "new": "b", "replace_all": True}]})
    assert r["ok"] and p.read_text() == "b b\n"


def test_fuzzy_match_recorded(tmp_path):
    ns, _ = _ns(tmp_path)
    p = _f(tmp_path, "a.txt", "fuzzy_src\n")
    r = mfe.multi_file_edit(ns, {"edits": [{"path": "a.txt", "old": "FUZZ", "new": "done"}]})
    assert r["ok"] and p.read_text() == "done\n"
    assert r["files"][0]["fuzzy"] == [{"op": "edits[0]", "match": "fuzzy", "score": 0.9, "line": 2}]


def test_crlf_preserved(tmp_path):
    ns, calls = _ns(tmp_path)
    p = _f(tmp_path, "c.txt", b"a\r\nb\r\nc\r\n", binary=True)
    r = mfe.multi_file_edit(ns, {"edits": [{"path": "c.txt", "old": "b", "new": "B"}]})
    assert r["ok"]
    assert p.read_bytes() == b"a\r\nB\r\nc\r\n"
    assert open(r["files"][0]["backup"], newline="").read() == "a\nb\nc\n"
    assert calls["journal"][0][1] == "a\nb\nc\n"


def test_lf_file_not_converted(tmp_path):
    ns, _ = _ns(tmp_path)
    p = _f(tmp_path, "c.txt", b"a\nb\r\nc\n", binary=True)
    r = mfe.multi_file_edit(ns, {"edits": [{"path": "c.txt", "old": "a", "new": "A"}]})
    assert r["ok"] and p.read_bytes() == b"A\nb\r\nc\n"


def test_formatting_results_and_errors(tmp_path):
    def fmt(p):
        if p.endswith("a.txt"):
            return {"formatter": "black", "ok": True}
        if p.endswith("b.txt"):
            raise RuntimeError("fmt boom")
        return None

    ns, calls = _ns(tmp_path, fmt=fmt)
    _f(tmp_path, "a.txt", "1\n")
    _f(tmp_path, "b.txt", "2\n")
    _f(tmp_path, "c.txt", "3\n")
    r = mfe.multi_file_edit(ns, {"edits": [
        {"path": "a.txt", "old": "1", "new": "x"},
        {"path": "b.txt", "old": "2", "new": "y"},
        {"path": "c.txt", "old": "3", "new": "z"},
    ]})
    assert r["ok"] and len(calls["fmt"]) == 3
    assert r["files"][0]["format"] == {"formatter": "black", "ok": True}
    assert "format" not in r["files"][1] and "format" not in r["files"][2]
    assert len(r["format"]) == 1
    assert r["format"][0]["formatter"] == "black" and r["format"][0]["path"].endswith("a.txt")


def test_file_conflict_warning(tmp_path):
    ns, _ = _ns(tmp_path, fc_warn={"conflicts": ["other"]})
    _f(tmp_path, "a.txt", "1\n")
    r = mfe.multi_file_edit(ns, {"edits": [{"path": "a.txt", "old": "1", "new": "2"}]})
    assert r["ok"] and r["file_conflict"] == {"conflicts": ["other"]}


def test_journal_failure_ignored(tmp_path):
    def boom(*a):
        raise RuntimeError("journal")

    ns, calls = _ns(tmp_path, journal=boom)
    p = _f(tmp_path, "a.txt", "1\n")
    r = mfe.multi_file_edit(ns, {"edits": [{"path": "a.txt", "old": "1", "new": "2"}]})
    assert r["ok"] and p.read_text() == "2\n"
    assert calls["emit"] == []  # emit skipped after journal raised in same try


def test_write_failure_rolls_back(tmp_path):
    n = {"c": 0}

    def ct_end(h, ok):
        n["c"] += 1
        if ok:
            raise RuntimeError("commit failed")
        return {"id": "chgF"}

    ns, calls = _ns(tmp_path, ct_end=ct_end)
    a = _f(tmp_path, "a.txt", "orig-a\n")
    b = _f(tmp_path, "b.txt", "orig-b\n")
    r = mfe.multi_file_edit(ns, {"edits": [
        {"path": "a.txt", "old": "orig", "new": "new"},
        {"path": "b.txt", "old": "orig", "new": "new"},
    ]})
    assert r["ok"] is False and r["err"] == "write failed: commit failed"
    assert r["changed"] == 0 and r["files"] == [] and r["change_id"] == "chgF"
    assert sorted(os.path.basename(p) for p in r["rolled_back"]) == ["a.txt", "b.txt"]
    assert a.read_text() == "orig-a\n" and b.read_text() == "orig-b\n"
    assert n["c"] == 2


def test_backup_dir_failure_rolls_back_without_corruption(tmp_path):
    def bad_bak(ts):
        return str(tmp_path / "does" / "not" / "exist")

    ns, calls = _ns(tmp_path, bak_dir=bad_bak)
    a = _f(tmp_path, "a.txt", "keep\n")
    r = mfe.multi_file_edit(ns, {"edits": [{"path": "a.txt", "old": "keep", "new": "lost"}]})
    assert r["ok"] is False and r["err"].startswith("write failed:")
    assert a.read_text() == "keep\n"
    assert len(r["rolled_back"]) == 1
    assert calls["ct_end"] == [("H", False)]
    assert r["change_id"] == "chg1"


def test_error_message_truncated(tmp_path):
    def ct_end(h, ok):
        if ok:
            raise RuntimeError("e" * 500)
        return None

    ns, _ = _ns(tmp_path, ct_end=ct_end)
    _f(tmp_path, "a.txt", "1\n")
    r = mfe.multi_file_edit(ns, {"edits": [{"path": "a.txt", "old": "1", "new": "2"}]})
    assert len(r["err"]) == len("write failed: ") + 200
    assert r["change_id"] is None


def test_wrapper_delegation(tmp_path, monkeypatch):
    seen = {}

    def fake(harness, args):
        seen["h"], seen["a"] = harness, args
        return {"sentinel": True}

    monkeypatch.setattr(g, "multi_file_edit_core", fake)
    arg = {"edits": []}
    assert g.multi_file_edit(arg) == {"sentinel": True}
    assert seen["h"] is g.sys.modules["gama_harness"] or seen["h"].__name__ == g.__name__
    assert seen["a"] is arg


def test_wrapper_live_invalid_args():
    r = g.multi_file_edit({})
    assert r["ok"] is False and r["errors"] == ["edits prazan"]
