"""Offline characterization tests for gama_turn_log_write.turn_log_write and harness wrapper g._turn_log_write."""
import json as _json
import os as _os
import time as _time
import types

import pytest

import gama_turn_log_write as tlw
import gama_harness as g


def _ns(tmp_path, **over):
    d = dict(DATA_DIR=str(tmp_path), json=_json, os=_os, time=_time)
    d.update(over)
    return types.SimpleNamespace(**d)


@pytest.fixture
def log(tmp_path, monkeypatch):
    p = tmp_path / "t" / "turns.jsonl"
    monkeypatch.setenv("GAMA_TURN_LOG", "1")
    monkeypatch.setenv("GAMA_TURN_LOG_PATH", str(p))
    return p


def _recs(p):
    return [_json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()]


@pytest.mark.parametrize("v", ["1", "true", "TRUE", " on ", "Yes"])
def test_enabled_values(tmp_path, monkeypatch, v):
    p = tmp_path / "a.jsonl"
    monkeypatch.setenv("GAMA_TURN_LOG", v)
    monkeypatch.setenv("GAMA_TURN_LOG_PATH", str(p))
    tlw.turn_log_write(_ns(tmp_path), "s", {"ok": True})
    assert len(_recs(p)) == 1


@pytest.mark.parametrize("v", ["0", "", "false", "off", "no", "2"])
def test_disabled_values(tmp_path, monkeypatch, v):
    p = tmp_path / "a.jsonl"
    monkeypatch.setenv("GAMA_TURN_LOG", v)
    monkeypatch.setenv("GAMA_TURN_LOG_PATH", str(p))
    tlw.turn_log_write(_ns(tmp_path), "s", {"ok": True})
    assert not p.exists()


def test_default_disabled_when_unset(tmp_path, monkeypatch):
    monkeypatch.delenv("GAMA_TURN_LOG", raising=False)
    monkeypatch.delenv("GAMA_TURN_LOG_PATH", raising=False)
    tlw.turn_log_write(_ns(tmp_path), "s", {})
    assert not (tmp_path / "out").exists()


def test_default_path_under_data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_TURN_LOG", "1")
    monkeypatch.delenv("GAMA_TURN_LOG_PATH", raising=False)
    tlw.turn_log_write(_ns(tmp_path), "s", {"ok": True})
    assert len(_recs(tmp_path / "out" / "turns.jsonl")) == 1


def test_non_dict_out(log, tmp_path):
    tlw.turn_log_write(_ns(tmp_path), "s", "garbage", wall_ms=5)
    r = _recs(log)[0]
    assert r["ok"] is False and r["tools"] == [] and r["tool_calls"] == 0
    assert r["stop_reason"] == "error" and r["wall_ms"] == 5 and r["tokens"] is None
    assert "usage" not in r


def test_fields_and_tools(log, tmp_path):
    out = {
        "ok": True, "verified": 1, "gate": "g", "engine": "e", "st": "S", "steps": "3",
        "trajectory": [{"tool": "a"}, {"name": "b"}, {}, "x"], "say": "hello",
        "request_id": "rid", "tools_sent": ["x", "y"], "route": "r", "model": "m-out",
    }
    tlw.turn_log_write(_ns(tmp_path), "x" * 100, out, wall_ms="12", model="")
    r = _recs(log)[0]
    assert r["sid"] == "x" * 80
    assert r["ok"] and r["verified"] and r["gate"] == "g" and r["engine"] == "e"
    assert r["status"] == "S" and r["steps"] == 3
    assert r["tool_calls"] == 4 and r["tools"] == ["a", "b", ""]
    assert r["say_len"] == 5 and r["request_id"] == "rid"
    assert r["tools_sent"] == 2 and r["route"] == "r"
    assert r["model"] == "m-out" and r["wall_ms"] == 12
    assert r["stop_reason"] == "done" and isinstance(r["ts"], float)


def test_model_arg_overrides_and_truncates(log, tmp_path):
    tlw.turn_log_write(_ns(tmp_path), None, {"model": "o"}, model="m" * 200)
    r = _recs(log)[0]
    assert r["model"] == "m" * 120 and r["sid"] == ""


def test_tools_truncated_to_30(log, tmp_path):
    tr = [{"tool": "t%d" % i} for i in range(40)]
    tlw.turn_log_write(_ns(tmp_path), "s", {"trajectory": tr})
    r = _recs(log)[0]
    assert len(r["tools"]) == 30 and r["tool_calls"] == 40


@pytest.mark.parametrize("out,exp", [
    ({"timeout": 1}, "timeout"), ({"cap_bound": 1, "stopped": 1}, "timeout"),
    ({"stopped": 1}, "stopped"), ({"busy": 1, "ok": 1}, "busy"),
    ({"ok": 1}, "done"), ({}, "error"), ({"stop_reason": "custom", "ok": 1}, "custom"),
])
def test_stop_reason(log, tmp_path, out, exp):
    tlw.turn_log_write(_ns(tmp_path), "s", out)
    assert _recs(log)[0]["stop_reason"] == exp


def test_tools_sent_variants(log, tmp_path):
    ns = _ns(tmp_path)
    tlw.turn_log_write(ns, "s", {"tools_sent": 7})
    tlw.turn_log_write(ns, "s", {"tools_sent": "bad"})
    tlw.turn_log_write(ns, "s", {})
    assert [r["tools_sent"] for r in _recs(log)] == [7, 0, 0]


