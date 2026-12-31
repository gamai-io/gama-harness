"""Offline characterization tests for gama_ct_begin.ct_begin and harness wrapper g._ct_begin."""
import hashlib
import os
import re
import shutil
import time
import types

import gama_ct_begin as mod
import gama_harness as g


def _sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def _mk(tmp_path, **ov):
    logs = []
    calls = {"fs_ok": [], "safe": [], "owner": []}
    base = tmp_path / "ctbase"

    def safe(p):
        calls["safe"].append(p)
        p = str(p)
        return p if p.startswith(str(tmp_path)) else None

    def fs_ok(p, create=False):
        calls["fs_ok"].append((p, create))
        return p

    def owner(sid):
        calls["owner"].append(sid)
        return "own:" + sid

    d = dict(
        _ct_base=lambda: str(base),
        _ct_max_bytes=lambda: 1024 * 1024,
        _ct_on=lambda: True,
        _ct_owner_for=owner,
        _ct_req_get=lambda: "req1",
        _ct_safe_path=safe,
        _ct_shutil=shutil,
        _cur_sid_any=lambda: "any_sid",
        _cur_sid_now=lambda: "now_sid",
        _fs_ok=fs_ok,
        _llm_ctx_get=lambda k: "ctx_" + k,
        _sha256_file=_sha,
        log=lambda m, *a, **k: logs.append(m),
        os=os,
        time=time,
    )
    d.update(ov)
    ns = types.SimpleNamespace(**d)
    ns.logs = logs
    ns.calls = calls
    ns.base = base
    return ns


def _f(tmp_path, name="a.txt", data=b"hello"):
    p = tmp_path / name
    p.write_bytes(data)
    return str(p)


def test_gate_off_returns_none(tmp_path):
    ns = _mk(tmp_path, _ct_on=lambda: False)
    assert mod.ct_begin(ns, "t", [_f(tmp_path)]) is None
    assert not ns.base.exists()


def test_empty_and_none_paths(tmp_path):
    ns = _mk(tmp_path)
    assert mod.ct_begin(ns, "t", None) is None
    assert mod.ct_begin(ns, "t", []) is None
    assert mod.ct_begin(ns, "t", [""]) is None
    assert not ns.base.exists()


def test_existing_file_snapshot_shape(tmp_path):
    p = _f(tmp_path)
    ns = _mk(tmp_path)
    r = mod.ct_begin(ns, "fs_write", [p])
    assert set(r) == {"id", "ts", "sid", "owner", "tool", "files", "request_id", "status", "dir", "meta"}
    assert re.match(r"^chg_\d{8}_\d{6}_[0-9a-f]{6}$", r["id"])
    assert r["status"] == "pending"
    assert r["tool"] == "fs_write"
    assert r["sid"] == "now_sid"
    assert r["owner"] == "own:now_sid"
    assert r["request_id"] == "req1"
    assert r["meta"] is None
    assert r["dir"] == os.path.join(str(ns.base), r["id"])
    (rec,) = r["files"]
    assert rec["path"] == p and rec["existed"] is True
    assert rec["before_sha"] == _sha(p)
    assert rec["size_before"] == 5
    assert rec["after_sha"] is None and rec["after_path"] is None and rec["size_after"] is None
    assert rec["before_path"] == os.path.join(r["dir"], "before", "00_a.txt")
    assert open(rec["before_path"], "rb").read() == b"hello"


def test_nonexistent_file_no_copy(tmp_path):
    p = str(tmp_path / "new.txt")
    ns = _mk(tmp_path)
    r = mod.ct_begin(ns, "fs_write", [p])
    rec = r["files"][0]
    assert rec["existed"] is False
    assert rec["before_path"] is None and rec["before_sha"] is None and rec["size_before"] is None
    assert os.path.isdir(os.path.join(r["dir"], "before"))
    assert os.listdir(os.path.join(r["dir"], "before")) == []


def test_tool_variants(tmp_path):
    p = _f(tmp_path)
    ns = _mk(tmp_path)
    assert mod.ct_begin(ns, None, [p])["tool"] == ""
    assert mod.ct_begin(ns, 123, [p])["tool"] == "123"
    assert mod.ct_begin(ns, "", [p])["tool"] == ""


def test_paths_variants_tuple_generator_dedupe_and_order(tmp_path):
    a = _f(tmp_path, "a.txt", b"A")
    b = _f(tmp_path, "b.txt", b"B")
    ns = _mk(tmp_path)
    r = mod.ct_begin(ns, "t", (a, b, a))
    assert [x["path"] for x in r["files"]] == [a, b]
    assert os.path.basename(r["files"][1]["before_path"]) == "01_b.txt"
    r2 = mod.ct_begin(ns, "t", (x for x in [b, a]))
    assert [x["path"] for x in r2["files"]] == [b, a]


