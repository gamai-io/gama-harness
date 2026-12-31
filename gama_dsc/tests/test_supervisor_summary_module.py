"""Offline characterization tests for gama_supervisor_summary and its wrapper."""
import os
import sys
import types

import pytest

import gama_supervisor_summary as m
import gama_harness as g


def _h(diff="", state=(-1, None, ""), diff_exc=None, state_exc=None):
    calls = {"diff": [], "state": []}

    def _gd(paths):
        calls["diff"].append(list(paths))
        if diff_exc:
            raise diff_exc
        return diff

    def _rl(tr):
        calls["state"].append(tr)
        if state_exc:
            raise state_exc
        return state

    h = types.SimpleNamespace(_gate_git_diff=_gd, _repo_loop_state=_rl, os=os)
    h.calls = calls
    return h


def _w(path, tool="fs_write", ok=True, key="path"):
    return {"tool": tool, "ok": ok, "args": {key: path}}


@pytest.mark.parametrize("text,exp", [
    (None, ""), ("", ""), ({}, ""), ("  a \n b\t c ", "a b c"), ("x" * 900, "x" * 800),
    (123, "123"),
])
def test_issue_variants(text, exp):
    assert m.supervisor_summary(_h(), text, None)[0] == exp


@pytest.mark.parametrize("out", [None, {}, {"trajectory": None}, {"trajectory": []}, ""])
def test_out_variants_no_edits(out):
    h = _h()
    issue, changed, tlast = m.supervisor_summary(h, "t", out)
    assert changed == "fajlovi: - | diff: (nema git diff-a)"
    assert tlast == "(nema test izlaza)"
    assert h.calls["diff"] == []  # no paths -> diff not called


def test_result_is_tuple_of_three():
    r = m.supervisor_summary(_h(), "t", {})
    assert isinstance(r, tuple) and len(r) == 3


def test_diff_counts_and_files():
    diff = ("diff --git a/x b/x\n--- a/x\n+++ b/x\n+one\n+two\n-gone\n ctx\n"
            "diff --git a/y b/y\n+++ b/y\n+z\n")
    h = _h(diff=diff)
    out = {"trajectory": [_w("/r/x.py"), _w("/r/y.py", tool="file_put", key="dst_path")]}
    _, changed, _ = m.supervisor_summary(h, "t", out)
    assert changed == "fajlovi: x.py, y.py | diff: +3/-1, 2 hunk-fajl"
    assert h.calls["diff"] == [["/r/x.py", "/r/y.py"]]


def test_paths_deduped_capped_and_dst_alias():
    tr = [_w("/a/1"), _w("/a/1"), _w("/a/2", key="dst"), _w("/a/3"), _w("/a/4"), _w("/a/5")]
    h = _h(diff="diff --git a b\n+x\n")
    _, changed, _ = m.supervisor_summary(h, "t", {"trajectory": tr})
    assert h.calls["diff"] == [["/a/1", "/a/2", "/a/3", "/a/4"]]
    assert changed.startswith("fajlovi: 1, 1, 2, 3, 4, 5 |")  # edited list not deduped


def test_edited_names_capped_at_eight():
    tr = [_w("/d/f%d" % i) for i in range(10)]
    _, changed, _ = m.supervisor_summary(_h(), "t", {"trajectory": tr})
    assert changed == "fajlovi: f0, f1, f2, f3, f4, f5, f6, f7 | diff: (nema git diff-a)"


def test_skips_nonmutating_failed_nondict_and_empty_path():
    tr = ["junk", None, _w("/a/ok", ok=False), _w("/a/r", tool="fs_read"),
          {"tool": "fs_write", "ok": True, "args": {}}, {"tool": "fs_write", "ok": True},
          {"tool": "fs_write", "ok": True, "args": None}, _w("/a/good", tool="apply_patch")]
    h = _h()
    _, changed, _ = m.supervisor_summary(h, "t", {"trajectory": tr})
    assert changed.startswith("fajlovi: good |")
    assert h.calls["diff"] == [["/a/good"]]


