"""Offline characterization tests for gama_repo_files_walk.repo_files_walk and harness wrapper g._repo_files_walk."""
import os
import types

import gama_repo_files_walk as rfw
import gama_harness as g


def _ns(**kw):
    d = dict(
        _REPO_FILES_IGNORE=frozenset((".git", "node_modules", "venv")),
        _REPO_FILES_SCAN_MAX=1000,
        _REPO_FILES_SKIP_EXT=frozenset((".png", ".db")),
        _REPO_FILES_TEXT_MAX=100,
        os=os,
    )
    d.update(kw)
    return types.SimpleNamespace(**d)


def _w(p, data="x"):
    p.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, bytes):
        p.write_bytes(data)
    else:
        p.write_text(data)


def test_missing_root(tmp_path):
    assert rfw.repo_files_walk(_ns(), str(tmp_path / "nope")) == ([], 0)


def test_file_root(tmp_path):
    f = tmp_path / "f.txt"
    f.write_text("x")
    assert rfw.repo_files_walk(_ns(), str(f)) == ([], 0)


def test_empty_dir(tmp_path):
    assert rfw.repo_files_walk(_ns(), str(tmp_path)) == ([], 0)


def test_shapes_and_ordering(tmp_path):
    _w(tmp_path / "b.py")
    _w(tmp_path / "A.py")
    _w(tmp_path / "sub" / "z.txt")
    _w(tmp_path / "sub" / "deep" / "Q.md")
    out, n = rfw.repo_files_walk(_ns(), str(tmp_path))
    assert n == 4
    assert isinstance(out, list)
    assert [r for r, _ in out] == ["A.py", "b.py", "sub/deep/Q.md", "sub/z.txt"]
    for rel, letters in out:
        assert isinstance(rel, str) and isinstance(letters, frozenset)
        assert letters == frozenset(rel.lower())
    assert "q" in dict(out)["sub/deep/Q.md"] and "Q" not in dict(out)["sub/deep/Q.md"]


def test_ignore_dirs(tmp_path):
    _w(tmp_path / ".git" / "c")
    _w(tmp_path / "node_modules" / "m.js")
    _w(tmp_path / "src" / "venv" / "v.py")
    _w(tmp_path / "src" / "ok.py")
    out, n = rfw.repo_files_walk(_ns(), str(tmp_path))
    assert [r for r, _ in out] == ["src/ok.py"]
    assert n == 1


def test_ignore_variants(tmp_path):
    _w(tmp_path / "a" / "f.py")
    _w(tmp_path / "b" / "g.py")
    out, _ = rfw.repo_files_walk(_ns(_REPO_FILES_IGNORE=frozenset(("a",))), str(tmp_path))
    assert [r for r, _ in out] == ["b/g.py"]


def test_skip_extensions(tmp_path):
    for nm in ("a.png", "b.PNG", "c.db", "d.pyc", "e.pyo", "f.min.js", "g.map", "h.py", "i.js"):
        _w(tmp_path / nm)
    out, n = rfw.repo_files_walk(_ns(), str(tmp_path))
    assert [r for r, _ in out] == ["h.py", "i.js"]
    assert n == 9  # skipped files still count as scanned


def test_skip_ext_variant(tmp_path):
    _w(tmp_path / "a.png")
    _w(tmp_path / "b.py")
    out, _ = rfw.repo_files_walk(_ns(_REPO_FILES_SKIP_EXT=frozenset((".py",))), str(tmp_path))
    assert [r for r, _ in out] == ["a.png"]


def test_scan_max_cap(tmp_path):
    for i in range(10):
        _w(tmp_path / f"f{i}.txt")
    out, n = rfw.repo_files_walk(_ns(_REPO_FILES_SCAN_MAX=3), str(tmp_path))
    assert n == 3 and len(out) == 3
    out, n = rfw.repo_files_walk(_ns(_REPO_FILES_SCAN_MAX=0), str(tmp_path))
    assert (out, n) == ([], 0)


def test_scan_max_stops_across_dirs(tmp_path):
    for d in "abc":
        for i in range(3):
            _w(tmp_path / d / f"{i}.txt")
    out, n = rfw.repo_files_walk(_ns(_REPO_FILES_SCAN_MAX=4), str(tmp_path))
    assert n == 4 and len(out) == 4


