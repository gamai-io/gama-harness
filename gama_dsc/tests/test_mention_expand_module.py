"""Offline characterization tests for gama_mention_expand.mention_expand."""
import os
import re
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import gama_mention_expand as mod  # noqa: E402


class _Proc:
    def __init__(self, out=""):
        self.stdout = out


def make_h(workdir, roots=None, run=None):
    calls = []

    def _run(cmd, **kw):
        calls.append((cmd, kw))
        if run is not None:
            return run(cmd, **kw)
        return _Proc("")

    def _in_roots(p):
        rp = os.path.realpath(p)
        if roots is None:
            return rp
        for r in roots:
            r = os.path.realpath(str(r))
            if rp == r or rp.startswith(r + os.sep):
                return rp
        return None

    h = types.SimpleNamespace(
        WORKDIR=str(workdir), _nt_in_roots=_in_roots, _re=re, os=os,
        subprocess=types.SimpleNamespace(run=_run),
    )
    h.calls = calls
    return h


def test_no_at_returns_text(tmp_path):
    h = make_h(tmp_path)
    assert mod.mention_expand(h, "hello world") == "hello world"
    assert h.calls == []


@pytest.mark.parametrize("v,exp", [(None, ""), ("", ""), (0, "")])
def test_empty_none(tmp_path, v, exp):
    assert mod.mention_expand(make_h(tmp_path), v) == exp


def test_non_string_coerced(tmp_path):
    assert mod.mention_expand(make_h(tmp_path), 123) == "123"


def test_at_without_known_mention_unchanged(tmp_path):
    h = make_h(tmp_path)
    t = "mail a@b.com @gitx @file:x"
    assert mod.mention_expand(h, t) == t
    assert h.calls == []


def test_git_negative_lookbehind(tmp_path):
    h = make_h(tmp_path)
    assert mod.mention_expand(h, "x@git y") == "x@git y"
    assert mod.mention_expand(h, "a.@git") == "a.@git"
    assert h.calls == []


def test_git_blocks(tmp_path):
    def run(cmd, **kw):
        return _Proc(" M a.py\n" if "status" in cmd else " a.py | 2 +-\n")
    h = make_h(tmp_path, run=run)
    out = mod.mention_expand(h, "pogledaj @git molim")
    assert out.startswith("pogledaj @git molim\n\n[@git status]\nM a.py\n[@git diff --stat]\na.py | 2 +-")
    assert len(h.calls) == 2
    assert h.calls[0][0] == ["git", "-C", str(tmp_path), "status", "--short"]
    assert h.calls[1][0][-2:] == ["diff", "--stat"]
    assert h.calls[0][1]["timeout"] == 4 and h.calls[0][1]["capture_output"] is True


def test_git_empty_output_no_block(tmp_path):
    h = make_h(tmp_path)
    assert mod.mention_expand(h, "@git") == "@git"


def test_git_none_stdout(tmp_path):
    h = make_h(tmp_path, run=lambda c, **k: _Proc(None))
    assert mod.mention_expand(h, "@git") == "@git"


def test_git_error_swallowed(tmp_path):
    def run(cmd, **kw):
        raise OSError("no git")
    h = make_h(tmp_path, run=run)
    assert mod.mention_expand(h, "@git") == "@git"


def test_git_truncated_1500(tmp_path):
    h = make_h(tmp_path, run=lambda c, **k: _Proc("x" * 5000))
    out = mod.mention_expand(h, "@git")
    assert out.count("x") == 3000
    assert "x" * 1501 not in out


def test_git_duplicate_mentions_single_block(tmp_path):
    h = make_h(tmp_path, run=lambda c, **k: _Proc("z"))
    out = mod.mention_expand(h, "@git and @git")
    assert out.count("[@git status]") == 1
    assert len(h.calls) == 2


