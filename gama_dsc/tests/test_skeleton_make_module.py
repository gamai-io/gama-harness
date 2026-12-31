"""Offline characterization tests for gama_skeleton_make.skeleton_make and harness wrapper g._skeleton_make."""
import os
import re
import sys
import types

import pytest

import gama_skeleton_make as sm
import gama_harness as g

EXT = (".csv", ".json", ".md", ".txt", ".xlsx", ".docx")


def _ns(logs=None, made=None, ext=EXT):
    ns = types.SimpleNamespace()
    ns._SKEL_EXT = ext
    ns._SKEL_MADE = set() if made is None else made
    ns._re = re
    ns.log = (lambda m: logs.append(m)) if logs is not None else (lambda m: None)
    ns.os = os
    return ns


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.delenv("GAMA_SKELETON", raising=False)


def test_env_disable(monkeypatch, tmp_path):
    p = str(tmp_path / "a.json")
    for v in ("0", "false", "off", "no", " OFF "):
        monkeypatch.setenv("GAMA_SKELETON", v)
        assert sm.skeleton_make(_ns(), "napravi " + p, {"deliverables": [p]}, "s") == []
    assert not os.path.exists(p)


def test_json_created_and_logged(tmp_path):
    p = str(tmp_path / "sub" / "a.json")
    logs, made = [], set()
    r = sm.skeleton_make(_ns(logs, made), "Molim te napravi " + p, {"deliverables": [p]}, "s")
    assert r == [p]
    assert open(p).read() == "{}\n"
    assert made == {p}
    assert logs and logs[0].startswith("SKELETON_V1: napravljeno 1 (a.json)")


def test_read_only_intent_no_files(tmp_path):
    p = str(tmp_path / "a.json")
    assert sm.skeleton_make(_ns(), "procitaj " + p, {"deliverables": [p]}, "s") == []
    assert not os.path.exists(p)


def test_intent_far_from_path_is_ignored(tmp_path):
    p = str(tmp_path / "a.json")
    text = "napravi nesto " + "x" * 300 + " " + p
    assert sm.skeleton_make(_ns(), text, {"deliverables": [p]}, "s") == []


def test_path_not_in_text_uses_whole_text(tmp_path):
    p = str(tmp_path / "a.json")
    assert sm.skeleton_make(_ns(), "please create it", {"deliverables": [p]}, "s") == [p]


def test_existing_file_skipped(tmp_path):
    p = tmp_path / "a.json"
    p.write_text("keep")
    assert sm.skeleton_make(_ns(), "create " + str(p), {"deliverables": [str(p)]}, "s") == []
    assert p.read_text() == "keep"


def test_py_and_unknown_ext_skipped(tmp_path):
    p = str(tmp_path / "a.py")
    q = str(tmp_path / "b.bin")
    assert sm.skeleton_make(_ns(), f"create {p} {q}", {"deliverables": [p, q]}, "s") == []
    assert not os.path.exists(p) and not os.path.exists(q)


def test_md_and_txt_skipped(tmp_path):
    a, b = str(tmp_path / "r.md"), str(tmp_path / "r.txt")
    assert sm.skeleton_make(_ns(), f"create {a} and {b}", {"deliverables": [a, b]}, "s") == []
    assert not os.path.exists(a) and not os.path.exists(b)


def test_csv_header_from_kolone(tmp_path):
    p = str(tmp_path / "o.csv")
    text = f"napravi {p} kolone: id, name, score"
    assert sm.skeleton_make(_ns(), text, {"deliverables": [p]}, "s") == [p]
    assert open(p).read() == "id,name,score\n"


def test_csv_without_columns_skipped(tmp_path):
    p = str(tmp_path / "o.csv")
    assert sm.skeleton_make(_ns(), f"napravi {p}", {"deliverables": [p]}, "s") == []
    assert not os.path.exists(p)


