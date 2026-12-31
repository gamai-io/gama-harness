"""Offline characterization tests for gama_self_review_code.self_review_code and harness wrapper g._self_review_code."""
import os
import threading
import types

import pytest

import gama_self_review_code as gsr
import gama_harness as g


def make_harness(items=(), t0=0, llm=None, rc_by_path=None, run_raises=False):
    calls = {"llm": [], "run": []}
    rc_by_path = rc_by_path or {}

    def run(cmd, **kw):
        calls["run"].append((cmd, kw))
        if run_raises:
            raise RuntimeError("boom")
        pth = cmd[-1]
        rc, err = rc_by_path.get(pth, (0, ""))
        return types.SimpleNamespace(returncode=rc, stderr=err, stdout="")

    def llm_chat(msgs, timeout=None):
        calls["llm"].append((msgs, timeout))
        if isinstance(llm, Exception):
            raise llm
        return llm if llm is not None else {"message": {"content": "OK"}}

    h = types.SimpleNamespace(
        _CODE_VERIFY_TL=types.SimpleNamespace(t0=t0),
        _EDIT_JOURNAL=types.SimpleNamespace(lock=threading.Lock(), items=list(items)),
        llm_chat=llm_chat,
        os=os,
        subprocess=types.SimpleNamespace(run=run),
        sys=types.SimpleNamespace(executable="/py"),
    )
    h.calls = calls
    return h


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    monkeypatch.delenv("GAMA_SELF_REVIEW_LLM_LINES", raising=False)
    monkeypatch.delenv("GAMA_SELF_REVIEW", raising=False)


def test_empty_journal_shape():
    h = make_harness()
    assert gsr.self_review_code(h, "x") == ([], "", [])


def test_t0_filtering_and_dedup():
    items = [
        {"ts": 1, "path": "old.txt", "before": "a\n", "after": "b\n"},
        {"ts": 10, "path": "new.txt", "before": "a\n", "after": "b\n"},
        {"ts": 11, "path": "new.txt", "before": "b\n", "after": "c\n"},
        {"ts": 12, "path": "", "before": "", "after": "x"},
    ]
    h = make_harness(items, t0=5)
    issues, diff, files = gsr.self_review_code(h, "t", traj=[1])
    assert files == ["new.txt"]
    assert issues == []
    assert "a/new.txt" in diff and "b/new.txt" in diff and "-a" in diff and "+b" in diff
    assert "old.txt" not in diff
    assert h.calls["run"] == [] and h.calls["llm"] == []


def test_py_compile_success_and_failure(tmp_path):
    ok = tmp_path / "ok.py"
    bad = tmp_path / "bad.py"
    ok.write_text("x=1\n")
    bad.write_text("x=\n")
    items = [
        {"ts": 1, "path": str(ok), "before": "", "after": "x=1\n"},
        {"ts": 2, "path": str(bad), "before": "", "after": "x=\n"},
    ]
    h = make_harness(items, rc_by_path={str(bad): (1, "SyntaxError " + "e" * 2000)},
                     llm={"message": {"content": "OK"}})
    issues, diff, files = gsr.self_review_code(h, "t")
    assert files == [str(ok), str(bad)]
    assert len(issues) == 1
    sev, kind, pth, detail = issues[0]
    assert (sev, kind, pth) == ("P0", "syntax", str(bad))
    assert len(detail) == 900 and detail.startswith("e") and detail.endswith("e")
    assert h.calls["run"][0][0] == ["/py", "-m", "py_compile", str(ok)]
    assert h.calls["run"][0][1]["timeout"] == 25
    # issues present -> LLM review invoked, "OK" adds nothing
    assert len(h.calls["llm"]) == 1
    assert h.calls["llm"][0][1] == 30
    assert h.calls["llm"][0][0][1]["content"].startswith("DIFF:\n")
    assert len(issues) == 1


def test_py_missing_file_skips_compile_and_subprocess_error_swallowed(tmp_path):
    items = [{"ts": 1, "path": str(tmp_path / "gone.py"), "before": "", "after": "x"}]
    h = make_harness(items)
    issues, _, files = gsr.self_review_code(h, "t")
    assert issues == [] and len(files) == 1 and h.calls["run"] == []
    f = tmp_path / "e.py"
    f.write_text("x=1\n")
    h2 = make_harness([{"ts": 1, "path": str(f), "before": "", "after": "x=1\n"}], run_raises=True)
    issues, _, files = gsr.self_review_code(h2, "t")
    assert issues == [] and files == [str(f)]


