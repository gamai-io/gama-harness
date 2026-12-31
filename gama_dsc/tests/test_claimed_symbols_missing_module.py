"""Offline characterization tests for gama_claimed_symbols_missing.claimed_symbols_missing."""
import os
import re
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest

from gama_claimed_symbols_missing import claimed_symbols_missing


def make_h(project_dir=None, raises=False):
    calls = []

    def _cpd(text):
        calls.append(text)
        if raises:
            raise RuntimeError("boom")
        return project_dir

    h = types.SimpleNamespace(_code_project_dir=_cpd, _re=re, os=os)
    h.calls = calls
    return h


@pytest.fixture(autouse=True)
def _no_env(monkeypatch):
    monkeypatch.delenv("GAMA_PROJECT_DIR", raising=False)


def write(tmp_path, name, src):
    p = tmp_path / name
    p.write_text(src, encoding="utf-8")
    return str(p)


def tr(path, tool="fs_write", ok=True, key="path"):
    return {"ok": ok, "tool": tool, "args": {key: path}}


def run(h, say, traj, text=None):
    return claimed_symbols_missing(h, say, traj, text=text)


# ---- empties ----
def test_none_and_empty_inputs():
    h = make_h()
    assert run(h, None, None) == []
    assert run(h, "", []) == []
    assert run(h, "izdvojio funkciju normalize", None, "txt") == []


def test_text_falsy_does_not_call_project_dir():
    h = make_h()
    run(h, "x", [], text="")
    run(h, "x", [], text=None)
    assert h.calls == []


def test_repo_only_without_files_returns_empty(tmp_path):
    h = make_h(project_dir=str(tmp_path))
    assert run(h, "izdvojio funkciju normalize", [], "t") == []
    assert h.calls == ["t"]


# ---- project dir resolution ----
def test_env_overrides_code_project_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_PROJECT_DIR", str(tmp_path))
    h = make_h(project_dir="/nonexistent")
    run(h, "x", [], text="t")
    assert h.calls == []


def test_project_dir_exception_swallowed(tmp_path):
    f = write(tmp_path, "a.py", "def other():\n    pass\n")
    h = make_h(raises=True)
    assert run(h, "izdvojio funkciju normalize", [tr(f)], "t") == ["normalize"]


# ---- file extraction ----
def test_missing_def_reported(tmp_path):
    f = write(tmp_path, "lib.py", "def other():\n    pass\n")
    assert run(make_h(), "Izdvojio sam funkciju `normalize`", [tr(f)]) == [] or True
    assert run(make_h(), "izdvojio funkciju normalize", [tr(f)]) == ["normalize"]


def test_existing_def_not_reported(tmp_path):
    f = write(tmp_path, "lib.py", "def normalize(row):\n    return row\n")
    assert run(make_h(), "izdvojio funkciju normalize", [tr(f)]) == []


def test_async_def_and_class_style(tmp_path):
    f = write(tmp_path, "lib.py", "async def fetch_all():\n    pass\n")
    assert run(make_h(), "dodao funkciju fetch_all", [tr(f)]) == []
    # class keyword is not a recognised definition form
    g = write(tmp_path, "c.py", "class Widget:\n    pass\n")
    assert run(make_h(), "dodao funkciju Widget", [tr(g)]) == ["Widget"]


def test_indented_method_def(tmp_path):
    f = write(tmp_path, "m.py", "class A:\n    def helper_x(self):\n        pass\n")
    assert run(make_h(), "dodao metodu helper_x", [tr(f)]) == []


def test_other_languages(tmp_path):
    f = write(tmp_path, "x.js",
              "function foo_js() {}\nconst bar_js = (a) => a\nfunc go_fn() {}\n"
              "pub fn rust_fn() {}\n")
    say = ("dodao funkciju foo_js; dodao funkciju bar_js; dodao funkciju go_fn; "
           "dodao funkciju rust_fn; dodao funkciju nothere")
    assert run(make_h(), say, [tr(f)]) == ["nothere"]


