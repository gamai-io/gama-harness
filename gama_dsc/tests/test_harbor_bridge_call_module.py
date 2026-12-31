"""Offline characterization tests for gama_harbor_bridge_call.harbor_bridge_call."""

import json as real_json
import os as real_os
import types

import pytest

import gama_harbor_bridge_call as m
import gama_harness as g


class LiveValue:
    def __init__(self, value=None):
        self.value = value
        self.get_calls = 0

    def get(self):
        self.get_calls += 1
        return self.value


class FakeResponse:
    def __init__(self, body, read_exc=None):
        self.body = body
        self.read_exc = read_exc
        self.calls = []

    def __enter__(self):
        self.calls.append("enter")
        return self

    def __exit__(self, exc_type, exc, tb):
        self.calls.append(("exit", exc_type))
        return False

    def read(self):
        self.calls.append("read")
        if self.read_exc:
            raise self.read_exc
        return self.body


class FakeJSON:
    def __init__(self, loaded=None, loads_exc=None):
        self.loaded = loaded
        self.loads_exc = loads_exc
        self.dumps_calls = []
        self.loads_calls = []

    def dumps(self, value):
        self.dumps_calls.append(value)
        return real_json.dumps(value)

    def loads(self, value):
        self.loads_calls.append(value)
        if self.loads_exc:
            raise self.loads_exc
        if self.loaded is not ...:
            return self.loaded
        return real_json.loads(value)


class FakeURLLib:
    def __init__(self, response=None, urlopen_exc=None):
        self.response = response
        self.urlopen_exc = urlopen_exc
        self.request_calls = []
        self.urlopen_calls = []

        parent = self

        class Request:
            def __init__(self, url, data=None, headers=None):
                self.url = url
                self.data = data
                self.headers = headers
                parent.request_calls.append(self)

        self.Request = Request

    def urlopen(self, request, timeout=None):
        self.urlopen_calls.append((request, timeout))
        if self.urlopen_exc:
            raise self.urlopen_exc
        return self.response


class FakeOS:
    def __init__(self, env=None):
        self.environ = dict(env or {})


def make_harness(*, active=False, url="", by_sid=None, sid="sid-1", tools=None,
                 response=None, urlopen_exc=None, loaded=..., loads_exc=None, env=None):
    response = response if response is not None else FakeResponse(b'{"ok": true}')
    fake_urlib = FakeURLLib(response=response, urlopen_exc=urlopen_exc)
    fake_json = FakeJSON(loaded=loaded, loads_exc=loads_exc)
    h = types.SimpleNamespace(
        _CUR_SID_V=LiveValue(sid),
        _HARBOR_BRIDGE_BY_SID=dict(by_sid or {}),
        _HARBOR_BRIDGE_TOOLS=set(tools or {"run", "shell", "bash", "test_run", "other"}),
        _HARBOR_BRIDGE_V=LiveValue(url),
        _cur_sid_any=lambda: sid,
        _harbor_bridge_active=lambda: active,
        json=fake_json,
        os=FakeOS(env),
        urllib=types.SimpleNamespace(request=fake_urlib),
    )
    h.fake_json = fake_json
    h.fake_urlib = fake_urlib
    h.response = response
    return h


def test_missing_url_is_none_when_bridge_is_not_active():
    h = make_harness(active=False, url="", by_sid={})

    assert m.harbor_bridge_call(h, "run", {"cmd": "pwd"}) is None
    assert h.fake_urlib.request_calls == []


def test_active_bridge_missing_config_or_url_fails_closed():
    for by_sid, sid in [({}, "sid-1"), ({"other": "http://bridge"}, "sid-1")]:
        h = make_harness(active=True, url="", by_sid=by_sid, sid=sid)

        assert m.harbor_bridge_call(h, "run", None) == {
            "ok": False,
            "denied": "harbor_bridge_lost",
            "gate": "harbor_bridge_lost",
            "err": "HARBOR_BRIDGE_LOST: bridge URL not found for this sid;odbitak host fallbacka (benchmark izolacija).",
            "tool": "run",
            "node": "harbor",
        }