def test_diff_truncated_to_6000():
    items = [{"ts": 1, "path": "big.txt", "before": "", "after": "line\n" * 5000}]
    h = make_harness(items)
    _, diff, _ = gsr.self_review_code(h, "t")
    assert len(diff) == 6000


def test_llm_review_issues_parsing(tmp_path, monkeypatch):
    bad = tmp_path / "b.py"
    bad.write_text("x=\n")
    items = [{"ts": 1, "path": str(bad), "before": "", "after": "x=\n"}]
    content = "intro\n  P0: crash here  \np0: " + "z" * 500 + "\nP1: ignore\nP0: third\nP0: fourth\nP0: fifth\nP0: sixth"
    h = make_harness(items, rc_by_path={str(bad): (1, "err")}, llm={"message": {"content": content}})
    issues, _, _ = gsr.self_review_code(h, "t")
    assert issues[0][1] == "syntax"
    reviews = issues[1:]
    assert all(i[:3] == ("P0", "review", "-") for i in reviews)
    assert reviews[0][3] == "crash here"
    assert len(reviews[1][3]) == 400
    assert len(issues) == 6  # capped


def test_llm_errors_and_empty(tmp_path):
    bad = tmp_path / "b.py"
    bad.write_text("x=\n")
    items = [{"ts": 1, "path": str(bad), "before": "", "after": "x=\n"}]
    rc = {str(bad): (1, "err")}
    for llm in (RuntimeError("down"), {}, {"message": None}, {"message": {"content": ""}}):
        h = make_harness(items, rc_by_path=rc, llm=llm)
        issues, diff, files = gsr.self_review_code(h, "t")
        assert len(issues) == 1 and issues[0][1] == "syntax"
        assert diff and files == [str(bad)]


def test_llm_lines_threshold_and_disable(monkeypatch):
    items = [{"ts": 1, "path": "a.txt", "before": "", "after": "l\n" * 20}]
    h = make_harness(items, llm={"message": {"content": "P0: bad"}})
    gsr.self_review_code(h, "t")
    assert h.calls["llm"] == []  # default 0 -> no LLM without issues
    monkeypatch.setenv("GAMA_SELF_REVIEW_LLM_LINES", "5")
    issues, _, _ = gsr.self_review_code(h, "t")
    assert issues == [("P0", "review", "-", "bad")]
    monkeypatch.setenv("GAMA_SELF_REVIEW", "off")
    h2 = make_harness(items, llm={"message": {"content": "P0: bad"}})
    assert gsr.self_review_code(h2, "t")[0] == []
    assert h2.calls["llm"] == []
    monkeypatch.setenv("GAMA_SELF_REVIEW", "1")
    monkeypatch.setenv("GAMA_SELF_REVIEW_LLM_LINES", "junk")
    h3 = make_harness(items)
    gsr.self_review_code(h3, "t")
    assert h3.calls["llm"] == []


def test_broken_harness_raises_before_try():
    with pytest.raises(AttributeError):
        gsr.self_review_code(types.SimpleNamespace(), "t")


def test_wrapper_default_and_keyword_forwarding(monkeypatch):
    seen = []

    def fake(harness, text, traj=None):
        seen.append((harness, text, traj))
        return ([("P0", "x", "p", "d")], "diff", ["f"])

    monkeypatch.setattr(g, "_self_review_code_core", fake)
    assert g._self_review_code("hello") == ([("P0", "x", "p", "d")], "diff", ["f"])
    assert g._self_review_code("hi", traj=[1, 2]) == ([("P0", "x", "p", "d")], "diff", ["f"])
    assert g._self_review_code("pos", [3]) is not None
    import sys
    assert seen[0] == (sys.modules[g.__name__], "hello", None)
    assert seen[1][1:] == ("hi", [1, 2])
    assert seen[2][1:] == ("pos", [3])


def test_wrapper_live_harness_empty_journal(monkeypatch):
    monkeypatch.setattr(g._EDIT_JOURNAL, "items", [], raising=False)
    assert g._self_review_code("t") == ([], "", [])
