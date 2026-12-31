"""Offline characterization tests for gama_try_fast_file_io and the harness wrapper."""
import os
import re
import types

import pytest

import gama_try_fast_file_io as m


class Env:
    def __init__(self, allow=True, root=None, exec_result=None, exec_raises=None, real_write=True):
        self.logs = []
        self.exec_calls = []
        self.fs_calls = []
        self.turn_calls = []
        self.allow = allow
        self.root = root
        self.exec_result = exec_result
        self.exec_raises = exec_raises
        self.real_write = real_write

    def ns(self):
        def fs_ok(p, create=False):
            self.fs_calls.append((p, create))
            if self.root is not None and not str(p).startswith(str(self.root)):
                return None
            return p

        def turn_allows(cap, text):
            self.turn_calls.append(cap)
            return self.allow

        def exec_tool(name, args):
            self.exec_calls.append((name, args))
            if self.exec_raises:
                raise self.exec_raises
            if self.exec_result is not None:
                return self.exec_result
            if self.real_write and name == "fs_write":
                with open(args["path"], "w", encoding="utf-8") as f:
                    f.write(args["content"])
            return {"ok": True}

        return types.SimpleNamespace(_fs_ok=fs_ok, _re=re, _turn_allows=turn_allows,
                                     exec_tool=exec_tool, log=self.logs.append, os=os)


def run(env, text):
    return m.try_fast_file_io(env.ns(), text)


def test_disabled_returns_none():
    e = Env(allow=False)
    assert run(e, "procitaj /tmp/x.txt") is None
    assert e.turn_calls == ["fs.read", "fs.write"]


def test_non_file_text_none():
    e = Env()
    for t in ["", None, "hi", "x" * 300, "kako si danas, reci mi nesto lijepo"]:
        assert run(e, t) is None


def test_excluded_keywords_none(tmp_path):
    e = Env()
    assert run(e, "procitaj %s/a.txt i posalji mail" % tmp_path) is None
    assert run(e, "napisi fajl %s/a.pdf sa tekstom X zatim nesto" % tmp_path) is None


def test_write_ok_verified(tmp_path):
    e = Env()
    p = tmp_path / "x.txt"
    r = run(e, "napisi fajl %s sa tekstom ZDRAVO" % p)
    assert p.read_text() == "ZDRAVO"
    assert r["ok"] and r["fastpath"] == "file_write" and r["engine"] == "file_io"
    assert r["verified"] is True and r["steps"] == 1
    assert "ZDRAVO" in r["say"] and "da" in r["say"]
    assert [t["tool"] for t in r["trajectory"]] == ["fs_write", "fs_read"]
    assert e.exec_calls == [("fs_write", {"path": str(p), "content": "ZDRAVO"})]
    assert e.fs_calls == [(str(p), True)]
    assert any("FILE_IO_FASTPATH_V1 write" in l for l in e.logs)


def test_write_quoted_content_and_path_sanitization(tmp_path):
    e = Env()
    p = tmp_path / "q.txt"
    r = run(e, "kreiraj file `%s` sa tekstom: \"hello world\", hvala" % p)
    assert p.read_text() == "hello world"
    assert r["verified"] is True


def test_write_unverified_when_disk_differs(tmp_path):
    e = Env(real_write=False)
    p = tmp_path / "u.txt"
    p.write_text("old")
    r = run(e, "upisi fajl %s sa tekstom NOVO" % p)
    assert r["ok"] and r["verified"] is False
    assert "NE" in r["say"]


def test_write_relative_path_none():
    e = Env()
    assert run(e, "napisi fajl rel/x.txt sa tekstom ZDRAVO") is None
    assert e.exec_calls == []


def test_write_fs_ok_deny(tmp_path):
    e = Env(root=tmp_path / "allowed")
    r = run(e, "napisi fajl /etc/zz.txt sa tekstom ZDRAVO")
    assert r["ok"] is False and r["fastpath"] == "file_write"
    assert "/etc/zz.txt" in r["say"] and r["trajectory"] == []
    assert e.exec_calls == []


def test_write_exec_error_dict(tmp_path):
    e = Env(exec_result={"ok": False, "err": "boom"})
    r = run(e, "napisi fajl %s/a.txt sa tekstom ZDRAVO" % tmp_path)
    assert r["ok"] is False and "Write rejected: boom" in r["say"]
    assert r["trajectory"][0]["ok"] is False and r["trajectory"][0]["tool"] == "fs_write"


def test_write_exec_raises(tmp_path):
    e = Env(exec_raises=RuntimeError("kaput"))
    r = run(e, "napisi fajl %s/a.txt sa tekstom ZDRAVO" % tmp_path)
    assert r["ok"] is False and "kaput" in r["say"]


