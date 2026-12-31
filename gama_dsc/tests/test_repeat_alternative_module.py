"""Offline characterization tests for gama_repeat_alternative.repeat_alternative
and the harness wrapper g._repeat_alternative."""
import re
import types

import pytest

import gama_repeat_alternative as gra
import gama_harness as g


def _ns(ext=False):
    return types.SimpleNamespace(_external_profile=lambda: ext, _re=re)


CMDS = ("run", "shell", "bash", "exec", "gama_script", "gama_run")


@pytest.mark.parametrize("name", CMDS)
def test_cat_all_command_names(name):
    assert gra.repeat_alternative(_ns(), name, {"cmd": "cat /etc/hosts"}) == ("fs_read", {"path": "/etc/hosts"})


def test_name_case_insensitive_and_none():
    assert gra.repeat_alternative(_ns(), "BASH", {"cmd": "cat a.txt"}) == ("fs_read", {"path": "a.txt"})
    assert gra.repeat_alternative(_ns(), None, {"cmd": "cat a"}) is None


@pytest.mark.parametrize("key", ["cmd", "command", "script"])
def test_arg_keys(key):
    assert gra.repeat_alternative(_ns(), "run", {key: "head -n5 f.log"}) == ("fs_read", {"path": "f.log"})


@pytest.mark.parametrize("cmd", ["tail -f x.log", "less x.log", "more x.log", "cat -n ~/a/b.txt"])
def test_read_variants(cmd):
    r = gra.repeat_alternative(_ns(), "run", {"cmd": cmd})
    assert r[0] == "fs_read" and r[1]["path"] in ("x.log", "~/a/b.txt")


def test_grep():
    assert gra.repeat_alternative(_ns(), "run", {"cmd": 'grep -i "foo bar" src/a.py'}) == (
        "fs_grep", {"pattern": "foo bar", "path": "src/a.py"})
    assert gra.repeat_alternative(_ns(), "run", {"cmd": "grep foo a.py"}) == (
        "fs_grep", {"pattern": "foo", "path": "a.py"})


@pytest.mark.parametrize("cmd,path", [("ls .", "."), ("ls -la /tmp", "/tmp"), ("find .", "."),
                                      ("dir src", "src"), ("ls -l .", ".")])
def test_glob(cmd, path):
    assert gra.repeat_alternative(_ns(), "run", {"cmd": cmd}) == ("fs_glob", {"pattern": "*", "path": path})


def test_bare_ls_and_dangling_flag_quirks():
    # regex requires whitespace + argument; bare "ls" falls through to code_mode
    r = gra.repeat_alternative(_ns(False), "run", {"cmd": "ls"})
    assert r[0] == "code_mode"
    # "-l" without a following path is captured as the path token
    assert gra.repeat_alternative(_ns(False), "run", {"cmd": "ls -l"}) == ("fs_glob", {"pattern": "*", "path": "-l"})


def test_filesystem_matches_even_when_external():
    assert gra.repeat_alternative(_ns(True), "run", {"cmd": "cat a"}) == ("fs_read", {"path": "a"})


def test_extras_code_mode():
    r = gra.repeat_alternative(_ns(False), "shell", {"cmd": "echo hi | wc -c"})
    assert r[0] == "code_mode"
    assert r[1]["timeout_s"] == 90
    assert repr("echo hi | wc -c") in r[1]["code"]
    assert "subprocess.run" in r[1]["code"]
    compile(r[1]["code"], "<x>", "exec")


def test_extras_external_profile_none():
    assert gra.repeat_alternative(_ns(True), "run", {"cmd": "echo hi"}) is None


def test_cat_with_pipe_not_fs_read():
    r = gra.repeat_alternative(_ns(), "run", {"cmd": "cat a | wc"})
    assert r[0] == "code_mode"


@pytest.mark.parametrize("args", [None, {}, "str", [], {"cmd": ""}, {"cmd": "   "}, {"other": 1}])
def test_empty_invalid_args(args):
    assert gra.repeat_alternative(_ns(), "run", args) is None


def test_sql_normalizes():
    a = {"query": "SELECT  *\n FROM t ;", "db": "x"}
    r = gra.repeat_alternative(_ns(), "sql", a)
    assert r == ("sql", {"query": "SELECT * FROM t", "db": "x"})
    assert a["query"] == "SELECT  *\n FROM t ;"


def test_sql_q_key_and_truncate():
    r = gra.repeat_alternative(_ns(), "sql", {"q": "x " * 500})
    assert r[0] == "sql" and len(r[1]["query"]) <= 400 and r[1]["q"] == "x " * 500


def test_sql_external_empty_invalid():
    assert gra.repeat_alternative(_ns(True), "sql", {"query": "select 1"}) is None
    assert gra.repeat_alternative(_ns(), "sql", {"query": " ; "}) is None
    assert gra.repeat_alternative(_ns(), "sql", None) is None


def test_unknown_name_none():
    assert gra.repeat_alternative(_ns(), "other", {"cmd": "cat a"}) is None


def test_external_profile_raises_returns_none():
    def boom():
        raise RuntimeError("x")
    h = types.SimpleNamespace(_external_profile=boom, _re=re)
    assert gra.repeat_alternative(h, "run", {"cmd": "echo hi"}) is None
    assert gra.repeat_alternative(h, "sql", {"query": "select 1"}) is None
    # fs paths don't consult the profile
    assert gra.repeat_alternative(h, "run", {"cmd": "cat a"}) == ("fs_read", {"path": "a"})


def test_wrapper_forwards(monkeypatch):
    seen = []

    def fake(h, n, a):
        seen.append((h, n, a))
        return ("sentinel",)
    monkeypatch.setattr(g, "_repeat_alternative_core", fake)
    assert g._repeat_alternative("run", {"cmd": "x"}) == ("sentinel",)
    assert seen[0][0] is g and seen[0][1:] == ("run", {"cmd": "x"})


def test_wrapper_live(monkeypatch):
    monkeypatch.setattr(g, "_external_profile", lambda: False)
    assert g._repeat_alternative("run", {"cmd": "cat a"}) == ("fs_read", {"path": "a"})
    monkeypatch.setattr(g, "_external_profile", lambda: True)
    assert g._repeat_alternative("sql", {"query": "select 1"}) is None
