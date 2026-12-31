"""Offline characterization tests for gama_pm_fallback.pm_fallback and the harness wrapper."""
import json as _json
import os
import socket
import sys
import time
import types

import pytest

import gama_pm_fallback as M


class FakeHarness:
    def __init__(self, tmp_path):
        self.logs = []
        self.chat_calls = []
        self.chat_result = {"message": {"content": "FILE: a.py\nOLD:\nx\nNEW:\ny\n"}}
        self.chat_exc = None
        self.multipatch_calls = []
        self.multipatch_result = None
        self.bench_path = str(tmp_path / "bench_missing.json")
        self.json = _json
        self.os = os
        self.time = time

    def _bench_tasks_path(self):
        return self.bench_path

    def _multipatch_select(self, *a):
        self.multipatch_calls.append(a)
        return self.multipatch_result

    def llm_chat(self, messages, **kw):
        self.chat_calls.append((messages, kw))
        if self.chat_exc:
            raise self.chat_exc
        return self.chat_result

    def log(self, msg, *a):
        self.logs.append((msg,) + a)


@pytest.fixture
def env(tmp_path, monkeypatch):
    h = FakeHarness(tmp_path)
    proj = tmp_path / "proj"
    proj.mkdir()
    state = {"parsed": [("a.py", "x", "y")], "applied": (["a.py"], []),
             "tests": [], "plan_args": None, "apply_args": None, "tests_args": None}

    pm = types.ModuleType("gama_patch_mode")

    def plan_block(repo, test_rel, issue, limit=3):
        state["plan_args"] = (repo, test_rel, issue, limit)
        return "PLANBLOCK"

    pm.plan_block = plan_block
    pm.parse_blocks = lambda s: state["parsed"]

    def apply_blocks(repo, blocks):
        state["apply_args"] = (repo, blocks)
        return state["applied"]

    pm.apply_blocks = apply_blocks
    tbi = types.ModuleType("gama_tests_by_issue")

    def tests_for_issue(repo, issue, k=3):
        state["tests_args"] = (repo, issue, k)
        return state["tests"]

    tbi.tests_for_issue = tests_for_issue
    monkeypatch.setitem(sys.modules, "gama_patch_mode", pm)
    monkeypatch.setitem(sys.modules, "gama_tests_by_issue", tbi)

    def no_conn(*a, **k):
        raise OSError("down")

    monkeypatch.setattr(socket, "create_connection", no_conn)  # force cloud path
    for k in ("GAMA_PM_FALLBACK", "GAMA_PM_CLOUD", "GAMA_PM_SAMPLES", "GAMA_PM_MODEL",
              "GAMA_PM_CLOUD_MODEL", "GAMA_PM_T", "GAMA_PM_OLLAMA"):
        monkeypatch.delenv(k, raising=False)
    return h, str(proj), state


def test_disabled_by_env(env, monkeypatch):
    h, proj, _ = env
    for v in ("0", "false", "OFF", " no "):
        monkeypatch.setenv("GAMA_PM_FALLBACK", v)
        assert M.pm_fallback(h, "t", proj) is None
    assert h.chat_calls == []


@pytest.mark.parametrize("proj", [None, "", "/nonexistent/dir/xyz"])
def test_empty_or_non_project(env, proj):
    h, _, _ = env
    assert M.pm_fallback(h, "t", proj) is None
    assert h.chat_calls == []


def test_project_is_file_not_dir(env, tmp_path):
    h, _, _ = env
    f = tmp_path / "f.txt"
    f.write_text("x")
    assert M.pm_fallback(h, "t", str(f)) is None


def test_cloud_disabled_preflight_skips(env, monkeypatch):
    h, proj, _ = env
    monkeypatch.setenv("GAMA_PM_CLOUD", "off")
    assert M.pm_fallback(h, "t", proj) is None
    assert any("PM_PREFLIGHT_V1" in l[0] for l in h.logs)
    assert h.chat_calls == []


