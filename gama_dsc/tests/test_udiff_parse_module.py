"""Offline characterization tests for gama_udiff_parse and its harness wrapper."""
import re
import types

import pytest

import gama_udiff_parse as m
import gama_harness as g


def _ns():
    return types.SimpleNamespace(_re=re)


def parse(patch):
    return m.udiff_parse(_ns(), patch)


SIMPLE = (
    "diff --git a/f.py b/f.py\n"
    "index 111..222 100644\n"
    "--- a/f.py\n"
    "+++ b/f.py\n"
    "@@ -1,3 +1,3 @@\n"
    " keep\n"
    "-old\n"
    "+new\n"
    " tail\n"
)


def test_simple_shape():
    r = parse(SIMPLE)
    assert list(r) == ["f.py"]
    assert len(r["f.py"]) == 1
    h = r["f.py"][0]
    assert h == {
        "header": "@@ -1,3 +1,3 @@",
        "start": 1,
        "start_old": 1,
        "old": ["keep\n", "old\n", "tail\n"],
        "new": ["keep\n", "new\n", "tail\n"],
    }


@pytest.mark.parametrize("bad", [None, "", "   ", "\n\n", 0, [], {}, False])
def test_empty_like_inputs(bad):
    assert parse(bad) == {}


@pytest.mark.parametrize("val", [123, ["a"], b"x"])
def test_non_str_inputs_stringified(val):
    assert parse(val) == {}


def test_non_str_object_with_str_diff():
    class P:
        def __str__(self):
            return SIMPLE

    assert list(parse(P())) == ["f.py"]


def test_no_prefix_path_and_tab_suffix():
    r = parse("--- x\n+++ dir/a.txt\t2024-01-01\n@@ -1 +1 @@\n-a\n+b\n")
    assert list(r) == ["dir/a.txt"]
    assert r["dir/a.txt"][0]["old"] == ["a\n"]
    assert r["dir/a.txt"][0]["new"] == ["b\n"]


def test_a_prefix_stripped_on_plus_header():
    r = parse("+++ a/x.py\n@@ -1 +1 @@\n+z\n")
    assert list(r) == ["x.py"]


def test_dev_null_and_nul_skipped():
    for tgt in ("/dev/null", "nul"):
        assert parse(f"--- a/x\n+++ {tgt}\n@@ -1 +0,0 @@\n-a\n") == {}


def test_new_file_mode_and_default_counts():
    p = ("diff --git a/n b/n\nnew file mode 100644\nindex 0..1\n"
         "--- /dev/null\n+++ b/n\n@@ -0,0 +1,2 @@\n+l1\n+l2\n")
    r = parse(p)
    h = r["n"][0]
    assert h["start"] == 1 and h["start_old"] == 0
    assert h["old"] == [] and h["new"] == ["l1\n", "l2\n"]


def test_hunk_without_counts():
    r = parse("+++ b/f\n@@ -5 +7 @@\n-a\n+b\n")
    h = r["f"][0]
    assert (h["start_old"], h["start"]) == (5, 7)


def test_multiple_hunks_one_file():
    p = ("+++ b/f\n@@ -1,1 +1,1 @@\n-a\n+b\n@@ -10,1 +10,1 @@ def fn():\n-c\n+d\n")
    r = parse(p)
    assert len(r["f"]) == 2
    assert r["f"][1]["start"] == 10
    assert r["f"][1]["header"] == "@@ -10,1 +10,1 @@ def fn():"
    assert r["f"][1]["old"] == ["c\n"]


def test_multiple_files_order():
    p = ("--- a/a\n+++ b/a\n@@ -1 +1 @@\n-1\n+2\n"
         "--- a/b\n+++ b/b\n@@ -1 +1 @@\n-3\n+4\n")
    r = parse(p)
    assert list(r) == ["a", "b"]
    assert r["b"][0]["new"] == ["4\n"]


def test_file_without_hunks_dropped():
    p = "+++ b/empty\n+++ b/real\n@@ -1 +1 @@\n+x\n"
    assert list(parse(p)) == ["real"]


def test_hunk_before_file_header_ignored():
    assert parse("@@ -1 +1 @@\n-a\n+b\n") == {}


def test_body_lines_outside_hunk_ignored():
    assert parse("+++ b/f\n+stray\n-stray\n a\n") == {}


