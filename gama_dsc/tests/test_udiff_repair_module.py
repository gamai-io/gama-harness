"""Offline characterization tests for gama_udiff_repair.udiff_repair
and the harness wrapper g._udiff_repair."""
import os as _real_os
import time as _real_time
import types

import gama_harness as g
import gama_udiff_repair as gur


def _hunk(old, new, start=1, header="@@ -1 +1 @@", start_old=None):
    d = {"old": old, "new": new, "start": start, "header": header}
    if start_old is not None:
        d["start_old"] = start_old
    return d


def _ns(tmp_path, spec, fuzzy=None, in_roots=None):
    calls = {"begin": [], "end": [], "fuzzy": [], "bak": []}
    bak = tmp_path / "bak"
    bak.mkdir(exist_ok=True)

    def _fz(text, ob, nb, flag, hint_line=None):
        calls["fuzzy"].append((ob, nb, flag, hint_line))
        if fuzzy is not None:
            return fuzzy(text, ob, nb, flag, hint_line)
        if ob in text:
            return {"ok": True, "text": text.replace(ob, nb, 1)}
        return {"ok": False, "err": "no match"}

    def _begin(name, paths):
        calls["begin"].append((name, list(paths)))
        return "CH"

    def _end(ch, ok):
        calls["end"].append((ch, ok))
        return {"id": "chg1"}

    def _bd(stamp):
        calls["bak"].append(stamp)
        return str(bak)

    ns = types.SimpleNamespace(
        _ct_begin=_begin, _ct_end=_end, _fuzzy_apply=_fz,
        _mfe_backup_dir=_bd,
        _nt_in_roots=in_roots or (lambda p: _real_os.path.realpath(p)),
        _udiff_parse=lambda patch: spec,
        os=_real_os, time=_real_time)
    return ns, calls, bak


def test_unparsable_patch(tmp_path):
    ns, calls, _ = _ns(tmp_path, {})
    r = gur.udiff_repair(ns, "junk", str(tmp_path))
    assert r == {"ok": False, "err": "no parsed hunks", "files": []}
    assert calls["begin"] == []


