"""Offline characterization tests for gama_code_preread_block.code_preread_block and harness wrapper."""
import os
import re
import types

import pytest

import gama_code_preread_block as mod
import gama_harness as g

RE = re.compile(r"(?:repo|projekat)\s+(/\S+)")
EXT = (".py", ".ts", ".go", ".sh", ".md")


def _ns(tmp_path, **kw):
    logs = []
    d = dict(
        _CODE_PREREAD_RE=RE,
        _PREREAD_EXT=EXT,
        _PREREAD_MAX_FILES=10,
        _PREREAD_MAX_FILE_BYTES=1000,
        _PREREAD_MAX_TOTAL=10000,
        _PREREAD_SKIP_DIRS={"node_modules", "__pycache__"},
        _fs_deny_name=lambda p: ".secret" in str(p),
        _nt_in_roots=lambda p: str(p).startswith(str(tmp_path.resolve())),
        _profile_code=lambda: True,
        log=logs.append,
        os=os,
    )
    d.update(kw)
    ns = types.SimpleNamespace(**d)
    ns.logs = logs
    return ns


def _run(ns, tmp_path, extra=""):
    return mod.code_preread_block(ns, "pogledaj repo %s%s" % (tmp_path.resolve(), extra))


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.delenv("GAMA_CODE_PREREAD", raising=False)


def test_no_ref_and_empty():
    ns = types.SimpleNamespace(**{k: None for k in []})
    ns = _ns(types.SimpleNamespace(resolve=lambda: "/x"))
    assert mod.code_preread_block(ns, "nista") == (None, {})
    assert mod.code_preread_block(ns, None) == (None, {})
    assert mod.code_preread_block(ns, "") == (None, {})


@pytest.mark.parametrize("val", ["0", "false", "OFF", " no "])
def test_env_disabled(tmp_path, monkeypatch, val):
    (tmp_path / "a.py").write_text("x=1")
    monkeypatch.setenv("GAMA_CODE_PREREAD", val)
    assert _run(_ns(tmp_path), tmp_path) == (None, {})


def test_profile_not_code(tmp_path):
    (tmp_path / "a.py").write_text("x=1")
    assert _run(_ns(tmp_path, _profile_code=lambda: False), tmp_path) == (None, {})


def test_basic_shape_and_trailing_punct(tmp_path):
    (tmp_path / "a.py").write_text("x=1")
    msg, meta = mod.code_preread_block(_ns(tmp_path), "repo %s)." % tmp_path.resolve())
    assert msg.startswith("REPO CONTEXT (CODE_PREREAD_V1)")
    assert "--- FILE: a.py (3 B) ---\nx=1" in msg
    assert meta == {"root": os.path.realpath(str(tmp_path)), "files": 1, "bytes": 3, "total_found": 1}


def test_nonexistent_or_file_root(tmp_path):
    ns = _ns(tmp_path)
    assert mod.code_preread_block(ns, "repo %s/nope" % tmp_path.resolve()) == (None, {})
    f = tmp_path / "f.py"
    f.write_text("x")
    assert mod.code_preread_block(ns, "repo %s" % f) == (None, {})


def test_root_not_allowed_and_denied(tmp_path):
    (tmp_path / "a.py").write_text("x=1")
    assert _run(_ns(tmp_path, _nt_in_roots=lambda p: False), tmp_path) == (None, {})
    assert _run(_ns(tmp_path, _fs_deny_name=lambda p: True), tmp_path) == (None, {})


def test_root_helper_raises_returns_none(tmp_path):
    (tmp_path / "a.py").write_text("x=1")

    def boom(p):
        raise RuntimeError("x")

    assert _run(_ns(tmp_path, _nt_in_roots=boom), tmp_path) == (None, {})
    assert _run(_ns(tmp_path, _fs_deny_name=boom), tmp_path) == (None, {})


def test_extension_filter_and_special_names(tmp_path):
    (tmp_path / "a.py").write_text("x")
    (tmp_path / "b.txt").write_text("x")
    (tmp_path / "Makefile").write_text("all:")
    (tmp_path / "Dockerfile").write_text("FROM x")
    (tmp_path / "Other").write_text("x")
    msg, meta = _run(_ns(tmp_path), tmp_path)
    assert meta["files"] == 3
    assert "b.txt" not in msg and "FILE: Other" not in msg
    assert "FILE: Makefile" in msg and "FILE: Dockerfile" in msg


def test_skip_dirs_and_hidden(tmp_path):
    for d in ("node_modules", "__pycache__", ".git", "src"):
        (tmp_path / d).mkdir()
        (tmp_path / d / "m.py").write_text("x")
    msg, meta = _run(_ns(tmp_path), tmp_path)
    assert meta["files"] == 1
    assert os.path.join("src", "m.py") in msg
    assert "node_modules" not in msg and ".git" not in msg


def test_empty_and_oversize_skipped(tmp_path):
    (tmp_path / "e.py").write_text("")
    (tmp_path / "big.py").write_text("x" * 1001)
    (tmp_path / "ok.py").write_text("x" * 1000)
    msg, meta = _run(_ns(tmp_path), tmp_path)
    assert meta["files"] == 1 and meta["bytes"] == 1000
    assert "e.py" not in msg and "big.py" not in msg