def test_malformed_hunk_header_resets_hunk():
    p = "+++ b/f\n@@ garbage @@\n+lost\n@@ -1 +1 @@\n+ok\n"
    r = parse(p)
    assert len(r["f"]) == 1
    assert r["f"][0]["new"] == ["ok\n"]


def test_malformed_only_yields_empty():
    assert parse("+++ b/f\n@@ nope\n+x\n") == {}


def test_no_newline_marker_skipped():
    p = "+++ b/f\n@@ -1 +1 @@\n-a\n\\ No newline at end of file\n+b\n\\ No newline at end of file\n"
    h = parse(p)["f"][0]
    assert h["old"] == ["a\n"]
    assert h["new"] == ["b\n"]


def test_last_line_without_newline_preserved():
    h = parse("+++ b/f\n@@ -1 +1 @@\n-a\n+b")["f"][0]
    assert h["new"] == ["b"]
    assert h["old"] == ["a\n"]


def test_crlf_lines_keep_raw_ending():
    h = parse("+++ b/f\r\n@@ -1 +1 @@\r\n-a\r\n+b\r\n c\r\n")["f"][0]
    assert h["old"] == ["a\r\n", "c\r\n"]
    assert h["new"] == ["b\r\n", "c\r\n"]


def test_empty_line_in_hunk_ignored():
    h = parse("+++ b/f\n@@ -1,2 +1,2 @@\n a\n\n+b\n")["f"][0]
    assert h["old"] == ["a\n"]
    assert h["new"] == ["a\n", "b\n"]


def test_unicode():
    p = "+++ b/ćšđ/ž.txt\n@@ -1 +1 @@\n-čaša\n+čašа ✓\n"
    r = parse(p)
    assert list(r) == ["ćšđ/ž.txt"]
    assert r["ćšđ/ž.txt"][0]["new"] == ["čašа ✓\n"]


def test_whitespace_context_and_path_strip():
    r = parse("+++ b/f  \n@@ -1 +1 @@\n   indented\n+x\n")
    assert list(r) == ["f"]
    assert r["f"][0]["old"] == ["  indented\n"]


def test_header_truncated_to_120():
    long = "@@ -1 +1 @@ " + "x" * 300
    h = parse("+++ b/f\n" + long + "\n+a\n")["f"][0]
    assert len(h["header"]) == 120


def test_dash_dash_dash_line_in_body_is_skipped():
    # a deleted line starting with "-- " looks like a '--- ' header and is skipped
    h = parse("+++ b/f\n@@ -1,2 +1,1 @@\n--- removed\n-x\n+y\n")["f"][0]
    assert h["old"] == ["x\n"]


def test_metadata_lines_skipped():
    p = ("rename from a\nrename to b\nsimilarity index 90%\ndeleted file mode 100644\n"
         "+++ b/b\n@@ -1 +1 @@\n+x\n")
    assert parse(p)["b"][0]["new"] == ["x\n"]


def test_truncated_patch():
    r = parse("+++ b/f\n@@ -1,3 +1,3 @@\n a\n-b")
    assert r["f"][0]["old"] == ["a\n", "b"]
    assert r["f"][0]["new"] == ["a\n"]


def test_result_types():
    r = parse(SIMPLE)
    assert isinstance(r, dict)
    assert isinstance(r["f.py"], list)
    assert set(r["f.py"][0]) == {"header", "start", "start_old", "old", "new"}


def test_uses_harness_re_from_namespace():
    calls = []

    class FakeRe:
        @staticmethod
        def match(pat, line):
            calls.append(line)
            return None

    r = m.udiff_parse(types.SimpleNamespace(_re=FakeRe), "+++ b/f\n@@ -1 +1 @@\n+x\n")
    assert r == {}
    assert calls == ["@@ -1 +1 @@"]


def test_missing_re_raises():
    with pytest.raises(AttributeError):
        m.udiff_parse(types.SimpleNamespace(), "x")


def test_wrapper_forwards_current_module(monkeypatch):
    seen = {}

    def fake(harness, patch):
        seen["h"] = harness
        seen["p"] = patch
        return {"sentinel": []}

    monkeypatch.setattr(g, "_udiff_parse_core", fake)
    assert g._udiff_parse("PATCH") == {"sentinel": []}
    assert seen["h"] is g
    assert seen["p"] == "PATCH"


def test_wrapper_real_behavior():
    assert g._udiff_parse(SIMPLE) == parse(SIMPLE)
    assert g._udiff_parse(None) == {}