def test_sid_mapping_and_live_context_values_select_bridge_url():
    h = make_harness(active=False, url="", by_sid={"sid-1": "http://mapped/"})

    assert m.harbor_bridge_call(h, "other", {}) == {"ok": True}
    assert h.fake_urlib.request_calls[0].url == "http://mapped/tool"
    assert h._CUR_SID_V.get_calls == 0

    h2 = make_harness(active=False, url="http://live", by_sid={"sid-1": "http://mapped"})
    assert m.harbor_bridge_call(h2, "other", {}) == {"ok": True}
    assert h2.fake_urlib.request_calls[0].url == "http://live/tool"
    assert h2._HARBOR_BRIDGE_V.get_calls == 1


def test_unauthorized_tool_returns_none_without_http():
    h = make_harness(active=True, url="http://bridge", tools={"run"})

    assert m.harbor_bridge_call(h, "secret", {"x": 1}) is None
    assert h.fake_urlib.request_calls == []


@pytest.mark.parametrize("name,args,expected_args", [
    ("run", {"cmd": "echo hi", "timeout": 7}, {"cmd": "echo hi", "timeout": 7}),
    ("shell", "not-a-dict", {"timeout": 240}),
    ("bash", None, {"timeout": 240}),
])
def test_name_and_args_variants_are_normalized_into_request(name, args, expected_args):
    h = make_harness(active=True, url="http://bridge/", tools={name})

    assert m.harbor_bridge_call(h, name, args) == {"ok": True}
    request = h.fake_urlib.request_calls[0]
    assert real_json.loads(request.data.decode("utf-8")) == {"name": name, "args": expected_args}
    assert request.headers == {"Content-Type": "application/json"}


def test_run_timeout_is_limited_by_harness_environment_and_http_timeout():
    h = make_harness(active=True, url="http://bridge", tools={"run"},
                     env={"GAMA_HARBOR_TOOL_TIMEOUT_S": "10"})

    assert m.harbor_bridge_call(h, "run", {"cmd": "x", "timeout": 99}) == {"ok": True}
    request = h.fake_urlib.request_calls[0]
    assert real_json.loads(request.data.decode("utf-8"))["args"]["timeout"] == 10
    assert h.fake_urlib.urlopen_calls[0][1] == 40.0


@pytest.mark.parametrize("result", [{"ok": True, "output": "out"}, {"ok": False, "err": "bad"}, None, ["raw"]])
def test_http_success_returns_each_decoded_json_shape(result):
    h = make_harness(active=True, url="http://bridge", loaded=result)

    assert m.harbor_bridge_call(h, "run", {}) is result
    assert h.fake_json.loads_calls == ['{"ok": true}']


@pytest.mark.parametrize("exc", [RuntimeError("connection failed"), TimeoutError("slow")])
def test_http_failure_and_timeout_are_wrapped(exc):
    h = make_harness(active=True, url="http://bridge", urlopen_exc=exc)

    assert m.harbor_bridge_call(h, "run", {}) == {
        "ok": False,
        "err": "HARBOR_BRIDGE: %s" % str(exc),
        "tool": "run",
        "node": "harbor",
    }


def test_bad_json_and_response_read_errors_are_wrapped():
    for h in (
        make_harness(active=True, url="http://bridge", loads_exc=ValueError("bad json")),
        make_harness(active=True, url="http://bridge", response=FakeResponse(b"", read_exc=OSError("gone"))),
    ):
        out = m.harbor_bridge_call(h, "run", {})
        assert out["ok"] is False
        assert out["err"].startswith("HARBOR_BRIDGE:")
        assert out["tool"] == "run" and out["node"] == "harbor"


def test_harness_wrapper_forwards_module_and_arguments(monkeypatch):
    calls = []

    def core(harness, name, args):
        calls.append((harness, name, args))
        return {"forwarded": True}

    monkeypatch.setattr(g, "_harbor_bridge_call_core", core)
    args = {"cmd": "pwd"}

    assert g._harbor_bridge_call("run", args) == {"forwarded": True}
    assert calls == [(g, "run", args)]