def test_folder_relative(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b.txt").write_text("x")
    (tmp_path / "sub" / "a.txt").write_text("x")
    h = make_h(tmp_path, roots=[tmp_path])
    out = mod.mention_expand(h, "vidi @folder:sub.")
    p = os.path.realpath(tmp_path / "sub")
    assert out == "vidi @folder:sub.\n\n[@folder %s] 2 fajlova:\na.txt\nb.txt" % p


def test_dir_alias_and_trailing_punct(tmp_path):
    (tmp_path / "d").mkdir()
    (tmp_path / "d" / "f").write_text("")
    h = make_h(tmp_path, roots=[tmp_path])
    assert "1 fajlova:\nf" in mod.mention_expand(h, "(@dir:d)")


def test_folder_absolute(tmp_path):
    (tmp_path / "q").mkdir()
    (tmp_path / "q" / "f").write_text("")
    h = make_h("/nonexistent_wd", roots=[tmp_path])
    out = mod.mention_expand(h, "@folder:%s" % (tmp_path / "q"))
    assert "1 fajlova:\nf" in out


def test_folder_outside_roots(tmp_path):
    root = tmp_path / "r"
    root.mkdir()
    other = tmp_path / "o"
    other.mkdir()
    h = make_h(root, roots=[root])
    out = mod.mention_expand(h, "@folder:%s" % other)
    assert out.endswith("[@folder %s] ne postoji ili nije dozvoljen" % other)


def test_folder_missing_and_file(tmp_path):
    (tmp_path / "f.txt").write_text("x")
    h = make_h(tmp_path, roots=[tmp_path])
    out = mod.mention_expand(h, "@folder:nope @folder:f.txt")
    assert "[@folder nope] ne postoji" in out
    assert "[@folder f.txt] ne postoji" in out


def test_folder_unicode(tmp_path):
    (tmp_path / "šđč").mkdir()
    (tmp_path / "šđč" / "žaba.txt").write_text("x")
    h = make_h(tmp_path, roots=[tmp_path])
    out = mod.mention_expand(h, "@folder:šđč")
    assert "1 fajlova:\nžaba.txt" in out


def test_folder_skips_hidden_and_node_modules(tmp_path):
    d = tmp_path / "p"
    for n in (".git", "node_modules", "__pycache__", ".hid", "ok"):
        (d / n).mkdir(parents=True)
        (d / n / "f").write_text("")
    (d / "top").write_text("")
    h = make_h(tmp_path, roots=[tmp_path])
    out = mod.mention_expand(h, "@folder:p")
    assert "2 fajlova:\nok/f\ntop" in out


def test_folder_nested_sorted(tmp_path):
    d = tmp_path / "p"
    (d / "a").mkdir(parents=True)
    (d / "a" / "z").write_text("")
    (d / "b").write_text("")
    h = make_h(tmp_path, roots=[tmp_path])
    assert mod.mention_expand(h, "@folder:p").endswith("2 fajlova:\na/z\nb")


def test_folder_limit_200(tmp_path):
    d = tmp_path / "big"
    d.mkdir()
    for i in range(250):
        (d / ("f%03d" % i)).write_text("")
    h = make_h(tmp_path, roots=[tmp_path])
    out = mod.mention_expand(h, "@folder:big")
    assert "200 fajlova:" in out
    assert out.count("\nf") == 200


def test_glob_not_expanded(tmp_path):
    h = make_h(tmp_path, roots=[tmp_path])
    assert "ne postoji" in mod.mention_expand(h, "@folder:*.py")


def test_walk_error_swallowed(tmp_path):
    (tmp_path / "d").mkdir()
    h = make_h(tmp_path, roots=[tmp_path])

    def boom(p):
        raise OSError("boom")

    h.os = types.SimpleNamespace(path=os.path, getcwd=os.getcwd, walk=boom)
    assert mod.mention_expand(h, "@folder:d") == "@folder:d"


def test_expanduser(tmp_path, monkeypatch):
    (tmp_path / "home" / "x").mkdir(parents=True)
    (tmp_path / "home" / "x" / "f").write_text("")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    h = make_h("/nonexistent_wd", roots=[tmp_path])
    assert "1 fajlova:\nf" in mod.mention_expand(h, "@folder:~/x")


def test_empty_workdir_uses_cwd(tmp_path, monkeypatch):
    (tmp_path / "c").mkdir()
    monkeypatch.chdir(tmp_path)
    h = make_h("", roots=[tmp_path])
    h.WORKDIR = ""
    out = mod.mention_expand(h, "@folder:c")
    assert "[@folder %s] 0 fajlova:" % os.path.realpath(tmp_path / "c") in out


def test_budget_exhausted_returns_text(tmp_path):
    h = make_h(tmp_path, run=lambda c, **k: _Proc("x"))
    t = "@git " + "a" * 6000
    assert mod.mention_expand(h, t) == t


def test_context_truncated_to_budget(tmp_path):
    h = make_h(tmp_path, run=lambda c, **k: _Proc("x" * 1500))
    t = "@git " + "a" * 5000
    out = mod.mention_expand(h, t)
    assert out.startswith(t + "\n\n")
    assert len(out) == 6000


def test_internal_exception_returns_original_text(tmp_path):
    h = make_h(tmp_path)
    h._re = None
    assert mod.mention_expand(h, "@git") == "@git"


def test_missing_attr_in_harness_raises():
    with pytest.raises(AttributeError):
        mod.mention_expand(types.SimpleNamespace(), "x")


def test_return_is_str(tmp_path):
    h = make_h(tmp_path, roots=[tmp_path])
    assert isinstance(mod.mention_expand(h, "@folder:zz"), str)


def test_wrapper_forwarding_source():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8")
    assert "from gama_mention_expand import mention_expand as _mention_expand_core" in src
    assert re.search(
        r"def _mention_expand\(text\):\n\s+return _mention_expand_core\(sys\.modules\[__name__\], text\)", src)
