"""Offline characterization tests for gama_vast_state_live.vast_state_live and harness wrapper g._vast_state_live."""
import json
import subprocess as real_subprocess
import sys
import types
import urllib

import pytest

import gama_harness as g
import gama_vast_state_live as mod

GPU = "NVIDIA RTX 4090, 24564 MiB, 1000 MiB, 23564 MiB"


def _txt(gpu=GPU, ollama='{"models":[{"name":"m1"}]}', vllm='{"data":[{"id":"a"},{"id":""},{"id":"b"}]}'):
    return f"{gpu}\n__OLLAMA__\n{ollama}\n\n__VLLM__\n{vllm}\n"


class _Clock:
    def __init__(self, now=1000.0):
        self.now = now

    def time(self):
        return self.now


class _Sub:
    TimeoutExpired = real_subprocess.TimeoutExpired

    def __init__(self, stdout="", stderr="", rc=0, exc=None):
        self.stdout, self.stderr, self.rc, self.exc = stdout, stderr, rc, exc
        self.calls = []

    def run(self, cmd, **kw):
        self.calls.append((cmd, kw))
        if self.exc:
            raise self.exc
        return types.SimpleNamespace(stdout=self.stdout, stderr=self.stderr, returncode=self.rc)


class _Resp:
    def __init__(self, data):
        self.data = data

    def read(self):
        return self.data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _UR:
    def __init__(self, payload=None, exc=None):
        self.payload, self.exc = payload, exc
        self.requests = []
        self.timeouts = []

    def Request(self, url, data=None, headers=None):
        r = types.SimpleNamespace(url=url, data=data, headers=headers)
        self.requests.append(r)
        return r

    def urlopen(self, req, timeout=None):
        self.timeouts.append(timeout)
        if self.exc:
            raise self.exc
        p = self.payload
        if isinstance(p, (dict, list)):
            p = json.dumps(p)
        return _Resp(p.encode() if isinstance(p, str) else p)


def _ok_ur():
    return _UR({"results": {"nodev2": {"ok": True, "out": _txt()}}})


@pytest.fixture
def env(monkeypatch):
    def make(sub=None, ur=None, environ=None, cache=None, now=1000.0):
        sub = sub or _Sub(stdout=_txt())
        ur = ur or _ok_ur()
        stub = types.ModuleType("urllib.request")
        stub.Request, stub.urlopen = ur.Request, ur.urlopen
        monkeypatch.setitem(sys.modules, "urllib.request", stub)
        monkeypatch.setattr(urllib, "request", stub, raising=False)
        clock = _Clock(now)
        h = types.SimpleNamespace(
            _VAST_STATE_CACHE=cache if cache is not None else [0.0, {}],
            json=json,
            os=types.SimpleNamespace(environ=dict(environ or {})),
            subprocess=sub,
            time=clock,
        )
        return h, sub, ur, clock
    return make


def test_success_shapes(env):
    h, sub, ur, _ = env()
    out = mod.vast_state_live(h)
    node = {"gpu": GPU, "ollama": [{"name": "m1"}], "vllm": "a, b"}
    assert out == {
        "vast": dict(node, ssh_rc=0, err=""),
        "nodev2": dict(node, ok=True, err=""),
    }


def test_cache_updated(env):
    h, *_ = env(now=1234.5)
    out = mod.vast_state_live(h)
    assert h._VAST_STATE_CACHE[0] == 1234.5
    assert h._VAST_STATE_CACHE[1] is out


def test_cache_hit_no_calls(env):
    cached = {"vast": {"x": 1}}
    h, sub, ur, _ = env(cache=[990.0, cached])
    assert mod.vast_state_live(h) is cached
    assert sub.calls == [] and ur.requests == []


def test_cache_expired(env):
    h, sub, ur, _ = env(cache=[900.0, {"old": 1}])
    out = mod.vast_state_live(h)
    assert out != {"old": 1} and len(sub.calls) == 1 and len(ur.requests) == 1


def test_cache_boundary_exactly_60_expired(env):
    h, sub, _, _ = env(cache=[940.0, {"old": 1}])
    mod.vast_state_live(h)
    assert len(sub.calls) == 1