def test_xlsx_with_columns(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    p = str(tmp_path / "o.xlsx")
    assert sm.skeleton_make(_ns(), f"create {p} kolone: a, b, c", {"deliverables": [p]}, "s") == [p]
    ws = openpyxl.load_workbook(p).active
    assert [c.value for c in ws[1]] == ["a", "b", "c"]


def test_xlsx_without_columns(tmp_path):
    pytest.importorskip("openpyxl")
    p = str(tmp_path / "o.xlsx")
    assert sm.skeleton_make(_ns(), f"create {p}", {"deliverables": [p]}, "s") == [p]
    assert os.path.exists(p)


def test_docx_title_heading(tmp_path):
    docx = pytest.importorskip("docx")
    p = str(tmp_path / "o.docx")
    text = f"Moj   naslov\ncreate {p}"
    assert sm.skeleton_make(_ns(), text, {"deliverables": [p]}, "s") == [p]
    d = docx.Document(p)
    assert [x.text for x in d.paragraphs] == ["Moj naslov"]


def test_max_four_deliverables(tmp_path):
    ps = [str(tmp_path / f"f{i}.json") for i in range(6)]
    r = sm.skeleton_make(_ns(), "create " + " create ".join(ps), {"deliverables": ps}, "s")
    assert r == ps[:4]
    assert not os.path.exists(ps[4])


def test_duplicate_deliverable_made_once(tmp_path):
    p = str(tmp_path / "a.json")
    made = set()
    r = sm.skeleton_make(_ns(made=made), "create " + p, {"deliverables": [p, p]}, "s")
    assert r == [p]
    assert made == {p}


def test_skel_made_broken_still_returns(tmp_path):
    p = str(tmp_path / "a.json")
    ns = _ns(made=object())  # no .add -> swallowed
    assert sm.skeleton_make(ns, "create " + p, {"deliverables": [p]}, "s") == [p]


def test_log_error_swallowed(tmp_path):
    p = str(tmp_path / "a.json")
    ns = _ns()
    ns.log = lambda m: 1 / 0
    assert sm.skeleton_make(ns, "create " + p, {"deliverables": [p]}, "s") == [p]


def test_write_error_continues(tmp_path):
    f = tmp_path / "file"
    f.write_text("x")
    bad = str(f / "sub" / "a.json")  # makedirs fails (parent is a file)
    good = str(tmp_path / "b.json")
    r = sm.skeleton_make(_ns(), f"create {bad} {good}", {"deliverables": [bad, good]}, "s")
    assert r == [good]


def test_empty_and_bad_inputs():
    assert sm.skeleton_make(_ns(), "create x.json", {}, "s") == []
    assert sm.skeleton_make(_ns(), None, {"deliverables": None}, "s") == []
    assert sm.skeleton_make(_ns(), "x", None, "s") == []  # AttributeError swallowed


def test_ext_restricted_by_namespace(tmp_path):
    p = str(tmp_path / "a.json")
    assert sm.skeleton_make(_ns(ext=(".csv",)), "create " + p, {"deliverables": [p]}, "s") == []


def test_relative_path_no_dirname(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert sm.skeleton_make(_ns(), "create r.json", {"deliverables": ["r.json"]}, "s") == ["r.json"]
    assert (tmp_path / "r.json").read_text() == "{}\n"


def test_wrapper_forwards(monkeypatch):
    seen = {}

    def fake(h, text, contract, sid):
        seen.update(h=h, a=(text, contract, sid))
        return ["z"]

    monkeypatch.setattr(g, "_skeleton_make_core", fake)
    assert g._skeleton_make("t", {"c": 1}, "sid") == ["z"]
    assert seen["h"] is sys.modules[g.__name__]
    assert seen["a"] == ("t", {"c": 1}, "sid")


def test_live_harness(tmp_path, monkeypatch):
    p = str(tmp_path / "live.json")
    monkeypatch.setattr(g, "_SKEL_MADE", set())
    assert g._skeleton_make("create " + p, {"deliverables": [p]}, "s") == [p]
    assert p in g._SKEL_MADE
    assert open(p).read() == "{}\n"
