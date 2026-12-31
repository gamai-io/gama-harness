"""Offline characterization tests for gama_output_truncate and the gama_harness truncate wrappers."""
import hashlib
import json
import os
import threading
import time
from types import SimpleNamespace

import pytest

import gama_output_truncate as ot
import gama_harness as g


def make_h(tmp_path, **over):
    h = SimpleNamespace(
        os=os, time=time, json=json, hashlib=hashlib, threading=threading,
        DATA_DIR=str(tmp_path),
        _redact_secrets=lambda t: t,
    )
    h._truncate_middle_enabled = lambda: ot.truncate_middle_enabled(h)
    h._truncated_out_dir = lambda: ot.truncated_out_dir(h)
    h._rotate_truncated_dir = lambda d: ot.rotate_truncated_dir(h, d)
    h._save_truncated_output = lambda t: ot.save_truncated_output(h, t)
    h._truncate_middle = lambda t, c, save=True: ot.truncate_middle(h, t, c, save=save)
    for k, v in over.items():
        setattr(h, k, v)
    return h


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for k in ("GAMA_TRUNCATE_MIDDLE", "GAMA_TRUNCATED_DIR", "GAMA_TRUNCATED_MAX_FILES",
              "GAMA_TRUNCATED_MAX_AGE_S", "GAMA_TRUNCATED_MAX_BYTES"):
        monkeypatch.delenv(k, raising=False)


# ---------- enabled flag ----------
def test_enabled_default(tmp_path):
    assert ot.truncate_middle_enabled(make_h(tmp_path)) is True


@pytest.mark.parametrize("v", ["0", "false", "OFF", " no ", "False"])
def test_enabled_off(tmp_path, monkeypatch, v):
    monkeypatch.setenv("GAMA_TRUNCATE_MIDDLE", v)
    assert ot.truncate_middle_enabled(make_h(tmp_path)) is False


@pytest.mark.parametrize("v", ["1", "true", "yes", "anything"])
def test_enabled_on(tmp_path, monkeypatch, v):
    monkeypatch.setenv("GAMA_TRUNCATE_MIDDLE", v)
    assert ot.truncate_middle_enabled(make_h(tmp_path)) is True


def test_enabled_error_fails_open():
    h = SimpleNamespace(os=SimpleNamespace(environ=None))
    assert ot.truncate_middle_enabled(h) is True


# ---------- out dir ----------
def test_out_dir_default(tmp_path):
    assert ot.truncated_out_dir(make_h(tmp_path)) == os.path.join(str(tmp_path), "out", "truncated")