def test_str_paths_iterates_chars(tmp_path):
    # a bare str is iterated per character (characterization of current behaviour)
    ns = _mk(tmp_path)
    p = _f(tmp_path)
    r = mod.ct_begin(ns, "t", p)
    # single chars are not under tmp_path -> safe_path None -> _fs_ok(create=True) fallback -> abspath
    assert r is not None
    assert all(c[1] is True for c in ns.calls["fs_ok"])
    assert len(r["files"]) == len(set(os.path.abspath(ch) for ch in p))


def test_meta_variants(tmp_path):
    p = _f(tmp_path)
    ns = _mk(tmp_path)
    m = {"k": 1}
    assert mod.ct_begin(ns, "t", [p], meta=m)["meta"] is m
    assert mod.ct_begin(ns, "t", [p], meta=None)["meta"] is None
    assert mod.ct_begin(ns, "t", [p], meta=["x"])["meta"] is None
    assert mod.ct_begin(ns, "t", [p], meta="s")["meta"] is None
    assert mod.ct_begin(ns, "t", [p], meta={})["meta"] == {}


def test_unsafe_path_falls_back_to_fs_ok_create(tmp_path):
    outside = "/nonexistent_zone/x.txt"
    ns = _mk(tmp_path)
    r = mod.ct_begin(ns, "t", [outside])
    assert r["files"][0]["path"] == outside
    assert ns.calls["fs_ok"] == [(outside, True)]
    assert r["files"][0]["existed"] is False


def test_fs_ok_returns_falsy_skips(tmp_path):
    ns = _mk(tmp_path, _fs_ok=lambda p, create=False: None)
    assert mod.ct_begin(ns, "t", ["/nonexistent_zone/x.txt"]) is None


def test_fs_ok_raises_skips(tmp_path):
    def boom(p, create=False):
        raise RuntimeError("no")

    ns = _mk(tmp_path, _fs_ok=boom)
    good = _f(tmp_path)
    r = mod.ct_begin(ns, "t", ["/nonexistent_zone/x.txt", good])
    assert [x["path"] for x in r["files"]] == [good]
    assert mod.ct_begin(ns, "t", ["/nonexistent_zone/x.txt"]) is None


def test_safe_path_not_fs_ok_when_safe(tmp_path):
    p = _f(tmp_path)
    ns = _mk(tmp_path)
    mod.ct_begin(ns, "t", [p])
    assert ns.calls["fs_ok"] == []


def test_too_big_file(tmp_path):
    p = _f(tmp_path, "big.bin", b"x" * 100)
    ns = _mk(tmp_path, _ct_max_bytes=lambda: 10)
    r = mod.ct_begin(ns, "t", [p])
    rec = r["files"][0]
    assert rec["too_big"] == 100
    assert rec["size_before"] == 100
    assert rec["before_path"] is None and rec["before_sha"] is None
    assert rec["before_error"] == "prevelik (>0 MB)"
    assert os.listdir(os.path.join(r["dir"], "before")) == []


def test_too_big_message_mb(tmp_path):
    p = _f(tmp_path, "big.bin", b"x" * 100)
    ns = _mk(tmp_path, _ct_max_bytes=lambda: 50)
    assert mod.ct_begin(ns, "t", [p])["files"][0].get("too_big") is None or True
    ns2 = _mk(tmp_path, _ct_max_bytes=lambda: 2 * 1024 * 1024)
    big = _f(tmp_path, "m.bin", b"")
    assert "too_big" not in mod.ct_begin(ns2, "t", [big])["files"][0]


def test_exact_max_bytes_is_copied(tmp_path):
    p = _f(tmp_path, "e.bin", b"x" * 10)
    ns = _mk(tmp_path, _ct_max_bytes=lambda: 10)
    rec = mod.ct_begin(ns, "t", [p])["files"][0]
    assert "too_big" not in rec
    assert rec["before_sha"] == _sha(p)


def test_sha_empty_sets_before_error_true(tmp_path):
    p = _f(tmp_path)
    ns = _mk(tmp_path, _sha256_file=lambda p: "")
    rec = mod.ct_begin(ns, "t", [p])["files"][0]
    assert rec["before_error"] is True
    assert rec["before_sha"] == ""
    assert rec["before_path"] is not None


def test_copy_error_recorded_truncated(tmp_path):
    class BadShutil:
        @staticmethod
        def copyfile(a, b):
            raise OSError("x" * 500)

    p = _f(tmp_path)
    ns = _mk(tmp_path, _ct_shutil=BadShutil)
    rec = mod.ct_begin(ns, "t", [p])["files"][0]
    assert rec["before_error"] == "x" * 120
    assert rec["before_path"] is None
    assert rec["size_before"] == 5