def test_cloud_success_shape(env, monkeypatch):
    h, proj, st = env
    st["applied"] = (["a.py", "b.py"], ["e1", "e2", "e3", "e4"])
    monkeypatch.setenv("GAMA_PM_CLOUD_MODEL", "cm")
    monkeypatch.setenv("GAMA_PM_T", "12")
    r = M.pm_fallback(h, "issue text", proj)
    assert r["ok"] is True and r["_pm_fallback"] is True
    assert r["say"] == "Patch-mode fix applied: a.py, b.py"
    assert r["steps"] == 1 and r["engine"] == "patch_mode"
    assert r["trajectory"] == [{"tool": "pm_apply", "args": {"files": ["a.py", "b.py"]}, "ok": True}]
    assert r["pm"] == {"model": "gama-ft", "applied": ["a.py", "b.py"], "errors": ["e1", "e2", "e3"]}
    msgs, kw = h.chat_calls[0]
    assert kw == {"model": "cm", "timeout": 12.0}
    assert msgs[1] == {"role": "user", "content": "PLANBLOCK"}
    assert msgs[0]["role"] == "system"
    assert st["plan_args"] == (proj, "", "issue text", 3)
    assert st["apply_args"] == (proj, st["parsed"])
    assert any("PM_CLOUD_FALLBACK_V1" in l[0] for l in h.logs)
    assert any("PM_FALLBACK_V1: 2 blok" in l[0] for l in h.logs)


def test_model_env_reported(env, monkeypatch):
    h, proj, _ = env
    monkeypatch.setenv("GAMA_PM_MODEL", "mymodel")
    assert M.pm_fallback(h, "t", proj)["pm"]["model"] == "mymodel"


def test_default_cloud_model_and_timeout(env):
    h, proj, _ = env
    M.pm_fallback(h, "t", proj)
    assert h.chat_calls[0][1] == {"model": "deepseek/deepseek-flash", "timeout": 90.0}


@pytest.mark.parametrize("res", [{"message": {"content": ""}}, {"message": {"content": "  \n"}}, {}, {"message": None}])
def test_llm_empty(env, res):
    h, proj, st = env
    h.chat_result = res
    assert M.pm_fallback(h, "t", proj) is None
    assert st["apply_args"] is None


def test_llm_exception_returns_none(env):
    h, proj, st = env
    h.chat_exc = RuntimeError("boom")
    assert M.pm_fallback(h, "t", proj) is None
    assert st["apply_args"] is None


def test_no_blocks_parsed(env):
    h, proj, st = env
    st["parsed"] = []
    assert M.pm_fallback(h, "t", proj) is None
    assert st["apply_args"] is None


def test_apply_nothing_logs_warn_and_truncates(env):
    h, proj, st = env
    st["applied"] = ([], "E" * 500)
    assert M.pm_fallback(h, "t", proj) is None
    msg = [l for l in h.logs if "nijesu primijenjeni" in l[0]][0]
    assert msg[1] == "warn"
    assert msg[0].count("E") == 120


def test_exception_in_pipeline_returns_none(env):
    h, proj, st = env

    def bad(repo, blocks):
        raise ValueError("x" * 300)

    sys.modules["gama_patch_mode"].apply_blocks = bad
    assert M.pm_fallback(h, "t", proj) is None
    msg = [l for l in h.logs if "greska" in l[0]][0]
    assert msg[1] == "warn" and len(msg[0]) < 160


def test_applied_files_log_truncated(env):
    h, proj, st = env
    files = ["f%03d.py" % i for i in range(60)]
    st["applied"] = (files, [])
    r = M.pm_fallback(h, "t", proj)
    assert r["pm"]["applied"] == files
    assert r["say"] == "Patch-mode fix applied: " + ", ".join(files)
    logmsg = [l[0] for l in h.logs if l[0].startswith("PM_FALLBACK_V1: 60")][0]
    assert len(logmsg) < 200


def test_tests_for_issue_tuple_and_str(env):
    h, proj, st = env
    st["tests"] = [(0.9, "tests/test_x.py")]
    M.pm_fallback(h, "issue", proj)
    assert st["plan_args"][1] == "tests/test_x.py"
    assert st["tests_args"] == (proj, "issue", 2)
    st["tests"] = ["tests/test_y.py"]
    M.pm_fallback(h, "issue", proj)
    assert st["plan_args"][1] == "tests/test_y.py"


def test_text_none_coerced(env):
    h, proj, st = env
    M.pm_fallback(h, None, proj)
    assert st["plan_args"][2] == ""
    assert st["tests_args"][1] == ""


def test_f2p_from_bench_with_sid(env, tmp_path):
    h, proj, st = env
    bench = tmp_path / "bench.json"
    bench.write_text(_json.dumps([
        {"instance_id": "other__1", "FAIL_TO_PASS": _json.dumps(["tests/no.py"])},
        {"instance_id": "repo__42", "FAIL_TO_PASS": _json.dumps(["tests/yes.py::t"])}]))
    h.bench_path = str(bench)
    st["tests"] = [(1, "tests/heur.py")]
    M.pm_fallback(h, "t", proj, sid="swe-repo__42-run")
    assert st["plan_args"][1] == "tests/yes.py::t"
    assert st["tests_args"] is None
    assert any("PM_F2P_V1: koristim" in l[0] for l in h.logs)