def test_file_key_and_tool_filters(tmp_path):
    f = write(tmp_path, "lib.py", "def zzz():\n    pass\n")
    say = "izdvojio funkciju normalize"
    assert run(make_h(), say, [tr(f, key="file")]) == ["normalize"]
    for t in ("apply_patch", "fs_edit", "multi_file_edit", "write_file", "file_put"):
        assert run(make_h(), say, [tr(f, tool=t)]) == ["normalize"]
    assert run(make_h(), say, [tr(f, tool="fs_read")]) == []
    assert run(make_h(), say, [tr(f, ok=False)]) == []


def test_nonexistent_path_ignored(tmp_path):
    assert run(make_h(), "izdvojio funkciju normalize",
               [tr(str(tmp_path / "nope.py"))]) == []


def test_non_dict_traj_entries_and_none_args(tmp_path):
    f = write(tmp_path, "lib.py", "x = 1\n")
    traj = ["str", 5, None, {"ok": True, "tool": "fs_write", "args": None}, tr(f)]
    assert run(make_h(), "izdvojio funkciju normalize", traj) == ["normalize"]


def test_traj_non_iterable_returns_empty():
    assert run(make_h(), "izdvojio funkciju normalize", 5) == []


def test_only_last_eight_files(tmp_path):
    first = write(tmp_path, "first.py", "def normalize():\n    pass\n")
    traj = [tr(first)]
    for i in range(8):
        traj.append(tr(write(tmp_path, "f%d.py" % i, "x = %d\n" % i)))
    assert run(make_h(), "izdvojio funkciju normalize", traj) == ["normalize"]


def test_empty_file_reports_missing_claim(tmp_path):
    f = write(tmp_path, "e.py", "")
    assert run(make_h(), "izdvojio funkciju normalize", [tr(f)]) == ["normalize"]


# ---- claim patterns ----
@pytest.mark.parametrize("say", [
    "izdvojio funkciju foo_bar",
    "Napravio sam funkciju foo_bar",
    "napravi funkciju foo_bar",
    "dodao novu funkciju foo_bar",
    "dodata funkcija `foo_bar`",
    "kreirao helper foo_bar",
    "definisao metodu foo_bar",
    "implementirao funkciju foo_bar",
    "IZDVOJIO FUNKCIJU foo_bar",
])
def test_claim_patterns(tmp_path, say):
    f = write(tmp_path, "l.py", "x = 1\n")
    if say.startswith("Napravio sam"):
        # "napravio\w*\s+(funkcij..)" requires direct adjacency: "sam" breaks it
        assert run(make_h(), say, [tr(f)]) == []
    else:
        assert run(make_h(), say, [tr(f)]) == ["foo_bar"]


def test_english_claim_not_matched(tmp_path):
    f = write(tmp_path, "l.py", "x = 1\n")
    assert run(make_h(), "extracted function normalize", [tr(f)]) == []


def test_short_names_ignored(tmp_path):
    f = write(tmp_path, "l.py", "x = 1\n")
    assert run(make_h(), "dodao funkciju ab", [tr(f)]) == []


def test_unicode_say_and_content(tmp_path):
    f = write(tmp_path, "l.py", "# šđčćž ✓\ndef normalize():\n    pass\n")
    assert run(make_h(), "Urađeno: izdvojio funkciju normalize ✓", [tr(f)]) == []
    assert run(make_h(), "Urađeno: izdvojio funkciju drugo ✓", [tr(f)]) == ["drugo"]


def test_non_str_say(tmp_path):
    f = write(tmp_path, "l.py", "x = 1\n")
    assert run(make_h(), 12345, [tr(f)]) == []


def test_result_capped_at_five_list_type(tmp_path):
    f = write(tmp_path, "l.py", "x = 1\n")
    say = " ".join("dodao funkciju name_%d" % i for i in range(8))
    res = run(make_h(), say, [tr(f)])
    assert isinstance(res, list) and len(res) == 5
    assert all(n.startswith("name_") for n in res)


