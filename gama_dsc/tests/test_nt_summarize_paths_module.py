"""Offline characterization tests for gama_nt_summarize_paths.nt_summarize_paths and harness wrapper."""
import os
import types

import pytest

import gama_nt_summarize_paths as m
import gama_harness as g

OK_SHAPE = "root not allowed or does not exist"


def _make(root, llm_fn=None, calls=None):
    root = os.path.realpath(str(root))

    def in_roots(p):
        rp = os.path.realpath(str(p))
        return rp if (rp == root or rp.startswith(root + os.sep)) else None

    def llm(prompt, timeout=0, max_tokens=0):
        if calls is not None:
            calls.append({"prompt": prompt, "timeout": timeout, "max_tokens": max_tokens})
        if llm_fn:
            return llm_fn(prompt)
        return {"ok": True, "text": "SUM", "model": "mm", "ms": 5}

    return types.SimpleNamespace(_NT_ROOTS=[root], _nt_in_roots=in_roots, _nt_llm=llm, os=os)


def _w(path, text):
    path.write_text(text)
    return str(path)


@pytest.mark.parametrize("a", [{}, {"paths": None}, {"paths": []}, {"paths": {}}, {"paths": 5}])
def test_args_missing_none_empty_dict(a):
    r = m.nt_summarize_paths(_make("/tmp"), a)
    assert r == {"ok": False, "err": "paths: path list is required"}


def test_empty_string_path_is_list_but_denied(tmp_path):
    r = m.nt_summarize_paths(_make(tmp_path), {"paths": ""})
    assert r["ok"] is False and r["code"] == 403
    assert r["skipped"] == [{"path": "", "err": OK_SHAPE}]


def test_string_and_path_key_success(tmp_path):
    f = _w(tmp_path / "a.txt", "hello")
    calls = []
    h = _make(tmp_path, calls=calls)
    for a in ({"paths": f}, {"path": f}, {"paths": [f]}):
        r = m.nt_summarize_paths(h, a)
        assert r["ok"] is True
        assert r["summary"] == "SUM" and r["model"] == "mm" and r["ms"] == 5
        assert r["chars_used"] == 5 and r["skipped"] == []
        assert r["files"] == [{"path": os.path.realpath(f), "chars": 5, "sent": 5, "truncated": False}]
    assert len(calls) == 3
    assert "### " + os.path.realpath(f) + "\nhello" in calls[0]["prompt"]
    assert "Sazmi sadrzaj" in calls[0]["prompt"]
    assert calls[0]["timeout"] == 60.0 and calls[0]["max_tokens"] == 1000


def test_paths_takes_precedence_over_path(tmp_path):
    a = _w(tmp_path / "a.txt", "A")
    b = _w(tmp_path / "b.txt", "B")
    r = m.nt_summarize_paths(_make(tmp_path), {"paths": [a], "path": b})
    assert [x["path"] for x in r["files"]] == [os.path.realpath(a)]


def test_path_normalization_dotdot_and_symlink(tmp_path):
    (tmp_path / "sub").mkdir()
    f = tmp_path / "a.txt"
    f.write_text("x")
    link = tmp_path / "ln.txt"
    link.symlink_to(f)
    r = m.nt_summarize_paths(_make(tmp_path), {"paths": [str(tmp_path / "sub" / ".." / "a.txt"), str(link)]})
    assert r["ok"] and len(r["files"]) == 2
    assert all(x["path"] == os.path.realpath(str(f)) for x in r["files"])