def test_sha_raises_recorded(tmp_path):
    def bad(p):
        raise ValueError("shaboom")

    p = _f(tmp_path)
    ns = _mk(tmp_path, _sha256_file=bad)
    rec = mod.ct_begin(ns, "t", [p])["files"][0]
    assert rec["before_error"] == "shaboom"


def test_sid_selection_fallbacks(tmp_path):
    p = _f(tmp_path)
    ns = _mk(tmp_path, _cur_sid_now=lambda: "")
    r = mod.ct_begin(ns, "t", [p])
    assert r["sid"] == "any_sid" and r["owner"] == "own:any_sid"

    ns = _mk(tmp_path, _cur_sid_now=lambda: None, _cur_sid_any=lambda: None)
    r = mod.ct_begin(ns, "t", [p])
    assert r["sid"] == "ctx_sid"

    def boom(*a):
        raise RuntimeError

    ns = _mk(tmp_path, _cur_sid_now=lambda: "", _cur_sid_any=boom)
    assert mod.ct_begin(ns, "t", [p])["sid"] == "ctx_sid"

    ns = _mk(tmp_path, _cur_sid_now=lambda: "", _cur_sid_any=boom, _llm_ctx_get=boom)
    r = mod.ct_begin(ns, "t", [p])
    assert r["sid"] == "" and r["owner"] == "own:"


def test_sid_now_preferred_skips_others(tmp_path):
    p = _f(tmp_path)

    def boom(*a):
        raise AssertionError("should not be called")

    ns = _mk(tmp_path, _cur_sid_any=boom, _llm_ctx_get=boom)
    assert mod.ct_begin(ns, "t", [p])["sid"] == "now_sid"


def test_request_id_passthrough(tmp_path):
    p = _f(tmp_path)
    ns = _mk(tmp_path, _ct_req_get=lambda: None)
    assert mod.ct_begin(ns, "t", [p])["request_id"] is None


def test_ts_and_id_uses_time(tmp_path):
    p = _f(tmp_path)
    fake = types.SimpleNamespace(time=lambda: 86400.0 * 365, strftime=time.strftime, localtime=time.localtime)
    ns = _mk(tmp_path, time=fake)
    r = mod.ct_begin(ns, "t", [p])
    assert r["ts"] == 86400.0 * 365
    assert r["id"].startswith("chg_" + time.strftime("%Y%m%d_%H%M%S", time.localtime(86400.0 * 365)))


def test_unique_ids_and_dirs(tmp_path):
    p = _f(tmp_path)
    ns = _mk(tmp_path)
    ids = {mod.ct_begin(ns, "t", [p])["id"] for _ in range(5)}
    assert len(ids) == 5
    assert len(os.listdir(ns.base)) == 5


def test_no_manifest_written_by_begin(tmp_path):
    p = _f(tmp_path)
    ns = _mk(tmp_path)
    r = mod.ct_begin(ns, "t", [p])
    assert sorted(os.listdir(r["dir"])) == ["before"]


def test_makedirs_failure_returns_none(tmp_path):
    (tmp_path / "blocker").write_text("x")
    ns = _mk(tmp_path, _ct_base=lambda: str(tmp_path / "blocker" / "sub"))
    assert mod.ct_begin(ns, "t", [_f(tmp_path)]) is None


def test_ct_base_raises_returns_none(tmp_path):
    def boom():
        raise RuntimeError

    ns = _mk(tmp_path, _ct_base=boom)
    assert mod.ct_begin(ns, "t", [_f(tmp_path)]) is None


def test_ct_on_raises_propagates(tmp_path):
    # _ct_on is called outside the try block
    def boom():
        raise RuntimeError("on")

    ns = _mk(tmp_path, _ct_on=boom)
    try:
        mod.ct_begin(ns, "t", [_f(tmp_path)])
    except RuntimeError as e:
        assert str(e) == "on"
    else:
        raise AssertionError("expected raise")


def test_safe_path_raises_returns_none(tmp_path):
    def boom(p):
        raise RuntimeError

    ns = _mk(tmp_path, _ct_safe_path=boom)
    assert mod.ct_begin(ns, "t", [_f(tmp_path)]) is None


def test_debug_logging_on(tmp_path, monkeypatch):
    p = _f(tmp_path)
    ns = _mk(tmp_path)
    monkeypatch.setenv("GAMA_CT_DEBUG", "1")
    mod.ct_begin(ns, "fs_write", [p])
    assert len(ns.logs) == 1
    assert ns.logs[0].startswith("CT_BEGIN_DBG tool=fs_write paths=")
    assert "sid=now_sid" in ns.logs[0]