def test_cache_empty_value_not_hit(env):
    h, sub, _, _ = env(cache=[999.0, {}])
    mod.vast_state_live(h)
    assert len(sub.calls) == 1


def test_force_bypasses_cache(env):
    h, sub, _, _ = env(cache=[999.0, {"old": 1}])
    out = mod.vast_state_live(h, force=True)
    assert out != {"old": 1}
    assert h._VAST_STATE_CACHE[1] is out
    assert len(sub.calls) == 1


def test_ssh_command_and_env(env):
    h, sub, _, _ = env(environ={"GAMA_VAST_SSH_KEY": "/k", "GAMA_VAST_SSH_PORT": "2222", "GAMA_VAST_SSH_HOST": "root@h"})
    mod.vast_state_live(h)
    cmd, kw = sub.calls[0]
    assert cmd[:6] == ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=6", "-i"]
    assert cmd[6:10] == ["/k", "-p", "2222", "root@h"]
    assert "nvidia-smi" in cmd[10] and "__OLLAMA__" in cmd[10] and "__VLLM__" in cmd[10]
    assert kw == {"capture_output": True, "text": True, "timeout": 14}


def test_ssh_env_defaults(env):
    h, sub, _, _ = env()
    mod.vast_state_live(h)
    cmd = sub.calls[0][0]
    assert cmd[6:10] == ["", "-p", "22", "127.0.0.1"]


def test_fleet_request(env):
    h, _, ur, _ = env(environ={"GAMA_HC_TOKEN": "tk"})
    mod.vast_state_live(h)
    r = ur.requests[0]
    assert r.url == "http://127.0.0.1:7200/fleet"
    assert r.headers == {"Content-Type": "application/json"}
    body = json.loads(r.data)
    assert body["to"] == "nodev2" and body["tok"] == "tk"
    assert body["cmd"].startswith("shell nvidia-smi")
    assert ur.timeouts == [12]


def test_fleet_token_default_empty(env):
    h, _, ur, _ = env()
    mod.vast_state_live(h)
    assert json.loads(ur.requests[0].data)["tok"] == ""


def test_ssh_nonzero_rc_error_truncated(env):
    h, *_ = env(sub=_Sub(stdout="", stderr="E" * 300, rc=255))
    v = mod.vast_state_live(h)["vast"]
    assert v["ssh_rc"] == 255 and v["err"] == "E" * 200
    assert v["gpu"] == "nema nvidia-smi" and v["ollama"] == [] and v["vllm"] == ""


def test_ssh_none_outputs(env):
    h, *_ = env(sub=_Sub(stdout=None, stderr=None, rc=0))
    v = mod.vast_state_live(h)["vast"]
    assert v == {"gpu": "nema nvidia-smi", "ollama": [], "vllm": "", "ssh_rc": 0, "err": ""}


def test_ssh_timeout(env):
    h, *_ = env(sub=_Sub(exc=real_subprocess.TimeoutExpired(cmd="ssh", timeout=14)))
    v = mod.vast_state_live(h)["vast"]
    assert set(v) == {"err"} and "timed out" in v["err"]


def test_ssh_exception_truncated(env):
    h, *_ = env(sub=_Sub(exc=OSError("x" * 500)))
    assert mod.vast_state_live(h)["vast"] == {"err": "x" * 200}


def test_no_nvidia_line_ignored(env):
    h, *_ = env(sub=_Sub(stdout=_txt(gpu="NO_NVIDIA")))
    assert mod.vast_state_live(h)["vast"]["gpu"] == "nema nvidia-smi"


def test_first_gpu_line_wins(env):
    two = GPU + "\nGPU2, 100 MiB, 1 MiB, 99 MiB"
    h, *_ = env(sub=_Sub(stdout=_txt(gpu=two)))
    assert mod.vast_state_live(h)["vast"]["gpu"] == GPU


def test_gpu_line_stripped(env):
    h, *_ = env(sub=_Sub(stdout=_txt(gpu="   " + GPU + "  ")))
    assert mod.vast_state_live(h)["vast"]["gpu"] == GPU


def test_cpu_node_no_gpu_running_models(env):
    out = {"results": {"nodev2": {"ok": True, "out": _txt(gpu="NO_NVIDIA", vllm="")}}}
    h, *_ = env(ur=_UR(out))
    n = mod.vast_state_live(h)["nodev2"]
    assert n == {"gpu": "nema nvidia-smi", "ollama": [{"name": "m1"}], "vllm": "", "ok": True, "err": ""}