def test_denied_missing_dir_all_skipped(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    outside = _w(tmp_path / "out.txt", "zz")
    (root / "d").mkdir()
    calls = []
    paths = [outside, str(root / "nope.txt"), str(root / "d")]
    r = m.nt_summarize_paths(_make(root, calls=calls), {"paths": paths})
    assert r["ok"] is False and r["code"] == 403
    assert [s["path"] for s in r["skipped"]] == paths
    assert all(s["err"] == OK_SHAPE for s in r["skipped"])
    assert r["err"] == "no file was read (allowed roots: %s)" % os.path.realpath(str(root))
    assert calls == []


def test_mixed_allowed_and_denied(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    ok = _w(root / "ok.txt", "data")
    r = m.nt_summarize_paths(_make(root), {"paths": [ok, str(tmp_path / "x")]})
    assert r["ok"] and len(r["files"]) == 1 and len(r["skipped"]) == 1


def test_unreadable_file_skipped(tmp_path, monkeypatch):
    f = _w(tmp_path / "a.txt", "x")
    real_open = open
    target = os.path.realpath(f)

    def bad_open(p, *a, **k):
        if str(p) == target:
            raise PermissionError("denied " + "y" * 300)
        return real_open(p, *a, **k)

    monkeypatch.setattr("builtins.open", bad_open)
    r = m.nt_summarize_paths(_make(tmp_path), {"paths": [f]})
    assert r["ok"] is False and r["code"] == 403
    assert r["skipped"][0]["path"] == target
    assert r["skipped"][0]["err"].startswith("denied")
    assert len(r["skipped"][0]["err"]) == 120


def test_truncation_default_and_max_chars_clamp(tmp_path):
    f = _w(tmp_path / "big.txt", "a" * 50000)
    h = _make(tmp_path)
    r = m.nt_summarize_paths(h, {"paths": [f]})
    assert r["files"][0] == {"path": os.path.realpath(f), "chars": 50000, "sent": 12000, "truncated": True}
    assert r["chars_used"] == 12000
    assert m.nt_summarize_paths(h, {"paths": [f], "max_chars": 10})["files"][0]["sent"] == 500
    assert m.nt_summarize_paths(h, {"paths": [f], "max_chars": 10 ** 9})["files"][0]["sent"] == 40000
    assert m.nt_summarize_paths(h, {"paths": [f], "max_chars": "bad"})["files"][0]["sent"] == 12000


def test_read_cap_400000(tmp_path):
    f = _w(tmp_path / "huge.txt", "b" * 450000)
    r = m.nt_summarize_paths(_make(tmp_path), {"paths": [f], "max_chars": 40000})
    assert r["files"][0]["chars"] == 400000 and r["files"][0]["sent"] == 40000


def test_budget_exhausted_between_files(tmp_path):
    a = _w(tmp_path / "a.txt", "a" * 450)
    b = _w(tmp_path / "b.txt", "b" * 100)
    c = _w(tmp_path / "c.txt", "c" * 100)
    r = m.nt_summarize_paths(_make(tmp_path), {"paths": [a, b, c], "max_chars": 500})
    assert r["ok"] is True
    assert [x["sent"] for x in r["files"]] == [450]
    assert [s["err"] for s in r["skipped"]] == ["max_chars budget exhausted"] * 2
    assert r["chars_used"] == 450


def test_second_file_partially_truncated(tmp_path):
    a = _w(tmp_path / "a.txt", "a" * 300)
    b = _w(tmp_path / "b.txt", "b" * 400)
    r = m.nt_summarize_paths(_make(tmp_path), {"paths": [a, b], "max_chars": 500})
    assert r["files"][1]["sent"] == 200 and r["files"][1]["truncated"] is True


def test_max_20_paths(tmp_path):
    fs = [_w(tmp_path / ("f%d.txt" % i), "x") for i in range(25)]
    r = m.nt_summarize_paths(_make(tmp_path), {"paths": fs})
    assert len(r["files"]) == 20


def test_invalid_utf8_replaced(tmp_path):
    f = tmp_path / "bin.txt"
    f.write_bytes(b"ab\xff\xfecd")
    r = m.nt_summarize_paths(_make(tmp_path), {"paths": [str(f)]})
    assert r["files"][0]["chars"] == 6


def test_question_and_timeout(tmp_path):
    f = _w(tmp_path / "a.txt", "x")
    calls = []
    h = _make(tmp_path, calls=calls)
    m.nt_summarize_paths(h, {"paths": [f], "question": "  Q?  ", "timeout": 5})
    m.nt_summarize_paths(h, {"paths": [f], "timeout": 1000})
    m.nt_summarize_paths(h, {"paths": [f], "timeout": "zz"})
    m.nt_summarize_paths(h, {"paths": [f], "question": ""})
    assert "Pitanje/fokus: Q?\n" in calls[0]["prompt"]
    assert [c["timeout"] for c in calls] == [10.0, 100.0, 60.0, 60.0]
    assert "Sazmi sadrzaj" in calls[3]["prompt"]


def test_llm_failure(tmp_path):
    f = _w(tmp_path / "a.txt", "x")
    h = _make(tmp_path, llm_fn=lambda p: {"ok": False, "err": "boom", "ms": 7})
    r = m.nt_summarize_paths(h, {"paths": [f]})
    assert r == {"ok": False, "err": "llm: boom",
                 "files": [{"path": os.path.realpath(f), "chars": 1, "sent": 1, "truncated": False}],
                 "skipped": [], "ms": 7}


def test_llm_failure_without_err(tmp_path):
    f = _w(tmp_path / "a.txt", "x")
    r = m.nt_summarize_paths(_make(tmp_path, llm_fn=lambda p: {}), {"paths": [f]})
    assert r["err"] == "llm: None" and r["ms"] is None


def test_llm_raises_propagates(tmp_path):
    f = _w(tmp_path / "a.txt", "x")

    def boom(p):
        raise RuntimeError("kaput")

    with pytest.raises(RuntimeError, match="kaput"):
        m.nt_summarize_paths(_make(tmp_path, llm_fn=boom), {"paths": [f]})


def test_llm_result_shapes(tmp_path):
    f = _w(tmp_path / "a.txt", "x")
    r = m.nt_summarize_paths(_make(tmp_path, llm_fn=lambda p: {"ok": True}), {"paths": [f]})
    assert r["ok"] is True and r["summary"] is None and r["model"] is None and r["ms"] is None
    r = m.nt_summarize_paths(_make(tmp_path, llm_fn=lambda p: {"ok": True, "text": {"a": 1}}), {"paths": [f]})
    assert r["summary"] == {"a": 1}
    with pytest.raises(AttributeError):
        m.nt_summarize_paths(_make(tmp_path, llm_fn=lambda p: None), {"paths": [f]})


def test_wrapper_forwarding(monkeypatch):
    seen = {}

    def fake(harness, args):
        seen["h"] = harness
        seen["a"] = args
        return {"ok": "fwd"}

    monkeypatch.setattr(g, "_nt_summarize_paths_core", fake)
    a = {"paths": ["x"]}
    assert g._nt_summarize_paths(a) == {"ok": "fwd"}
    assert seen["h"] is g and seen["a"] is a


def test_wrapper_real_harness_missing_args():
    assert g._nt_summarize_paths({}) == {"ok": False, "err": "paths: path list is required"}