def test_write_exec_non_dict(tmp_path):
    e = Env(exec_result="weird")
    r = run(e, "napisi fajl %s/a.txt sa tekstom ZDRAVO" % tmp_path)
    assert r["ok"] is False and "Write rejected" in r["say"]


def test_write_conflict_negation_target_file(tmp_path):
    e = Env()
    r = run(e, "ne pravi fajl %s sa tekstom ZDRAVO" % (tmp_path / "n.txt"))
    assert r["fastpath"] == "file_write_conflict" and r["verified"] is False
    assert r["ok"] is True and r["trajectory"] == []
    assert e.exec_calls == []


def test_write_conflict_inside_match(tmp_path):
    e = Env()
    p = tmp_path / "n.txt"
    r = run(e, "napisi fajl %s sa tekstom ZDRAVO ne pisi" % p)
    assert r["fastpath"] == "file_write_conflict"
    assert e.exec_calls == [] and not p.exists()


def test_read_ok(tmp_path):
    p = tmp_path / "r.txt"
    p.write_text("a\nb\n")
    e = Env()
    r = run(e, "procitaj %s" % p)
    assert r["ok"] and r["fastpath"] == "file_read" and r["verified"] is True
    assert "(4 B, 2 lin)" in r["say"] and "a\nb" in r["say"]
    assert r["trajectory"] == [{"tool": "fs_read", "args": {"path": str(p)}, "ok": True}]
    assert e.fs_calls == [(str(p), False)]
    assert any("read" in l for l in e.logs)


def test_read_with_trailing_phrase(tmp_path):
    p = tmp_path / "r2.txt"
    p.write_text("xyz")
    r = run(Env(), "procitaj %s i reci sadrzaj" % p)
    assert r["fastpath"] == "file_read" and "xyz" in r["say"] and "1 lin" in r["say"]


def test_read_missing(tmp_path):
    p = tmp_path / "nope.txt"
    r = run(Env(), "procitaj %s" % p)
    assert r["ok"] is True and "does not exist" in r["say"]
    assert "verified" not in r


def test_read_denied_reports_missing(tmp_path):
    p = tmp_path / "d.txt"
    p.write_text("secret")
    r = run(Env(root=tmp_path / "other"), "procitaj %s" % p)
    assert "does not exist" in r["say"] and "secret" not in r["say"]


def test_read_binary(tmp_path):
    p = tmp_path / "b.bin"
    p.write_bytes(b"ab\x00cd")
    r = run(Env(), "procitaj %s" % p)
    assert "binary file (5 B)" in r["say"]


def test_read_too_large_none(tmp_path):
    p = tmp_path / "big.txt"
    p.write_bytes(b"a" * (400 * 1024 + 1))
    assert run(Env(), "procitaj %s" % p) is None


def test_read_truncates_4000(tmp_path):
    p = tmp_path / "t.txt"
    p.write_text("a" * 5000)
    r = run(Env(), "procitaj %s" % p)
    assert "a" * 4000 in r["say"] and "a" * 4001 not in r["say"]


def test_read_relative_or_no_dot_none():
    e = Env()
    assert run(e, "procitaj rel/x.txt") is None
    assert run(e, "procitaj filename") is None


def test_unsupported_ops_none(tmp_path):
    e = Env()
    for t in ["izlistaj fajlove u %s" % tmp_path, "obrisi fajl %s/x.txt" % tmp_path,
              "napravi folder %s/new" % tmp_path,
              "dodaj na kraj fajla %s tekst ABC" % (tmp_path / "x.txt")]:
        assert run(e, t) is None
    assert e.exec_calls == []
    assert not (tmp_path / "new").exists()


def test_internal_exception_logged_returns_none():
    e = Env()
    ns = e.ns()

    def boom(c, t):
        raise ValueError("bad")

    ns._turn_allows = boom
    assert m.try_fast_file_io(ns, "procitaj /tmp/x.txt") is None
    assert any("greska" in l and "bad" in l for l in e.logs)


def test_harness_wrapper_delegates(monkeypatch):
    try:
        import gama_harness as h
    except Exception as exc:  # pragma: no cover
        pytest.skip("harness import failed: %s" % exc)
    if getattr(h.try_fast_file_io, "__name__", "") != "try_fast_file_io":
        pytest.skip("external profile overrides try_fast_file_io")
    seen = {}

    def fake(harness, text):
        seen["h"], seen["t"] = harness, text
        return {"sentinel": 1}

    monkeypatch.setattr(h, "try_fast_file_io_core", fake)
    assert h.try_fast_file_io("hello") == {"sentinel": 1}
    assert seen["t"] == "hello" and seen["h"] is h