def test_usage_and_tokens(log, tmp_path):
    ns = _ns(tmp_path)
    tlw.turn_log_write(ns, "s", {"usage": {"total_tokens": 9, "prompt_tokens": 1, "junk": 2}})
    tlw.turn_log_write(ns, "s", {"usage": {"tokens": 4}})
    tlw.turn_log_write(ns, "s", {"usage": {"prompt_tokens": 3, "completion_tokens": 4, "cost_usd": 0.5}})
    tlw.turn_log_write(ns, "s", {"usage": {"prompt_tokens": "x"}})
    tlw.turn_log_write(ns, "s", {"usage": [1]})
    r = _recs(log)
    assert r[0]["tokens"] == 9 and r[0]["usage"] == {"prompt_tokens": 1, "total_tokens": 9}
    assert r[1]["tokens"] == 4
    assert r[2]["tokens"] == 7 and r[2]["usage"]["cost_usd"] == 0.5
    assert r[3]["tokens"] is None
    assert r[4]["tokens"] is None and "usage" not in r[4]


def test_append_multiple(log, tmp_path):
    ns = _ns(tmp_path)
    for i in range(3):
        tlw.turn_log_write(ns, "s%d" % i, {})
    assert [r["sid"] for r in _recs(log)] == ["s0", "s1", "s2"]


def test_unicode_not_escaped(log, tmp_path):
    tlw.turn_log_write(_ns(tmp_path), "čšž", {})
    assert "čšž" in log.read_text(encoding="utf-8")


def test_rotation_over_20mb(log, tmp_path):
    log.parent.mkdir(parents=True)
    with open(log, "wb") as f:
        f.truncate(20 * 1024 * 1024 + 1)
    tlw.turn_log_write(_ns(tmp_path), "s", {})
    assert _os.path.getsize(str(log) + ".1") == 20 * 1024 * 1024 + 1
    assert len(_recs(log)) == 1


def test_no_rotation_at_limit(log, tmp_path):
    log.parent.mkdir(parents=True)
    with open(log, "wb") as f:
        f.truncate(20 * 1024 * 1024)
    tlw.turn_log_write(_ns(tmp_path), "s", {})
    assert not _os.path.exists(str(log) + ".1")


def test_replace_error_swallowed_still_appends(log, tmp_path, monkeypatch):
    log.parent.mkdir(parents=True)
    log.write_text("old\n")
    monkeypatch.setattr(_os.path, "getsize", lambda p: 30 * 1024 * 1024)

    def boom(*a, **k):
        raise OSError("x")

    monkeypatch.setattr(_os, "replace", boom)
    tlw.turn_log_write(_ns(tmp_path), "s", {})
    lines = log.read_text().splitlines()
    assert lines[0] == "old" and _json.loads(lines[1])["sid"] == "s"


def test_makedirs_error_swallowed(tmp_path, monkeypatch):
    p = tmp_path / "ex" / "t.jsonl"
    p.parent.mkdir()
    monkeypatch.setenv("GAMA_TURN_LOG", "1")
    monkeypatch.setenv("GAMA_TURN_LOG_PATH", str(p))
    monkeypatch.setattr(_os, "makedirs", lambda *a, **k: (_ for _ in ()).throw(OSError("x")))
    tlw.turn_log_write(_ns(tmp_path), "s", {})
    assert len(_recs(p)) == 1


def test_open_error_swallowed(tmp_path, monkeypatch):
    # path is a directory -> open() fails
    d = tmp_path / "dir"
    d.mkdir()
    monkeypatch.setenv("GAMA_TURN_LOG", "1")
    monkeypatch.setenv("GAMA_TURN_LOG_PATH", str(d))
    assert tlw.turn_log_write(_ns(tmp_path), "s", {}) is None


def test_write_error_swallowed(log, tmp_path):
    class BadJson:
        @staticmethod
        def dumps(*a, **k):
            raise ValueError("no")

    assert tlw.turn_log_write(_ns(tmp_path, json=BadJson), "s", {}) is None
    assert not log.exists() or log.read_text() == ""


def test_missing_harness_attrs_raises_before_try():
    with pytest.raises(AttributeError):
        tlw.turn_log_write(types.SimpleNamespace(), "s", {})


def test_bad_wall_ms_swallowed(log, tmp_path):
    assert tlw.turn_log_write(_ns(tmp_path), "s", {}, wall_ms="abc") is None
    assert not log.exists()


def test_wrapper_defaults(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "_turn_log_write_core", lambda *a, **k: calls.append((a, k)))
    g._turn_log_write("sid", {"a": 1})
    (a, k), = calls
    assert a[0] is g and a[1:] == ("sid", {"a": 1})
    assert k == {"wall_ms": 0, "model": ""}


def test_wrapper_keyword_forwarding(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "_turn_log_write_core", lambda *a, **k: calls.append((a, k)) or "R")
    assert g._turn_log_write("s", {}, 42, model="mm") == "R"
    assert calls[0][1] == {"wall_ms": 42, "model": "mm"}


def test_wrapper_end_to_end(log, monkeypatch):
    monkeypatch.setattr(g, "DATA_DIR", str(log.parent))
    g._turn_log_write("sid", {"ok": True}, 7, model="mx")
    r = _recs(log)[0]
    assert r["sid"] == "sid" and r["wall_ms"] == 7 and r["model"] == "mx"
