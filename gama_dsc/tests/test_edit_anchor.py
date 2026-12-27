# -*- coding: utf-8 -*-
import copy
import os
import stat

import gama_edit_anchor as ea

T = "alpha\nbeta\ngamma\n"


def A(text, n):
    return ea.line_anchors(text)[n - 1]["hash"]


def test_hash_stable_and_whitespace_significant():
    h = ea.hash_line("x = 1")
    assert len(h) == 16 and all(c in "0123456789abcdef" for c in h)
    assert ea.hash_line("x = 1\r\n") == h
    assert ea.hash_line("  x = 1") != h


def test_line_anchor_replace():
    r = ea.apply_anchored_patch(T, [{"line": 2, "hash": A(T, 2), "replace_with": "BETA"}])
    assert r["ok"] and r["code"] == "ok" and r["text"] == "alpha\nBETA\ngamma\n"
    assert r["applied"] == 1 and r["removed"] == 1
    assert ea.verify_anchor(T, 1, A(T, 1)) and not ea.verify_anchor(T, 1, "0" * 16)


def test_hash_mismatch_after_change():
    h = A(T, 2)
    changed = T.replace("beta", "beta2")
    r = ea.apply_anchored_patch(changed, [{"line": 2, "hash": h, "replace_with": "x"}])
    assert not r["ok"] and r["code"] == "hash_mismatch" and r["text"] == changed


def test_duplicate_hash_ambiguous():
    t = "a\nsame\nb\nsame\n"
    h = ea.hash_line("same")
    r = ea.apply_anchored_patch(t, [{"line": 2, "hash": h, "replace_with": "X"}])
    assert r["code"] == "ambiguous" and not r["ok"]
    rl = ea.resolve_lines(t, [{"line": 4, "hash": h}], context=1)
    assert rl["ok"] and rl["lines"][0]["line"] == 4
    assert ea.resolve_lines(t, [{"line": 3, "hash": h}], context=1)["code"] == "ambiguous"
    assert ea.resolve_lines(t, [1, 3])["lines"][1]["text"] == "b"


def test_range_with_hashes_and_delete():
    t = "a\nb\nc\nd\n"
    op = {"start": 2, "end": 3, "start_hash": A(t, 2), "end_hash": A(t, 3), "replacement": "X\nY\nZ"}
    r = ea.apply_anchored_patch(t, [op])
    assert r["text"] == "a\nX\nY\nZ\nd\n" and r["removed"] == 2
    op["replacement"] = None
    assert ea.apply_anchored_patch(t, [op])["text"] == "a\nd\n"
    bad = dict(op, end_hash="0" * 16)
    assert ea.apply_anchored_patch(t, [bad])["code"] == "hash_mismatch"
    rev = dict(op, start=3, end=2, start_hash=A(t, 3), end_hash=A(t, 2))
    assert ea.apply_anchored_patch(t, [rev])["code"] == "invalid"


def test_invalid_and_no_mutation():
    ops = [{"line": 1, "hash": A(T, 1), "replace_with": "Q"}]
    snap = copy.deepcopy(ops)
    ea.apply_anchored_patch(T, ops)
    assert ops == snap
    assert ea.apply_anchored_patch(T, [{"foo": 1}])["code"] == "invalid"
    ov = [{"line": 1, "hash": A(T, 1), "replace_with": "a"},
          {"start": 1, "end": 2, "start_hash": A(T, 1), "end_hash": A(T, 2), "replacement": "b"}]
    assert ea.apply_anchored_patch(T, ov)["code"] == "invalid"


def test_crlf_and_no_trailing_newline():
    t = "a\r\nb\r\nc"
    r = ea.apply_anchored_patch(t, [{"line": 2, "hash": A(t, 2), "replace_with": "B1\nB2"}])
    assert r["text"] == "a\r\nB1\r\nB2\r\nc"
    assert A(t, 1) == ea.hash_line("a")


def test_dry_run_and_write_atomic(tmp_path):
    p = tmp_path / "f.txt"
    p.write_bytes(b"one\ntwo\n")
    os.chmod(p, 0o600)
    ops = [{"line": 2, "hash": ea.hash_line("two"), "replace_with": "TWO"}]
    r = ea.write_anchored(str(p), ops, dry_run=True)
    assert r["ok"] and not r["wrote"] and p.read_bytes() == b"one\ntwo\n"
    bad = [{"line": 2, "hash": "0" * 16, "replace_with": "x"}]
    assert not ea.write_anchored(str(p), bad)["ok"] and p.read_bytes() == b"one\ntwo\n"
    r = ea.write_anchored(str(p), ops)
    assert r["ok"] and r["wrote"] and p.read_bytes() == b"one\nTWO\n"
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600
    assert os.listdir(tmp_path) == ["f.txt"]
    assert not ea.write_anchored(str(tmp_path / "missing"), ops)["ok"]