def test_out_dir_override(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_TRUNCATED_DIR", "  /x/y  ")
    assert ot.truncated_out_dir(make_h(tmp_path)) == "/x/y"


def test_out_dir_blank_override_ignored(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_TRUNCATED_DIR", "   ")
    assert ot.truncated_out_dir(make_h(tmp_path)).endswith(os.path.join("out", "truncated"))


# ---------- rotation ----------
def _mk(d, name, size=10, age=0):
    p = os.path.join(d, name)
    with open(p, "w") as f:
        f.write("x" * size)
    t = time.time() - age
    os.utime(p, (t, t))
    return p


def test_rotate_max_files(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_TRUNCATED_MAX_FILES", "2")
    d = str(tmp_path)
    for i in range(4):
        _mk(d, "f%d.txt" % i, age=100 - i)
    ot.rotate_truncated_dir(make_h(tmp_path), d)
    assert sorted(os.listdir(d)) == ["f2.txt", "f3.txt"]


def test_rotate_max_age(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_TRUNCATED_MAX_AGE_S", "50")
    d = str(tmp_path)
    _mk(d, "old.txt", age=1000)
    _mk(d, "new.txt", age=1)
    ot.rotate_truncated_dir(make_h(tmp_path), d)
    assert os.listdir(d) == ["new.txt"]


def test_rotate_max_bytes_drops_oldest(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_TRUNCATED_MAX_BYTES", "25")
    d = str(tmp_path)
    _mk(d, "a.txt", size=20, age=30)
    _mk(d, "b.txt", size=20, age=20)
    ot.rotate_truncated_dir(make_h(tmp_path), d)
    assert os.listdir(d) == ["b.txt"]


def test_rotate_ignores_non_txt(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_TRUNCATED_MAX_AGE_S", "1")
    d = str(tmp_path)
    _mk(d, "keep.log", age=1000)
    ot.rotate_truncated_dir(make_h(tmp_path), d)
    assert os.listdir(d) == ["keep.log"]


def test_rotate_bad_env_and_missing_dir_swallowed(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_TRUNCATED_MAX_FILES", "notint")
    assert ot.rotate_truncated_dir(make_h(tmp_path), str(tmp_path / "nope")) is None


# ---------- save ----------
def test_save_names_by_sha_and_creates_dir(tmp_path):
    h = make_h(tmp_path)
    p = ot.save_truncated_output(h, "hello")
    exp = hashlib.sha256(b"hello").hexdigest()[:16]
    assert p == os.path.join(str(tmp_path), "out", "truncated", exp + ".txt")
    assert open(p).read() == "hello"
    assert (os.stat(p).st_mode & 0o777) == 0o600


def test_save_idempotent_same_content(tmp_path):
    h = make_h(tmp_path)
    assert ot.save_truncated_output(h, "same") == ot.save_truncated_output(h, "same")
    assert len(os.listdir(os.path.dirname(ot.save_truncated_output(h, "same")))) == 1


def test_save_redacts_before_write(tmp_path):
    h = make_h(tmp_path, _redact_secrets=lambda t: t.replace("SECRET", "***"))
    p = ot.save_truncated_output(h, "key=SECRET")
    assert open(p).read() == "key=***"


def test_save_redact_failure_returns_empty(tmp_path):
    def boom(t):
        raise RuntimeError("x")
    h = make_h(tmp_path, _redact_secrets=boom)
    assert ot.save_truncated_output(h, "abc") == ""
    assert not (tmp_path / "out").exists()


def test_save_non_str_coerced(tmp_path):
    p = ot.save_truncated_output(make_h(tmp_path), 12345)
    assert open(p).read() == "12345"


def test_save_caps_at_2mb(tmp_path):
    p = ot.save_truncated_output(make_h(tmp_path), "a" * (2 * 1024 * 1024 + 50))
    data = open(p).read()
    assert data.endswith("[... truncated at 2MB; 50 chars not saved ...]")
    assert data.startswith("a" * 100)


def test_save_uses_env_dir_and_rotates(tmp_path, monkeypatch):
    d = tmp_path / "custom"
    monkeypatch.setenv("GAMA_TRUNCATED_DIR", str(d))
    calls = []
    h = make_h(tmp_path)
    h._rotate_truncated_dir = lambda x: calls.append(x)
    p = ot.save_truncated_output(h, "data")
    assert os.path.dirname(p) == str(d)
    assert calls == [str(d)]


def test_save_write_error_returns_empty_no_tmp(tmp_path, monkeypatch):
    d = tmp_path / "ro"
    monkeypatch.setenv("GAMA_TRUNCATED_DIR", str(d))
    h = make_h(tmp_path)
    real_replace = os.replace

    def bad_replace(a, b):
        raise OSError("nope")
    h.os = SimpleNamespace(**{k: getattr(os, k) for k in
                              ("makedirs", "chmod", "path", "getpid", "unlink", "environ")}, replace=bad_replace)
    assert ot.save_truncated_output(h, "zzz") == ""
    assert [n for n in os.listdir(d) if n.endswith(".tmp")] == []
    assert real_replace is os.replace


# ---------- raw json ----------
@pytest.mark.parametrize("s", ['{"a": 1}', "[1,2]", '  \n{"a":[1]}'])
def test_raw_json_true(tmp_path, s):
    assert ot.looks_like_raw_json(make_h(tmp_path), s) is True


@pytest.mark.parametrize("s", ["", None, "plain", '"str"', "123", '{"a":', 'x {"a":1}', '{"a":1} tail'])
def test_raw_json_false(tmp_path, s):
    assert ot.looks_like_raw_json(make_h(tmp_path), s) is False


def test_raw_json_too_big_false(tmp_path):
    s = "[" + "1," * 2600000 + "1]"
    assert ot.looks_like_raw_json(make_h(tmp_path), s) is False


# ---------- truncate_middle ----------
def test_middle_small_unchanged(tmp_path):
    assert ot.truncate_middle(make_h(tmp_path), "abc", 10) == "abc"


def test_middle_nonpositive_cap_unchanged(tmp_path):
    assert ot.truncate_middle(make_h(tmp_path), "abc", 0) == "abc"


def test_middle_non_str_coerced(tmp_path):
    assert ot.truncate_middle(make_h(tmp_path), 42, 100) == "42"


def test_middle_bad_cap_defaults_200000(tmp_path):
    t = "a" * 100
    assert ot.truncate_middle(make_h(tmp_path), t, "bad") == t


def test_middle_preserves_head_tail_and_cap(tmp_path):
    t = "HEAD" + "m" * 5000 + "TAIL"
    out = ot.truncate_middle(make_h(tmp_path), t, 500)
    assert len(out) <= 500
    assert out.startswith("HEAD")
    assert out.endswith("TAIL")
    assert "TRUNCATED" in out and "omitted" in out
    assert "full output saved:" in out


def test_middle_saves_full_file(tmp_path):
    t = "H" + "m" * 5000 + "T"
    out = ot.truncate_middle(make_h(tmp_path), t, 500)
    path = out.split("full output saved: ")[1].split(" ...]")[0]
    assert open(path).read() == t


def test_middle_save_false_no_file(tmp_path):
    t = "H" + "m" * 5000 + "T"
    out = ot.truncate_middle(make_h(tmp_path), t, 500, save=False)
    assert "full output not saved" in out
    assert len(out) <= 500
    assert not (tmp_path / "out").exists()


def test_middle_save_failure_marker_not_saved(tmp_path):
    h = make_h(tmp_path, _save_truncated_output=lambda t: "")
    out = ot.truncate_middle(h, "x" * 3000, 400)
    assert "full output not saved" in out and len(out) <= 400


def test_middle_omitted_count_consistent(tmp_path):
    t = "".join(chr(97 + i % 26) for i in range(3000))
    out = ot.truncate_middle(make_h(tmp_path), t, 600, save=False)
    n = int(out.split("TRUNCATED ")[1].split(" chars")[0])
    marker_start = out.index("\n[... TRUNCATED")
    marker_end = out.index(" ...]\n", marker_start) + len(" ...]\n")
    kept = marker_start + (len(out) - marker_end)
    assert kept + n == len(t)


def test_middle_tiny_cap_hard_capped(tmp_path):
    out = ot.truncate_middle(make_h(tmp_path), "x" * 1000, 20, save=False)
    assert len(out) <= 20


def test_middle_disabled_old_behavior(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_TRUNCATE_MIDDLE", "0")
    out = ot.truncate_middle(make_h(tmp_path), "a" * 100, 10)
    assert out == "a" * 10 + "\n... [TRUNCATED 90 chars]"
    assert not (tmp_path / "out").exists()


def test_middle_internal_error_falls_back(tmp_path):
    def boom(t):
        raise RuntimeError
    h = make_h(tmp_path, _save_truncated_output=boom)
    assert ot.truncate_middle(h, "a" * 100, 10) == "a" * 10 + "\n... [TRUNCATED 90 chars]"


# ---------- truncate ----------
def test_truncate_small_str_unchanged(tmp_path):
    assert ot.truncate(make_h(tmp_path), "short", 2000) == "short"


def test_truncate_non_str_small(tmp_path):
    assert ot.truncate(make_h(tmp_path), 5, 10) == "5"


def test_truncate_small_dict_is_json(tmp_path):
    assert ot.truncate(make_h(tmp_path), {"a": 1}, 100) == '{"a": 1}'


def test_truncate_large_dict_valid_json(tmp_path):
    d = {"k%d" % i: "v" * 50 for i in range(100)}
    out = ot.truncate(make_h(tmp_path), d, 600)
    j = json.loads(out)
    assert j["truncated"] is True and j["orig_chars"] > 600
    assert len(j["keys"]) == 25 and "preview" in j
    assert len(out) <= 600 or "tail" not in j


def test_truncate_large_list_no_keys(tmp_path):
    out = ot.truncate(make_h(tmp_path), list(range(2000)), 500)
    j = json.loads(out)
    assert j["truncated"] is True and "keys" not in j


def test_truncate_unserializable_dict_uses_str(tmp_path):
    d = {"a": object()}
    out = ot.truncate(make_h(tmp_path), d, 10)
    assert json.loads(out)["truncated"] is True


def test_truncate_large_str_middle_no_file(tmp_path):
    s = "HEAD" + "m" * 5000 + "TAIL"
    out = ot.truncate(make_h(tmp_path), s, 500)
    assert out.startswith("HEAD") and out.endswith("TAIL")
    assert len(out) <= 500
    assert "full output not saved" in out
    assert not (tmp_path / "out").exists()


def test_truncate_min_n_200(tmp_path):
    out = ot.truncate(make_h(tmp_path), "x" * 1000, 50)
    assert 50 < len(out) <= 200


def test_truncate_disabled_legacy_format(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_TRUNCATE_MIDDLE", "0")
    s = "a" * 1000
    out = ot.truncate(make_h(tmp_path), s, 500)
    assert "...[skraceno " in out
    assert out.startswith("a" * 300)


def test_truncate_error_fallback(tmp_path):
    def boom():
        raise RuntimeError
    h = make_h(tmp_path, _truncate_middle_enabled=boom)
    assert ot.truncate(h, "a" * 1000, 500) == "a" * 500 + "...[skraceno]"


def test_truncate_calls_middle_with_save_false(tmp_path):
    seen = {}

    def fake(t, c, save=True):
        seen.update(t=t, c=c, save=save)
        return "R"
    h = make_h(tmp_path, _truncate_middle=fake)
    assert ot.truncate(h, "z" * 1000, 500) == "R"
    assert seen == {"t": "z" * 1000, "c": 500, "save": False}


# ---------- harness wrappers ----------
def test_wrapper_enabled(monkeypatch):
    monkeypatch.setenv("GAMA_TRUNCATE_MIDDLE", "off")
    assert g._truncate_middle_enabled() is False
    monkeypatch.delenv("GAMA_TRUNCATE_MIDDLE")
    assert g._truncate_middle_enabled() is True


def test_wrapper_out_dir(monkeypatch):
    monkeypatch.setenv("GAMA_TRUNCATED_DIR", "/tmp/zz")
    assert g._truncated_out_dir() == "/tmp/zz"
    monkeypatch.delenv("GAMA_TRUNCATED_DIR")
    assert g._truncated_out_dir() == os.path.join(g.DATA_DIR, "out", "truncated")


def test_wrapper_rotate(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_TRUNCATED_MAX_FILES", "1")
    d = str(tmp_path)
    _mk(d, "a.txt", age=20)
    _mk(d, "b.txt", age=10)
    g._rotate_truncated_dir(d)
    assert os.listdir(d) == ["b.txt"]


def test_wrapper_save_and_redact(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_TRUNCATED_DIR", str(tmp_path))
    monkeypatch.setattr(g, "_redact_secrets", lambda t: t.replace("S3", "###"))
    p = g._save_truncated_output("a S3 b")
    assert os.path.dirname(p) == str(tmp_path)
    assert open(p).read() == "a ### b"


def test_wrapper_raw_json():
    assert g._looks_like_raw_json('{"a":1}') is True
    assert g._looks_like_raw_json("nope") is False


def test_wrapper_truncate_middle_forwards_save(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_TRUNCATED_DIR", str(tmp_path))
    t = "H" + "m" * 3000 + "T"
    out = g._truncate_middle(t, 400)
    assert "full output saved:" in out and len(out) <= 400
    assert len(list(tmp_path.glob("*.txt"))) == 1
    out2 = g._truncate_middle(t + "x", 400, save=False)
    assert "full output not saved" in out2
    assert len(list(tmp_path.glob("*.txt"))) == 1


def test_wrapper_delegation_kwargs(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "_truncate_middle_core",
                        lambda h, text, cap, save=True: calls.append((h, text, cap, save)) or "ok")
    assert g._truncate_middle("t", 5, save=False) == "ok"
    assert g._truncate_middle("t", 5) == "ok"
    assert calls[0][1:] == ("t", 5, False) and calls[1][1:] == ("t", 5, True)
    assert calls[0][0] is g


def test_wrapper_truncate_forwards_n(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "_truncate_core", lambda h, s, n=2000: calls.append((h, s, n)) or "ok")
    assert g._truncate("s", n=77) == "ok"
    assert g._truncate("s") == "ok"
    assert calls[0][1:] == ("s", 77) and calls[1][1:] == ("s", 2000)
    assert calls[0][0] is g


def test_wrapper_truncate_end_to_end(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_TRUNCATED_DIR", str(tmp_path))
    assert g._truncate("small", 100) == "small"
    out = g._truncate("A" + "m" * 5000 + "Z", 300)
    assert out.startswith("A") and out.endswith("Z") and len(out) <= 300
    assert list(tmp_path.iterdir()) == []
    js = json.loads(g._truncate({"a": "x" * 5000}, 300))
    assert js["truncated"] is True