def test_out_of_root_path(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    ns, calls, _ = _ns(tmp_path, {"../x.txt": [_hunk(["a\n"], ["b\n"])]})
    r = gur.udiff_repair(ns, "p", str(repo))
    assert r["ok"] is False and r["err"] == "udiff_repair not applied"
    assert r["errors"] == ["../x.txt: putanja van repoa"]
    assert r["files"] == []


def test_nt_in_roots_none(tmp_path):
    ns, _, _ = _ns(tmp_path, {"a.txt": [_hunk(["a\n"], ["b\n"])]},
                   in_roots=lambda p: None)
    r = gur.udiff_repair(ns, "p", str(tmp_path))
    assert r["errors"] == ["a.txt: putanja van repoa"]


def test_apply_success_with_backup_and_checkpoint(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("one\ntwo\n")
    ns, calls, bak = _ns(tmp_path, {"a.txt": [_hunk(["two\n"], ["TWO\n"], start=2)]})
    r = gur.udiff_repair(ns, "p", str(tmp_path))
    assert r["ok"] is True and r["applied"] is True
    assert r["mode"] == "udiff_repair" and r["check_only"] is False
    assert r["backup_dir"] == str(bak) and r["change_id"] == "chg1"
    assert f.read_text() == "one\nTWO\n"
    (d,) = r["files"]
    assert d["changed"] is True and d["bytes"] == len("one\nTWO\n")
    assert d["backup"] == str(bak / "udiff_a.txt")
    assert (bak / "udiff_a.txt").read_text() == "one\ntwo\n"
    assert calls["begin"] == [("apply_patch", [str(f.resolve())])]
    assert calls["end"] == [("CH", True)]
    assert len(calls["bak"][0]) == 15  # %Y%m%d_%H%M%S


def test_dry_run_does_not_write(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("one\n")
    ns, calls, _ = _ns(tmp_path, {"a.txt": [_hunk(["one\n"], ["1\n"])]})
    r = gur.udiff_repair(ns, "p", str(tmp_path), apply=False)
    assert r == {"ok": True, "applied": False, "mode": "udiff_repair",
                 "check_only": True, "would_apply": ["a.txt"]}
    assert f.read_text() == "one\n"
    assert calls["begin"] == [] and calls["bak"] == []


def test_fuzzy_failure_collects_errors(tmp_path):
    (tmp_path / "a.txt").write_text("one\n")
    ns, calls, _ = _ns(tmp_path, {"a.txt": [_hunk(["zzz\n"], ["y\n"], header="@@ H @@")]})
    r = gur.udiff_repair(ns, "p", str(tmp_path))
    assert r["ok"] is False and r["err"] == "udiff_repair not applied"
    assert r["errors"] == ["a.txt @@ H @@: no match"]
    assert (tmp_path / "a.txt").read_text() == "one\n"
    assert calls["begin"] == []


def test_one_file_fails_blocks_all(tmp_path):
    (tmp_path / "a.txt").write_text("one\n")
    (tmp_path / "b.txt").write_text("two\n")
    spec = {"a.txt": [_hunk(["one\n"], ["1\n"])],
            "b.txt": [_hunk(["nope\n"], ["2\n"], header="HB")]}
    ns, _, _ = _ns(tmp_path, spec)
    r = gur.udiff_repair(ns, "p", str(tmp_path))
    assert r["ok"] is False and len(r["errors"]) == 1
    assert (tmp_path / "a.txt").read_text() == "one\n"


def test_errors_truncated_to_ten(tmp_path):
    spec = {"f%d.txt" % i: [_hunk(["a\n"], ["b\n"])] for i in range(15)}
    ns, _, _ = _ns(tmp_path, spec, in_roots=lambda p: None)
    r = gur.udiff_repair(ns, "p", str(tmp_path))
    assert len(r["errors"]) == 10


def test_multiple_files_and_hunks_drift_hint(tmp_path):
    (tmp_path / "a.txt").write_text("a1\na2\na3\n")
    (tmp_path / "b.txt").write_text("b1\n")
    spec = {
        "a.txt": [_hunk(["a1\n"], ["a1\n", "x\n", "y\n"], start=1),
                  _hunk(["a3\n"], ["A3\n"], start=3, start_old=3)],
        "b.txt": [_hunk(["b1\n"], ["B1\n"], start=1)],
    }
    ns, calls, _ = _ns(tmp_path, spec)
    r = gur.udiff_repair(ns, "p", str(tmp_path))
    assert r["ok"] is True and len(r["files"]) == 2
    assert (tmp_path / "a.txt").read_text() == "a1\nx\ny\na2\nA3\n"
    assert (tmp_path / "b.txt").read_text() == "B1\n"
    # second hunk hint = start_old(3) + drift(2)
    assert calls["fuzzy"][1][3] == 5
    assert calls["fuzzy"][0][3] == 1
    assert calls["fuzzy"][0][2] is False
    assert len(calls["begin"][0][1]) == 2


def test_pure_insertion_hunk_no_fuzzy(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("l1\nl2\n")
    ns, calls, _ = _ns(tmp_path, {"a.txt": [_hunk([], ["new"], start=2)]})
    r = gur.udiff_repair(ns, "p", str(tmp_path))
    assert r["ok"] is True
    assert f.read_text() == "l1\nnew\nl2\n"
    assert calls["fuzzy"] == []


def test_new_file_created(tmp_path):
    ns, _, bak = _ns(tmp_path, {"n.txt": [_hunk([], ["hi\n"], start=1)]})
    r = gur.udiff_repair(ns, "p", str(tmp_path))
    assert r["ok"] is True
    assert (tmp_path / "n.txt").read_text() == "hi\n"
    assert (bak / "udiff_n.txt").read_text() == ""


def test_crlf_preserved(tmp_path):
    f = tmp_path / "c.txt"
    f.write_bytes(b"one\r\ntwo\r\n")
    ns, _, bak = _ns(tmp_path, {"c.txt": [_hunk(["two\n"], ["2\n"], start=2)]})
    r = gur.udiff_repair(ns, "p", str(tmp_path))
    assert r["ok"] is True
    assert f.read_bytes() == b"one\r\n2\r\n"


def test_write_failure_rolls_back(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("one\n")
    ns, calls, _ = _ns(tmp_path, {"a.txt": [_hunk(["one\n"], ["1\n"])]})
    ns._mfe_backup_dir = lambda s: str(tmp_path / "missing_dir")
    r = gur.udiff_repair(ns, "p", str(tmp_path))
    assert r["ok"] is False and r["files"] == []
    assert r["err"].startswith("udiff_repair write failed:")
    assert f.read_text() == "one\n"
    assert calls["end"] == [("CH", False)]


def test_ct_end_none_change_id(tmp_path):
    (tmp_path / "a.txt").write_text("one\n")
    ns, _, _ = _ns(tmp_path, {"a.txt": [_hunk(["one\n"], ["1\n"])]})
    ns._ct_end = lambda ch, ok: None
    r = gur.udiff_repair(ns, "p", str(tmp_path))
    assert r["ok"] is True and r["change_id"] is None


def test_wrapper_forwarding(monkeypatch):
    seen = []

    def fake(harness, patch, repo, apply=True):
        seen.append((harness, patch, repo, apply))
        return {"ok": True}

    monkeypatch.setattr(g, "_udiff_repair_core", fake)
    assert g._udiff_repair("P", "/r") == {"ok": True}
    assert g._udiff_repair("P", "/r", apply=False) == {"ok": True}
    assert g._udiff_repair("P", "/r", False) == {"ok": True}
    assert seen[0][0] is g and seen[0][1:] == ("P", "/r", True)
    assert seen[1][3] is False and seen[2][3] is False
