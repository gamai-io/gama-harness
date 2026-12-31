# -*- coding: utf-8 -*-
"""Offline characterization tests for gama_mem_lines.mem_lines + harness wrapper."""
import os
import re
import sys
import time
import types

import pytest

import gama_mem_lines as ml


def _fold(s):
    return s.replace("č", "c").replace("ć", "c").replace("š", "s").replace("ž", "z").replace("đ", "dj")


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    for k in ("GAMA_MEM_FILES_MAX", "GAMA_MEM_FILE_BYTES", "GAMA_MEM_LINES_MAX"):
        monkeypatch.delenv(k, raising=False)
    (tmp_path / ".agents/memory/gama").mkdir(parents=True)
    (tmp_path / ".agents/memory/transakcije").mkdir(parents=True)
    logs = []
    h = types.SimpleNamespace(
        _MEM_FUZZ_CACHE={"t": 0, "lines": None},
        _folda=_fold,
        _is_synth=lambda s: s.startswith("SYNTH"),
        _re=re,
        log=lambda *a, **k: logs.append(a),
        os=os,
    )
    h.logs = logs
    h.gama = tmp_path / ".agents/memory/gama"
    h.tr = tmp_path / ".agents/memory/transakcije"
    return h


def test_empty_dirs_returns_empty_list_and_caches(env):
    r = ml.mem_lines(env)
    assert r == []
    assert env._MEM_FUZZ_CACHE["lines"] is r
    assert env._MEM_FUZZ_CACHE["t"] > 0


def test_missing_memory_dir(tmp_path, monkeypatch, env):
    import shutil
    shutil.rmtree(tmp_path / ".agents")
    assert ml.mem_lines(env) == []


def test_tuple_shape_and_folding(env):
    (env.gama / "a.md").write_text("Šuma Čačak je lijep grad\n", encoding="utf-8")
    r = ml.mem_lines(env)
    assert len(r) == 1
    fn, s, fl, words = r[0]
    assert fn == "a.md"
    assert s == "Šuma Čačak je lijep grad"
    assert fl == "suma cacak je lijep grad"
    assert words == ["suma", "cacak", "je", "lijep", "grad"]


def test_discovers_both_dirs_ignores_non_md(env):
    (env.gama / "a.md").write_text("gama line number one\n")
    (env.tr / "b.md").write_text("transakcije line one!\n")
    (env.gama / "c.txt").write_text("should be ignored text\n")
    (env.gama / "sub").mkdir()
    (env.gama / "sub" / "d.md").write_text("nested should be ignored\n")
    r = ml.mem_lines(env)
    assert sorted(x[0] for x in r) == ["a.md", "b.md"]


def test_line_filters(env):
    long = "x" * 401
    ok400 = "y" * 400
    content = "\n".join([
        "short",                # <12
        "   padded line here ok   ",
        long,                   # >400
        ok400,
        "SYNTH generated line here",
        "!!!!!!!!!!!!!!!!",      # no words
        "",
    ])
    (env.gama / "a.md").write_text(content)
    r = ml.mem_lines(env)
    assert [x[1] for x in r] == ["padded line here ok", ok400]


def test_no_dedup_duplicates_kept(env):
    (env.gama / "a.md").write_text("same line repeated\nsame line repeated\n")
    (env.tr / "b.md").write_text("same line repeated\n")
    assert len(ml.mem_lines(env)) == 3


def test_invalid_utf8_replaced(env):
    (env.gama / "a.md").write_bytes(b"valid prefix \xff\xfe suffix text\n")
    r = ml.mem_lines(env)
    assert len(r) == 1
    assert "�" in r[0][1]


def test_unreadable_file_skipped(env, monkeypatch):
    p = env.gama / "bad.md"
    p.write_text("bad file content line\n")
    (env.gama / "good.md").write_text("good file content line\n")
    real_open = open

    def fake_open(fp, *a, **k):
        if str(fp).endswith("bad.md"):
            raise PermissionError("nope")
        return real_open(fp, *a, **k)

    monkeypatch.setattr("builtins.open", fake_open)
    r = ml.mem_lines(env)
    assert [x[0] for x in r] == ["good.md"]


def test_directory_named_md_skipped(env):
    (env.gama / "dir.md").mkdir()
    (env.gama / "ok.md").write_text("ok file content line\n")
    assert [x[0] for x in ml.mem_lines(env)] == ["ok.md"]


def test_cache_hit_returns_same_object_without_reading(env):
    sentinel = [("f", "s", "fl", ["w"])]
    env._MEM_FUZZ_CACHE.update(t=time.time(), lines=sentinel)
    (env.gama / "a.md").write_text("fresh content line here\n")
    assert ml.mem_lines(env) is sentinel


def test_cache_expiry_reloads(env):
    sentinel = [("f", "s", "fl", ["w"])]
    env._MEM_FUZZ_CACHE.update(t=time.time() - 301, lines=sentinel)
    (env.gama / "a.md").write_text("fresh content line here\n")
    r = ml.mem_lines(env)
    assert r is not sentinel
    assert r[0][0] == "a.md"
    assert env._MEM_FUZZ_CACHE["lines"] is r


def test_cache_none_lines_misses_even_if_fresh(env):
    env._MEM_FUZZ_CACHE.update(t=time.time(), lines=None)
    (env.gama / "a.md").write_text("fresh content line here\n")
    assert len(ml.mem_lines(env)) == 1


def test_cache_empty_list_is_hit(env):
    empty = []
    env._MEM_FUZZ_CACHE.update(t=time.time(), lines=empty)
    (env.gama / "a.md").write_text("fresh content line here\n")
    assert ml.mem_lines(env) is empty


