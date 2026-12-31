"""Offline characterization tests for gama_issue_localize.issue_localize and harness wrapper g._issue_localize."""
import os
import re
import types

import gama_harness as g
import gama_issue_localize as m

HEADER = "LOKACIJE IZ ISSUEA (deterministicki; provjeri prije izmjene):"


def _ns():
    return types.SimpleNamespace(_re=re, os=os)


def _w(root, rel, content):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return p


def _run(text, proj, **kw):
    return m.issue_localize(_ns(), text, str(proj) if proj is not None else proj, **kw)


# ---- invalid input ----

def test_invalid_proj_returns_empty(tmp_path):
    assert _run("`foo_bar`", None) == ""
    assert _run("`foo_bar`", "") == ""
    assert _run("`foo_bar`", tmp_path / "missing") == ""
    f = _w(tmp_path, "file.txt", "x")
    assert _run("`foo_bar`", f) == ""


def test_empty_or_none_text(tmp_path):
    _w(tmp_path, "a.py", "def foo_bar(): pass\n")
    assert _run("", tmp_path) == ""
    assert _run(None, tmp_path) == ""
    assert _run("no symbols here at all", tmp_path) == ""


def test_exception_in_harness_returns_empty(tmp_path):
    # namespace without _re -> AttributeError outside try is NOT swallowed; broken os inside try is
    class BadOs:
        @staticmethod
        def isdir(p):
            raise RuntimeError("boom")
    ns = types.SimpleNamespace(_re=re, os=BadOs)
    assert m.issue_localize(ns, "`foo_bar`", str(tmp_path)) == ""


# ---- symbol extraction ----

def test_backtick_symbol_def_found(tmp_path):
    _w(tmp_path, "pkg/mod.py", "import x\n\ndef foo_bar(a):\n    return a\n")
    out = _run("Bug in `foo_bar` here", tmp_path)
    assert out == HEADER + "\n- pkg/mod.py:3: def foo_bar(a):  [definicija]"


def test_backtick_with_parens_and_dotted(tmp_path):
    _w(tmp_path, "a.py", "class Widget:\n    pass\n")
    out = _run("see `Widget.run()` and `Widget`", tmp_path)
    # dotted "Widget.run" is its own symbol (no def); "Widget" matches the class
    assert "a.py:1: class Widget:  [definicija]" in out


def test_call_syntax_in_plain_text(tmp_path):
    _w(tmp_path, "a.py", "def compute_total():\n    return 1\n")
    out = _run("calling compute_total() crashes", tmp_path)
    assert "a.py:1: def compute_total():  [definicija]" in out


def test_stopwords_and_short_names_ignored(tmp_path):
    _w(tmp_path, "a.py", "def self():\n    pass\ndef ab():\n    pass\n")
    assert _run("`self` `ab` `Result` `print()` print()", tmp_path) == ""


def test_uppercase_call_not_matched_by_call_regex(tmp_path):
    _w(tmp_path, "a.py", "def Foo():\n    pass\n")
    assert _run("Foo() fails", tmp_path) == ""


def test_symbols_capped_at_six(tmp_path):
    names = ["sym_%d" % i for i in range(8)]
    _w(tmp_path, "a.py", "".join("def %s():\n    pass\n" % n for n in names))
    out = _run(" ".join("`%s`" % n for n in names), tmp_path)
    assert "sym_5" in out
    assert "sym_6" not in out and "sym_7" not in out


def test_duplicate_symbols_deduped(tmp_path):
    _w(tmp_path, "a.py", "def foo_bar():\n    pass\n")
    out = _run("`foo_bar` `foo_bar` foo_bar()", tmp_path)
    assert out.count("[definicija]") == 1


# ---- definition discovery ----

def test_class_async_def_and_assignment(tmp_path):
    _w(tmp_path, "a.py", "class Klass(Base):\n    pass\n")
    _w(tmp_path, "b.py", "async def fetch_it():\n    pass\n")
    _w(tmp_path, "c.py", "SETTING_X = 5\n")
    out = _run("`Klass` `fetch_it` `SETTING_X`", tmp_path)
    assert "a.py:1: class Klass(Base):  [definicija]" in out
    assert "b.py:1: async def fetch_it():  [definicija]" in out
    assert "c.py:1: SETTING_X = 5  [definicija]" in out


def test_indented_method_def_found(tmp_path):
    _w(tmp_path, "a.py", "class A:\n    def method_one(self):\n        pass\n")
    out = _run("`method_one`", tmp_path)
    assert "a.py:2: def method_one(self):  [definicija]" in out


def test_prefix_name_not_matched(tmp_path):
    _w(tmp_path, "a.py", "def foo_bar_baz():\n    pass\n")
    assert _run("`foo_bar`", tmp_path) == ""


def test_only_first_def_per_file_and_two_files_max(tmp_path):
    _w(tmp_path, "a.py", "def foo_bar():\n    pass\ndef foo_bar():\n    pass\n")
    _w(tmp_path, "b.py", "def foo_bar():\n    pass\n")
    _w(tmp_path, "c.py", "def foo_bar():\n    pass\n")
    out = _run("`foo_bar`", tmp_path)
    assert out.count("[definicija]") == 2
    assert "a.py:3" not in out


def test_long_def_line_truncated_to_120(tmp_path):
    line = "def foo_bar(" + "a" * 300 + "):"
    _w(tmp_path, "a.py", line + "\n")
    out = _run("`foo_bar`", tmp_path)
    assert "a.py:1: " + line[:120] + "  [definicija]" in out
    assert line[:121] not in out


# ---- test mentions ----