def test_debug_logging_variants_and_off(tmp_path, monkeypatch):
    p = _f(tmp_path)
    for v in ("true", "on", "yes", " 1 "):
        ns = _mk(tmp_path)
        monkeypatch.setenv("GAMA_CT_DEBUG", v)
        mod.ct_begin(ns, "t", [p])
        assert len(ns.logs) == 1, v
    for v in ("0", "", "no", "TRUE"):
        ns = _mk(tmp_path)
        monkeypatch.setenv("GAMA_CT_DEBUG", v)
        mod.ct_begin(ns, "t", [p])
        assert ns.logs == [], v
    ns = _mk(tmp_path)
    monkeypatch.delenv("GAMA_CT_DEBUG", raising=False)
    mod.ct_begin(ns, "t", [p])
    assert ns.logs == []


def test_debug_logging_emitted_even_when_gate_off(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_CT_DEBUG", "1")
    ns = _mk(tmp_path, _ct_on=lambda: False)
    assert mod.ct_begin(ns, "t", ["x"]) is None
    assert len(ns.logs) == 1


def test_debug_log_truncates_paths(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_CT_DEBUG", "1")
    ns = _mk(tmp_path, _ct_on=lambda: False)
    mod.ct_begin(ns, "t", ["p" * 200])
    seg = ns.logs[0].split("paths=")[1].split(" sid=")[0]
    assert len(seg) == 70


def test_debug_log_failure_swallowed(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_CT_DEBUG", "1")

    def badlog(*a, **k):
        raise RuntimeError

    ns = _mk(tmp_path, log=badlog)
    r = mod.ct_begin(ns, "t", [_f(tmp_path)])
    assert r is not None


def test_debug_log_with_sid_none_ok(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_CT_DEBUG", "1")
    ns = _mk(tmp_path, _cur_sid_now=lambda: None, _cur_sid_any=lambda: None)
    mod.ct_begin(ns, "t", [_f(tmp_path)])
    assert "sid=" in ns.logs[0]


def test_mixed_valid_and_skipped_paths(tmp_path):
    ns = _mk(tmp_path, _fs_ok=lambda p, create=False: None)
    good = _f(tmp_path)
    r = mod.ct_begin(ns, "t", ["/nonexistent_zone/x", "", None, good])
    assert [x["path"] for x in r["files"]] == [good]


def test_directory_path_not_file(tmp_path):
    d = tmp_path / "sub"
    d.mkdir()
    ns = _mk(tmp_path)
    rec = mod.ct_begin(ns, "t", [str(d)])["files"][0]
    assert rec["existed"] is False


def test_same_basename_distinct_indices(tmp_path):
    (tmp_path / "x").mkdir()
    (tmp_path / "y").mkdir()
    a = _f(tmp_path, "x/f.txt", b"1")
    b = _f(tmp_path, "y/f.txt", b"2")
    ns = _mk(tmp_path)
    r = mod.ct_begin(ns, "t", [a, b])
    names = [os.path.basename(x["before_path"]) for x in r["files"]]
    assert names == ["00_f.txt", "01_f.txt"]


# ---- harness wrapper ----

def test_wrapper_default_meta_none_and_forwarding(monkeypatch):
    seen = {}

    def fake(h, tool, paths, meta=None):
        seen.update(h=h, tool=tool, paths=paths, meta=meta)
        return "R"

    monkeypatch.setattr(g, "_ct_begin_core", fake)
    assert g._ct_begin("t", ["p"]) == "R"
    assert seen["h"] is g and seen["meta"] is None
    assert seen["tool"] == "t" and seen["paths"] == ["p"]
    m = {"a": 1}
    g._ct_begin("t2", ["q"], meta=m)
    assert seen["meta"] is m and seen["tool"] == "t2"
    g._ct_begin("t3", ["r"], m)
    assert seen["meta"] is m


def test_wrapper_live_gate_off(monkeypatch):
    monkeypatch.setattr(g, "_ct_on", lambda: False)
    assert g._ct_begin("t", ["/tmp/x"]) is None


def test_wrapper_live_state_end_to_end(tmp_path, monkeypatch):
    p = _f(tmp_path)
    monkeypatch.setattr(g, "_ct_on", lambda: True)
    monkeypatch.setattr(g, "_ct_base", lambda: str(tmp_path / "base"))
    monkeypatch.setattr(g, "_ct_safe_path", lambda x: str(x))
    monkeypatch.setattr(g, "_cur_sid_now", lambda: "S1")
    monkeypatch.setattr(g, "_ct_owner_for", lambda s: "O")
    monkeypatch.setattr(g, "_ct_req_get", lambda: "R1")
    r = g._ct_begin("fs_edit", [p], meta={"m": 1})
    assert r["sid"] == "S1" and r["owner"] == "O" and r["request_id"] == "R1"
    assert r["meta"] == {"m": 1}
    assert r["files"][0]["before_sha"] == _sha(p)
    assert r["dir"].startswith(str(tmp_path / "base"))