@pytest.mark.parametrize("tool", ["fs_write", "fs_edit", "multi_file_edit", "apply_patch",
                                  "file_put", "write_file"])
def test_all_mutating_tools(tool):
    _, changed, _ = m.supervisor_summary(_h(), "t", {"trajectory": [_w("/q/n", tool=tool)]})
    assert changed.startswith("fajlovi: n |")


def test_diff_error_falls_back():
    h = _h(diff_exc=RuntimeError("boom"))
    _, changed, _ = m.supervisor_summary(h, "t", {"trajectory": [_w("/a/b")]})
    assert changed == "fajlovi: b | diff: (nema git diff-a)"


def test_diff_whitespace_only_treated_empty():
    _, changed, _ = m.supervisor_summary(_h(diff="  \n "), "t", {"trajectory": [_w("/a/b")]})
    assert "(nema git diff-a)" in changed


def test_loop_state_tail_and_rc():
    h = _h(state=(2, 1, "FAILED   test_x\n  assert 1 == 2"))
    _, _, tl = m.supervisor_summary(h, "t", {"trajectory": []})
    assert tl == "rc=1 FAILED test_x assert 1 == 2"
    assert h.calls["state"] == [[]]


def test_loop_state_rc_zero_and_no_tail():
    _, _, tl = m.supervisor_summary(_h(state=(0, 0, "")), "t", {})
    assert tl == "rc=0 (nema test izlaza)"


def test_tail_truncated_to_last_600():
    tail = "a" * 100 + "b" * 600
    _, _, tl = m.supervisor_summary(_h(state=(0, None, tail)), "t", {})
    assert tl == "b" * 600


def test_tail_none_with_rc():
    _, _, tl = m.supervisor_summary(_h(state=(0, 3, None)), "t", {})
    assert tl == "rc=3 (nema test izlaza)"


def test_loop_state_error_falls_back():
    _, _, tl = m.supervisor_summary(_h(state_exc=ValueError("x")), "t", {})
    assert tl == "(nema test izlaza)"


@pytest.mark.parametrize("bad", [None, (1,), 5])
def test_loop_state_malformed_falls_back_or_raises(bad):
    # tuple-unpack failure is inside try -> fallback
    _, _, tl = m.supervisor_summary(_h(state=bad), "t", {})
    assert tl == "(nema test izlaza)"


def test_trajectory_passed_through_to_loop_state():
    tr = [_w("/a/b")]
    h = _h()
    m.supervisor_summary(h, "t", {"trajectory": tr})
    assert h.calls["state"] == [tr]


def test_missing_harness_dependency_raises():
    with pytest.raises(AttributeError):
        m.supervisor_summary(types.SimpleNamespace(os=os), "t", {})


def test_wrapper_forwards_current_module(monkeypatch):
    seen = {}

    def fake(harness, text, out):
        seen["a"] = (harness, text, out)
        return ("i", "c", "t")

    monkeypatch.setattr(g, "_supervisor_summary_core", fake)
    assert g._supervisor_summary("T", {"k": 1}) == ("i", "c", "t")
    assert seen["a"][0] is sys.modules[g.__name__]
    assert seen["a"][1:] == ("T", {"k": 1})


def test_wrapper_live_harness_deps(monkeypatch, tmp_path):
    monkeypatch.setattr(g, "_gate_git_diff", lambda p: "diff --git a b\n+x\n-y\n")
    monkeypatch.setattr(g, "_repo_loop_state", lambda tr: (1, 0, "ok"))
    r = g._supervisor_summary(" hi  there ", {"trajectory": [_w(str(tmp_path / "f.py"))]})
    assert r == ("hi there", "fajlovi: f.py | diff: +1/-1, 1 hunk-fajl", "rc=0 ok")