def test_nodev2_offline_missing_result(env):
    h, *_ = env(ur=_UR({"results": {}}))
    n = mod.vast_state_live(h)["nodev2"]
    assert n == {"gpu": "nema nvidia-smi", "ollama": [], "vllm": "", "ok": None, "err": ""}


def test_nodev2_offline_err_truncated(env):
    out = {"results": {"nodev2": {"ok": False, "err": "e" * 300, "out": ""}}}
    h, *_ = env(ur=_UR(out))
    n = mod.vast_state_live(h)["nodev2"]
    assert n["ok"] is False and n["err"] == "e" * 200 and n["gpu"] == "nema nvidia-smi"


def test_nodev2_err_suppressed_when_gpu(env):
    out = {"results": {"nodev2": {"ok": True, "err": "boom", "out": _txt()}}}
    h, *_ = env(ur=_UR(out))
    assert mod.vast_state_live(h)["nodev2"]["err"] == ""


def test_nodev2_results_null(env):
    h, *_ = env(ur=_UR({"results": None}))
    assert mod.vast_state_live(h)["nodev2"]["gpu"] == "nema nvidia-smi"


def test_nodev2_url_error(env):
    h, *_ = env(ur=_UR(exc=OSError("conn refused")))
    assert mod.vast_state_live(h)["nodev2"] == {"err": "conn refused"}


def test_nodev2_bad_json(env):
    h, *_ = env(ur=_UR("not json"))
    n = mod.vast_state_live(h)["nodev2"]
    assert set(n) == {"err"} and n["err"]


def test_both_fail_still_cached(env):
    h, *_ = env(sub=_Sub(exc=OSError("a")), ur=_UR(exc=OSError("b")), now=50.0)
    out = mod.vast_state_live(h)
    assert out == {"vast": {"err": "a"}, "nodev2": {"err": "b"}}
    assert h._VAST_STATE_CACHE == [50.0, out]


def test_bad_json_sections_tolerated(env):
    h, *_ = env(sub=_Sub(stdout=_txt(ollama="garbage", vllm="{broken")))
    v = mod.vast_state_live(h)["vast"]
    assert v["ollama"] == [] and v["vllm"] == ""


def test_json_with_trailing_text(env):
    h, *_ = env(sub=_Sub(stdout=_txt(ollama='noise {"models":["x"]} trailing')))
    assert mod.vast_state_live(h)["vast"]["ollama"] == ["x"]


def test_vllm_empty_data(env):
    h, *_ = env(sub=_Sub(stdout=_txt(vllm='{"data":[]}')))
    assert mod.vast_state_live(h)["vast"]["vllm"] == ""


def test_markers_absent(env):
    h, *_ = env(sub=_Sub(stdout=GPU + "\n"))
    v = mod.vast_state_live(h)["vast"]
    assert v["gpu"] == GPU and v["ollama"] == [] and v["vllm"] == ""


def test_stderr_included_in_parse(env):
    h, *_ = env(sub=_Sub(stdout="", stderr=GPU))
    assert mod.vast_state_live(h)["vast"]["gpu"] == GPU


# ---- harness wrapper ----

def test_wrapper_defaults(monkeypatch):
    seen = {}

    def fake(h, force=False):
        seen["h"], seen["force"] = h, force
        return "R"

    monkeypatch.setattr(g, "_vast_state_live_core", fake)
    assert g._vast_state_live() == "R"
    assert seen["h"] is sys.modules[g.__name__] and seen["force"] is False


def test_wrapper_force_keyword_and_positional(monkeypatch):
    seen = []
    monkeypatch.setattr(g, "_vast_state_live_core", lambda h, force=False: seen.append(force) or "R")
    g._vast_state_live(force=True)
    g._vast_state_live(True)
    assert seen == [True, True]


def test_wrapper_cache_hit_uses_harness_cache(monkeypatch):
    cached = {"vast": {"cached": True}}
    monkeypatch.setattr(g, "_VAST_STATE_CACHE", [g.time.time(), cached])
    assert g._vast_state_live() is cached