def test_test_mentions_listed(tmp_path):
    _w(tmp_path, "src/a.py", "def foo_bar():\n    pass\n")
    _w(tmp_path, "tests/test_a.py", "from a import foo_bar\n")
    out = _run("`foo_bar`", tmp_path)
    lines = out.split("\n")
    assert lines[0] == HEADER
    assert "- src/a.py:1: def foo_bar():  [definicija]" in lines
    assert "- foo_bar  [spominje se u testovima: tests/test_a.py]" in lines


def test_test_mentions_only_no_def(tmp_path):
    _w(tmp_path, "test_x.py", "foo_bar()\n")
    out = _run("`foo_bar`", tmp_path)
    assert out == HEADER + "\n- foo_bar  [spominje se u testovima: test_x.py]"


def test_test_mentions_capped_at_two(tmp_path):
    for i in range(4):
        _w(tmp_path, "tests/test_%d.py" % i, "foo_bar\n")
    out = _run("`foo_bar`", tmp_path)
    line = [ln for ln in out.split("\n") if "spominje" in ln][0]
    assert line.count("tests/test_") == 2


def test_non_test_file_mention_ignored(tmp_path):
    _w(tmp_path, "lib.py", "x = foo_bar\n")
    assert _run("`foo_bar`", tmp_path) == ""


# ---- filters ----

def test_non_py_files_ignored(tmp_path):
    _w(tmp_path, "a.txt", "def foo_bar():\n")
    _w(tmp_path, "b.pyi", "def foo_bar(): ...\n")
    assert _run("`foo_bar`", tmp_path) == ""


def test_excluded_dirs_skipped(tmp_path):
    for d in (".git", "node_modules", "__pycache__", ".tox", ".venv", "venv", "build", "dist", "docs", ".mypy_cache"):
        _w(tmp_path, d + "/a.py", "def foo_bar():\n    pass\n")
    assert _run("`foo_bar`", tmp_path) == ""


def test_large_file_skipped(tmp_path):
    _w(tmp_path, "big.py", "def foo_bar():\n    pass\n" + "#" * 500001)
    assert _run("`foo_bar`", tmp_path) == ""


def test_unreadable_file_skipped(tmp_path, monkeypatch):
    _w(tmp_path, "bad.py", "def foo_bar():\n    pass\n")
    _w(tmp_path, "good.py", "def foo_bar():\n    pass\n")
    real_open = open

    def fake_open(path, *a, **k):
        if str(path).endswith("bad.py"):
            raise OSError("denied")
        return real_open(path, *a, **k)

    monkeypatch.setattr("builtins.open", fake_open)
    out = _run("`foo_bar`", tmp_path)
    assert "good.py:1" in out and "bad.py" not in out


def test_invalid_utf8_replaced_not_fatal(tmp_path):
    (tmp_path / "a.py").write_bytes(b"# \xff\xfe\ndef foo_bar():\n    pass\n")
    out = _run("`foo_bar`", tmp_path)
    assert "a.py:2: def foo_bar():" in out


# ---- limit / max_chars ----

def test_max_chars_truncates(tmp_path):
    _w(tmp_path, "a.py", "def foo_bar():\n    pass\n")
    full = _run("`foo_bar`", tmp_path)
    out = _run("`foo_bar`", tmp_path, max_chars=30)
    assert out == full[:30]
    assert len(out) == 30


def test_max_chars_zero_gives_empty(tmp_path):
    _w(tmp_path, "a.py", "def foo_bar():\n    pass\n")
    assert _run("`foo_bar`", tmp_path, max_chars=0) == ""


def test_limit_param_is_ignored(tmp_path):
    _w(tmp_path, "a.py", "def foo_bar():\n    pass\n")
    assert _run("`foo_bar`", tmp_path, limit=1) == _run("`foo_bar`", tmp_path, limit=99)


def test_order_follows_symbol_order_in_issue(tmp_path):
    _w(tmp_path, "a.py", "def alpha_fn():\n    pass\n")
    _w(tmp_path, "b.py", "def beta_fn():\n    pass\n")
    out = _run("`beta_fn` then `alpha_fn`", tmp_path)
    assert out.index("beta_fn") < out.index("alpha_fn")
    out2 = _run("`alpha_fn` then `beta_fn`", tmp_path)
    assert out2.index("alpha_fn") < out2.index("beta_fn")


def test_no_result_returns_empty_string(tmp_path):
    _w(tmp_path, "a.py", "def other():\n    pass\n")
    assert _run("`foo_bar`", tmp_path) == ""


# ---- wrapper ----

def test_wrapper_default_forwarding(monkeypatch):
    calls = []

    def fake(h, text, proj, limit=None, max_chars=None):
        calls.append((h, text, proj, limit, max_chars))
        return "R"

    monkeypatch.setattr(g, "_issue_localize_core", fake)
    assert g._issue_localize("t", "/p") == "R"
    h, text, proj, limit, mc = calls[0]
    assert h is g and text == "t" and proj == "/p" and limit == 10 and mc == 2200


def test_wrapper_keyword_forwarding(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "_issue_localize_core",
                        lambda h, t, p, limit=None, max_chars=None: calls.append((limit, max_chars)) or "X")
    assert g._issue_localize("t", "/p", limit=3, max_chars=50) == "X"
    assert calls == [(3, 50)]


def test_wrapper_live_end_to_end(tmp_path):
    _w(tmp_path, "a.py", "def foo_bar():\n    pass\n")
    assert g._issue_localize("`foo_bar`", str(tmp_path)) == HEADER + "\n- a.py:1: def foo_bar():  [definicija]"
    assert g._issue_localize("`foo_bar`", str(tmp_path / "nope")) == ""