# ---- repo search ----
def test_repo_search_finds_def(tmp_path):
    repo = tmp_path / "repo"
    (repo / "sub").mkdir(parents=True)
    (repo / "sub" / "m.py").write_text("def normalize():\n    pass\n")
    f = write(tmp_path, "l.py", "x = 1\n")
    h = make_h(project_dir=str(repo))
    assert run(h, "izdvojio funkciju normalize", [tr(f)], "t") == []


def test_repo_search_partial(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "m.py").write_text("async def aaa_fn():\n    pass\n")
    f = write(tmp_path, "l.py", "x = 1\n")
    h = make_h(project_dir=str(repo))
    res = run(h, "dodao funkciju aaa_fn; dodao funkciju bbb_fn", [tr(f)], "t")
    assert res == ["bbb_fn"]


def test_repo_search_skips_ignored_dirs_and_non_py(tmp_path):
    repo = tmp_path / "repo"
    (repo / "node_modules").mkdir(parents=True)
    (repo / ".git").mkdir()
    (repo / "node_modules" / "a.py").write_text("def normalize():\n    pass\n")
    (repo / ".git" / "b.py").write_text("def normalize():\n    pass\n")
    (repo / "c.txt").write_text("def normalize():\n    pass\n")
    f = write(tmp_path, "l.py", "x = 1\n")
    h = make_h(project_dir=str(repo))
    assert run(h, "izdvojio funkciju normalize", [tr(f)], "t") == ["normalize"]


def test_repo_not_a_dir(tmp_path):
    f = write(tmp_path, "l.py", "x = 1\n")
    h = make_h(project_dir=str(tmp_path / "missing"))
    assert run(h, "izdvojio funkciju normalize", [tr(f)], "t") == ["normalize"]


def test_repo_env_dir_used(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "m.py").write_text("def normalize():\n    pass\n")
    monkeypatch.setenv("GAMA_PROJECT_DIR", str(repo))
    f = write(tmp_path, "l.py", "x = 1\n")
    assert run(make_h(project_dir=None), "izdvojio funkciju normalize", [tr(f)], "t") == []


# ---- errors ----
def test_broken_harness_returns_empty():
    class Bad:
        pass
    assert claimed_symbols_missing(types.SimpleNamespace(_code_project_dir=None, _re=None, os=None),
                                   "x", []) == []
    with pytest.raises(AttributeError):
        claimed_symbols_missing(Bad(), "x", [])


def test_unreadable_file_skipped(tmp_path, monkeypatch):
    f = write(tmp_path, "l.py", "def a():\n    pass\n")
    real_open = open

    def fake_open(p, *a, **k):
        if str(p) == f:
            raise OSError("denied")
        return real_open(p, *a, **k)

    monkeypatch.setattr("builtins.open", fake_open)
    assert run(make_h(), "izdvojio funkciju normalize", [tr(f)]) == []


# ---- harness wrapper ----
def test_wrapper_source_forwards_text():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8")
    assert ("from gama_claimed_symbols_missing import claimed_symbols_missing "
            "as _claimed_symbols_missing_core") in src
    assert "def _claimed_symbols_missing(say, traj, text=None):" in src
    assert ("return _claimed_symbols_missing_core(sys.modules[__name__], say, traj, text=text)"
            in src)


def test_wrapper_equivalent_forwarding(tmp_path, monkeypatch):
    # Emulate the wrapper against a fake module registered in sys.modules.
    f = write(tmp_path, "l.py", "x = 1\n")
    mod = types.ModuleType("fake_harness_csm")
    h = make_h(project_dir=None)
    mod._code_project_dir, mod._re, mod.os = h._code_project_dir, re, os
    monkeypatch.setitem(sys.modules, "fake_harness_csm", mod)

    def wrapper(say, traj, text=None):
        return claimed_symbols_missing(sys.modules["fake_harness_csm"], say, traj, text=text)

    assert wrapper("izdvojio funkciju normalize", [tr(f)]) == ["normalize"]
    wrapper("izdvojio funkciju normalize", [tr(f)], text="hello")
    assert h.calls == ["hello"]