def test_cache_malformed_missing_key_raises(env):
    env._MEM_FUZZ_CACHE.clear()
    with pytest.raises(KeyError):
        ml.mem_lines(env)


def test_cache_malformed_bad_t_raises(env):
    env._MEM_FUZZ_CACHE.update(t="x", lines=[])
    with pytest.raises(TypeError):
        ml.mem_lines(env)


def test_cache_future_timestamp_is_hit(env):
    sentinel = []
    env._MEM_FUZZ_CACHE.update(t=time.time() + 1000, lines=sentinel)
    assert ml.mem_lines(env) is sentinel


def test_lines_cap_env(env, monkeypatch):
    monkeypatch.setenv("GAMA_MEM_LINES_MAX", "3")
    (env.gama / "a.md").write_text("\n".join("line number %02d here" % i for i in range(10)))
    r = ml.mem_lines(env)
    assert [x[1] for x in r] == ["line number 00 here", "line number 01 here", "line number 02 here"]


def test_files_cap_prefers_newest(env, monkeypatch):
    monkeypatch.setenv("GAMA_MEM_FILES_MAX", "2")
    now = time.time()
    for i, name in enumerate(["old", "mid", "new"]):
        p = env.gama / (name + ".md")
        p.write_text("content of %s file ok\n" % name)
        os.utime(p, (now + i * 10, now + i * 10))
    r = ml.mem_lines(env)
    assert [x[0] for x in r] == ["new.md", "mid.md"]


def test_big_file_skipped_with_warning(env, monkeypatch):
    monkeypatch.setenv("GAMA_MEM_FILE_BYTES", "50")
    (env.gama / "big.md").write_text("this big line is long enough\n" * 5)
    (env.gama / "small.md").write_text("small file line ok\n")
    r = ml.mem_lines(env)
    assert [x[0] for x in r] == ["small.md"]
    assert len(env.logs) == 1
    assert "MEM_LINES_CAP_V1" in env.logs[0][0]
    assert "1" in env.logs[0][0] and "50" in env.logs[0][0]
    assert env.logs[0][1] == "warn"


def test_file_exactly_at_byte_cap_is_read(env, monkeypatch):
    txt = "exactly twenty chars\n"
    monkeypatch.setenv("GAMA_MEM_FILE_BYTES", str(len(txt.encode())))
    (env.gama / "a.md").write_text(txt)
    assert len(ml.mem_lines(env)) == 1
    assert env.logs == []


def test_no_log_when_nothing_skipped(env):
    (env.gama / "a.md").write_text("regular line content\n")
    ml.mem_lines(env)
    assert env.logs == []


def test_bad_env_values_fall_back_to_defaults(env, monkeypatch):
    monkeypatch.setenv("GAMA_MEM_FILES_MAX", "abc")
    (env.gama / "a.md").write_text("regular line content\n")
    assert len(ml.mem_lines(env)) == 1


def test_empty_env_values_use_defaults(env, monkeypatch):
    monkeypatch.setenv("GAMA_MEM_FILES_MAX", "")
    monkeypatch.setenv("GAMA_MEM_FILE_BYTES", "")
    monkeypatch.setenv("GAMA_MEM_LINES_MAX", "")
    (env.gama / "a.md").write_text("regular line content\n")
    assert len(ml.mem_lines(env)) == 1


def test_files_cap_zero_string_uses_default(env, monkeypatch):
    # int("0") == 0; files[:0] loads no files
    monkeypatch.setenv("GAMA_MEM_FILES_MAX", "0")
    (env.gama / "a.md").write_text("regular line content\n")
    assert len(ml.mem_lines(env)) == 0


def test_getmtime_error_sorts_as_zero(env, monkeypatch):
    (env.gama / "a.md").write_text("content of a file ok\n")
    (env.gama / "b.md").write_text("content of b file ok\n")
    real = os.path.getmtime

    def gm(fp):
        if str(fp).endswith("a.md"):
            raise OSError("x")
        return real(fp)

    monkeypatch.setattr(os.path, "getmtime", gm)
    r = ml.mem_lines(env)
    assert [x[0] for x in r] == ["b.md", "a.md"]


def test_folda_and_is_synth_called_per_candidate(env):
    seen_synth, seen_fold = [], []
    env._is_synth = lambda s: seen_synth.append(s) or False
    env._folda = lambda s: seen_fold.append(s) or s
    (env.gama / "a.md").write_text("Hello World Line\nshort\n")
    ml.mem_lines(env)
    assert seen_synth == ["Hello World Line"]  # short skipped before synth
    assert seen_fold == ["hello world line"]  # lowercased before fold


def test_custom_re_variant_used(env):
    class FakeRe:
        def findall(self, pat, s):
            return ["X"] if "keep" in s else []

    env._re = FakeRe()
    (env.gama / "a.md").write_text("keep this line please\ndrop this line please\n")
    r = ml.mem_lines(env)
    assert [x[1] for x in r] == ["keep this line please"]
    assert r[0][3] == ["X"]


def test_crlf_and_unicode_lines(env):
    (env.gama / "a.md").write_bytes("prva linija ćirilica\r\ndruga linija đak žaba\r\n".encode("utf-8"))
    r = ml.mem_lines(env)
    assert [x[1] for x in r] == ["prva linija ćirilica", "druga linija đak žaba"]
    assert r[1][2] == "druga linija djak zaba"


def test_wrapper_forwards_live_module(monkeypatch):
    import gama_harness as gh

    seen = []

    def fake_core(h):
        seen.append(h)
        return ["sentinel"]

    monkeypatch.setattr(gh, "_mem_lines_core", fake_core)
    assert gh._mem_lines() == ["sentinel"]
    assert seen == [sys.modules[gh.__name__]]