def test_f2p_ignored_without_swe_sid_or_missing_bench(env, tmp_path):
    h, proj, st = env
    st["tests"] = [(1, "tests/heur.py")]
    M.pm_fallback(h, "t", proj, sid="other-1")
    assert st["plan_args"][1] == "tests/heur.py"
    M.pm_fallback(h, "t", proj, sid="swe-repo__42")  # bench file missing
    assert st["plan_args"][1] == "tests/heur.py"


def test_f2p_empty_list_falls_back(env, tmp_path):
    h, proj, st = env
    bench = tmp_path / "b.json"
    bench.write_text(_json.dumps([{"instance_id": "r__1", "FAIL_TO_PASS": "[]"}]))
    h.bench_path = str(bench)
    st["tests"] = [(1, "tests/heur.py")]
    M.pm_fallback(h, "t", proj, sid="swe-r__1")
    assert st["plan_args"][1] == "tests/heur.py"


def test_f2p_corrupt_bench_logged_and_skipped(env, tmp_path):
    h, proj, st = env
    bench = tmp_path / "b.json"
    bench.write_text("not json")
    h.bench_path = str(bench)
    r = M.pm_fallback(h, "t", proj, sid="swe-r__1")
    assert r["ok"] is True
    assert any("PM_F2P_V1 skip" in l[0] for l in h.logs)


def test_multipatch_select_used_when_samples(env, monkeypatch):
    h, proj, st = env
    monkeypatch.setenv("GAMA_PM_SAMPLES", "3")
    h.multipatch_result = {"ok": True, "_multipatch": 1}
    r = M.pm_fallback(h, "txt", proj)
    assert r == {"ok": True, "_multipatch": 1}
    assert h.multipatch_calls == [("txt", proj, st["parsed"], "FILE: a.py\nOLD:\nx\nNEW:\ny\n", 3)]
    assert st["apply_args"] is None


def test_multipatch_none_falls_through_to_apply(env, monkeypatch):
    h, proj, st = env
    monkeypatch.setenv("GAMA_PM_SAMPLES", "2")
    r = M.pm_fallback(h, "t", proj)
    assert r["engine"] == "patch_mode"
    assert len(h.multipatch_calls) == 1


@pytest.mark.parametrize("v", ["1", "0", "abc", ""])
def test_samples_not_above_one_skips_multipatch(env, monkeypatch, v):
    h, proj, _ = env
    monkeypatch.setenv("GAMA_PM_SAMPLES", v)
    assert M.pm_fallback(h, "t", proj)["ok"] is True
    assert h.multipatch_calls == []


def test_ollama_path_when_reachable(env, monkeypatch):
    h, proj, st = env

    class Conn:
        def close(self):
            pass

    monkeypatch.setattr(socket, "create_connection", lambda *a, **k: Conn())
    seen = {}

    class Resp:
        def read(self):
            return _json.dumps({"message": {"content": "FILE"}}).encode()

    def urlopen(rq, timeout=None):
        seen["url"] = rq.full_url
        seen["body"] = _json.loads(rq.data.decode())
        seen["timeout"] = timeout
        return Resp()

    import urllib.request
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    monkeypatch.setenv("GAMA_PM_OLLAMA", "http://h:1234/")
    r = M.pm_fallback(h, "t", proj)
    assert r["ok"] is True
    assert h.chat_calls == []
    assert seen["url"] == "http://h:1234/api/chat"
    assert seen["body"]["model"] == "gama-ft" and seen["body"]["stream"] is False
    assert seen["body"]["messages"][1]["content"] == "PLANBLOCK"
    assert seen["body"]["options"] == {"temperature": 0.1, "num_predict": 900}
    assert seen["timeout"] == 90.0


def test_wrapper_forwards_sid(monkeypatch):
    try:
        import gama_harness as GH
    except Exception as e:  # heavy module; skip if not importable offline
        pytest.skip("gama_harness not importable: %r" % (e,))
    seen = {}

    def core(harness, text, proj, sid=None):
        seen["a"] = (harness, text, proj, sid)
        return "R"

    monkeypatch.setattr(GH, "_pm_fallback_core", core)
    assert GH._pm_fallback("T", "P", sid="S1") == "R"
    assert seen["a"][0] is sys.modules[GH.__name__]
    assert seen["a"][1:] == ("T", "P", "S1")
    GH._pm_fallback("T", "P")
    assert seen["a"][3] is None