def test_denied_file_name(tmp_path):
    (tmp_path / "a.secret.py").write_text("x")
    assert _run(_ns(tmp_path), tmp_path) == (None, {})


def test_no_matching_files(tmp_path):
    (tmp_path / "a.txt").write_text("x")
    assert _run(_ns(tmp_path), tmp_path) == (None, {})


def test_stat_failure_skipped(tmp_path):
    (tmp_path / "a.py").write_text("x")
    (tmp_path / "b.py").write_text("y")

    class O:
        walk = staticmethod(os.walk)
        path = os.path
        environ = os.environ

        @staticmethod
        def stat(p):
            if p.endswith("a.py"):
                raise OSError
            return os.stat(p)

    msg, meta = _run(_ns(tmp_path, os=O), tmp_path)
    assert meta["files"] == 1 and "b.py" in msg and "a.py" not in msg


def test_unreadable_file_skipped(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text("x")
    (tmp_path / "b.py").write_text("yy")
    real = open

    def fake_open(p, *a, **k):
        if str(p).endswith("a.py"):
            raise PermissionError
        return real(p, *a, **k)

    monkeypatch.setattr("builtins.open", fake_open)
    msg, meta = _run(_ns(tmp_path), tmp_path)
    assert meta["files"] == 1 and meta["bytes"] == 2 and meta["total_found"] == 2
    assert "FILE: a.py" not in msg


def test_all_unreadable_none(tmp_path, monkeypatch):
    (tmp_path / "a.py").write_text("x")
    monkeypatch.setattr("builtins.open", lambda *a, **k: (_ for _ in ()).throw(OSError()))
    assert _run(_ns(tmp_path), tmp_path) == (None, {})


def test_max_files_limit(tmp_path):
    for i in range(5):
        (tmp_path / ("f%d.py" % i)).write_text("x")
    msg, meta = _run(_ns(tmp_path, _PREREAD_MAX_FILES=2), tmp_path)
    assert meta["files"] == 2 and meta["total_found"] == 5
    assert msg.count("--- FILE:") == 2


def test_max_total_limit_breaks(tmp_path):
    (tmp_path / "a.py").write_text("a" * 10)
    (tmp_path / "b.py").write_text("b" * 20)
    (tmp_path / "c.py").write_text("c" * 5)
    msg, meta = _run(_ns(tmp_path, _PREREAD_MAX_TOTAL=16), tmp_path)
    # sorted by size: c(5), a(10) => 15; b(20) breaks
    assert meta["files"] == 2 and meta["bytes"] == 15
    assert "FILE: b.py" not in msg


def test_order_priority_then_size_then_path(tmp_path):
    (tmp_path / "z.sh").write_text("s")
    (tmp_path / "m.md").write_text("m")
    (tmp_path / "t.ts").write_text("tt")
    (tmp_path / "b.py").write_text("bbb")
    (tmp_path / "a.py").write_text("bbb")
    (tmp_path / "c.py").write_text("c")
    msg, _ = _run(_ns(tmp_path), tmp_path)
    names = re.findall(r"--- FILE: (\S+) ", msg)
    assert names == ["c.py", "a.py", "b.py", "t.ts", "z.sh", "m.md"]


def test_chunk_join_and_dedup(tmp_path):
    (tmp_path / "a.py").write_text("A")
    (tmp_path / "b.py").write_text("B")
    msg, meta = _run(_ns(tmp_path), tmp_path)
    assert "--- FILE: a.py (1 B) ---\nA\n--- FILE: b.py (1 B) ---\nB" in msg
    assert msg.count("--- FILE: a.py") == 1
    assert "WORKFLOW:" in msg and "NE pozivaj fs_read" in msg


def test_invalid_utf8_replaced(tmp_path):
    (tmp_path / "a.py").write_bytes(b"ok\xff")
    msg, meta = _run(_ns(tmp_path), tmp_path)
    assert "ok�" in msg and meta["bytes"] == 3


def test_exception_logged(tmp_path):
    ns = _ns(tmp_path, _profile_code=lambda: (_ for _ in ()).throw(ValueError("bad " + "x" * 300)))
    assert _run(ns, tmp_path) == (None, {})
    assert len(ns.logs) == 1
    assert ns.logs[0].startswith("CODE_PREREAD_V1 skip: bad")
    assert len(ns.logs[0]) <= len("CODE_PREREAD_V1 skip: ") + 160


def test_log_failure_swallowed(tmp_path):
    def badlog(m):
        raise RuntimeError

    ns = _ns(tmp_path, _profile_code=lambda: 1 / 0, log=badlog)
    assert _run(ns, tmp_path) == (None, {})


def test_wrapper_forwards(monkeypatch):
    seen = []

    def fake(h, text):
        seen.append((h, text))
        return "S", {"k": 1}

    monkeypatch.setattr(g, "_code_preread_block_core", fake)
    assert g._code_preread_block("hello") == ("S", {"k": 1})
    assert seen == [(g, "hello")] or seen[0][1] == "hello"
    assert seen[0][0].__name__ == g.__name__


def test_wrapper_live_no_ref():
    assert g._code_preread_block("nista za citati") == (None, {})