def test_text_max_size(tmp_path):
    _w(tmp_path / "small.txt", "a" * 100)
    _w(tmp_path / "big.txt", "a" * 101)
    out, n = rfw.repo_files_walk(_ns(), str(tmp_path))
    assert [r for r, _ in out] == ["small.txt"]
    assert n == 2
    out, _ = rfw.repo_files_walk(_ns(_REPO_FILES_TEXT_MAX=1000), str(tmp_path))
    assert [r for r, _ in out] == ["big.txt", "small.txt"]


def test_content_not_inspected(tmp_path):
    _w(tmp_path / "bin.dat", b"\x00\x01\x02")
    _w(tmp_path / "bad.txt", b"\xff\xfe\xfa")
    _w(tmp_path / "empty.txt", "")
    out, n = rfw.repo_files_walk(_ns(), str(tmp_path))
    assert [r for r, _ in out] == ["bad.txt", "bin.dat", "empty.txt"]
    assert n == 3


def test_unreadable_file(tmp_path):
    _w(tmp_path / "locked.txt")
    os.chmod(tmp_path / "locked.txt", 0)
    try:
        out, _ = rfw.repo_files_walk(_ns(), str(tmp_path))
    finally:
        os.chmod(tmp_path / "locked.txt", 0o644)
    assert [r for r, _ in out] == ["locked.txt"]  # only stat is used, never opened


def test_unreadable_dir(tmp_path):
    _w(tmp_path / "ok.txt")
    _w(tmp_path / "priv" / "x.txt")
    os.chmod(tmp_path / "priv", 0)
    try:
        out, n = rfw.repo_files_walk(_ns(), str(tmp_path))
    finally:
        os.chmod(tmp_path / "priv", 0o755)
    names = [r for r, _ in out]
    assert "ok.txt" in names
    assert all(not x.startswith("priv/") for x in names) or os.geteuid() == 0


def test_symlinks_skipped(tmp_path):
    _w(tmp_path / "real" / "f.txt")
    _w(tmp_path / "t.txt")
    os.symlink(tmp_path / "real", tmp_path / "linkdir")
    os.symlink(tmp_path / "t.txt", tmp_path / "linkfile")
    os.symlink(tmp_path / "nonexistent", tmp_path / "broken")
    out, n = rfw.repo_files_walk(_ns(), str(tmp_path))
    assert [r for r, _ in out] == ["real/f.txt", "t.txt"]
    assert n == 2


def test_symlink_root_resolved(tmp_path):
    real = tmp_path / "real"
    _w(real / "sub" / "f.txt")
    _w(real / "g.txt")
    link = tmp_path / "link"
    os.symlink(real, link)
    out, n = rfw.repo_files_walk(_ns(), str(link))
    assert [r for r, _ in out] == ["g.txt", "sub/f.txt"]
    assert n == 2


def test_scandir_error(tmp_path):
    class _Os:
        path = os.path

        @staticmethod
        def scandir(d):
            raise PermissionError("x")

    assert rfw.repo_files_walk(_ns(os=_Os), str(tmp_path)) == ([], 0)


def test_stat_error_skips_file():
    class _E:
        name = "a.txt"
        path = "/r/a.txt"

        def is_symlink(self):
            return False

        def is_dir(self, follow_symlinks=True):
            return False

        def is_file(self, follow_symlinks=True):
            return True

        def stat(self, follow_symlinks=True):
            raise OSError("gone")

    class _It:
        def __init__(self):
            self._it = iter([_E()])

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def __iter__(self):
            return self

        def __next__(self):
            return next(self._it)

    class _Os:
        path = types.SimpleNamespace(realpath=lambda r: "/r", splitext=os.path.splitext)

        @staticmethod
        def scandir(d):
            return _It()

    assert rfw.repo_files_walk(_ns(os=_Os), "/r") == ([], 1)


def test_wrapper_forwarding(monkeypatch):
    seen = {}

    def fake(h, root):
        seen["a"] = (h, root)
        return ["sentinel"]

    monkeypatch.setattr(g, "_repo_files_walk_core", fake)
    assert g._repo_files_walk("/some/root") == ["sentinel"]
    assert seen["a"][0] is g and seen["a"][1] == "/some/root"


def test_wrapper_real(tmp_path):
    _w(tmp_path / "a.py")
    _w(tmp_path / ".git" / "x")
    _w(tmp_path / "s" / "b.txt")
    out, n = g._repo_files_walk(str(tmp_path))
    assert [r for r, _ in out] == ["a.py", "s/b.txt"]
    assert n == 2
