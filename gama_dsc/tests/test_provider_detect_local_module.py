"""Offline characterization tests for gama_provider_detect_local.provider_detect_local and the harness wrapper."""
import sys
import types
import urllib.parse
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_provider_detect_local import provider_detect_local  # noqa: E402


class Resp:
    def __init__(self, payload=None, ok=True, bad_json=False):
        self.payload = payload
        self.ok = ok
        self.bad_json = bad_json

    def json(self):
        if self.bad_json:
            raise ValueError("bad json")
        return self.payload


class FakeRequests:
    """routes: url -> Resp | Exception | callable."""

    def __init__(self, routes=None):
        self.routes = routes or {}
        self.calls = []

    def get(self, url, timeout=None, headers=None):
        self.calls.append((url, timeout, headers))
        r = self.routes.get(url)
        if r is None:
            raise ConnectionError("refused")
        if isinstance(r, Exception):
            raise r
        return r


def make_h(routes=None):
    h = types.SimpleNamespace()
    h.requests = FakeRequests(routes)
    h.urllib = types.SimpleNamespace(parse=urllib.parse)
    return h


def urls(h):
    return [c[0] for c in h.requests.calls]


OLL = "http://127.0.0.1:11434"
LMS = "http://127.0.0.1:1234"
LCP = "http://127.0.0.1:8080"


def test_default_candidates_order_all_fail():
    h = make_h()
    r = provider_detect_local(h)
    assert r["ok"] is False and r["found"] is False
    assert "No local AI server found" in r["err"]
    assert "hint" in r
    assert urls(h) == [OLL + "/api/tags", OLL + "/v1/models", LMS + "/v1/models", LCP + "/v1/models"]


def test_default_ollama_tags_success_shape_and_headers():
    h = make_h({OLL + "/api/tags": Resp({"models": [{"name": "a"}, {"model": "b"}, {"name": "a"}, {}, None]})})
    r = provider_detect_local(h)
    assert r == {"ok": True, "found": True, "provider": "ollama", "base": OLL + "/v1",
                 "models": ["a", "b"], "count": 2}
    assert h.requests.calls[0][1] == 2.5
    assert h.requests.calls[0][2] == {"User-Agent": "GAMACODE-local-detect"}
    assert len(h.requests.calls) == 1


def test_ollama_falls_back_to_v1_models_when_tags_empty():
    h = make_h({OLL + "/api/tags": Resp({"models": []}),
                OLL + "/v1/models": Resp({"data": [{"id": "x"}, {"id": ""}, {"id": "x"}, {"id": "y"}]})})
    r = provider_detect_local(h)
    assert r["provider"] == "ollama" and r["models"] == ["x", "y"] and r["count"] == 2
    assert r["base"] == OLL + "/v1"


def test_ollama_tags_not_ok_then_v1():
    h = make_h({OLL + "/api/tags": Resp({"models": [{"name": "z"}]}, ok=False),
                OLL + "/v1/models": Resp({"data": [{"id": "q"}]})})
    assert provider_detect_local(h)["models"] == ["q"]


def test_tags_bad_json_and_timeout_fall_through():
    h = make_h({OLL + "/api/tags": Resp(bad_json=True),
                OLL + "/v1/models": TimeoutError("t"),
                LMS + "/v1/models": Resp({"data": [{"id": "lm"}]})})
    r = provider_detect_local(h)
    assert r["provider"] == "openai" and r["base"] == LMS + "/v1" and r["models"] == ["lm"]


def test_none_json_payload_handled():
    h = make_h({OLL + "/api/tags": Resp(None), OLL + "/v1/models": Resp(None),
                LMS + "/v1/models": Resp({"data": None}), LCP + "/v1/models": Resp({"data": [{"id": "ll"}]})})
    r = provider_detect_local(h)
    assert r["base"] == LCP + "/v1" and r["models"] == ["ll"]


def test_models_truncated_to_100_count_full():
    data = [{"id": "m%d" % i} for i in range(150)]
    h = make_h({LMS + "/v1/models": Resp({"data": data})})
    r = provider_detect_local(h)
    assert len(r["models"]) == 100 and r["count"] == 150


def test_model_name_coerced_and_stripped():
    h = make_h({LMS + "/v1/models": Resp({"data": [{"id": "  sp  "}, {"id": 5}]})})
    assert provider_detect_local(h)["models"] == ["sp", "5"]


@pytest.mark.parametrize("base_in", ["http://127.0.0.1:11434", "http://127.0.0.1:11434/", "http://127.0.0.1:11434/v1", "  http://127.0.0.1:11434/v1/  "])
def test_base_in_11434_normalized_single_ollama_candidate(base_in):
    h = make_h({OLL + "/api/tags": Resp({"models": [{"name": "m"}]})})
    r = provider_detect_local(h, base_in)
    assert r["provider"] == "ollama" and r["base"] == OLL + "/v1"
    assert urls(h) == [OLL + "/api/tags"]


def test_base_in_ollama_hostname_only_one_candidate():
    h = make_h()
    provider_detect_local(h, "http://localhost/ollama")
    assert urls(h) == ["http://localhost/ollama/api/tags", "http://localhost/ollama/v1/models"]


def test_base_in_custom_gives_ollama_then_openai_candidates():
    h = make_h()
    r = provider_detect_local(h, "http://localhost:9000")
    assert r["found"] is False
    # openai candidate has same root -> deduped by root
    assert urls(h) == ["http://localhost:9000/api/tags", "http://localhost:9000/v1/models"]


def test_base_in_custom_v1_stripped_and_openai_fallback_not_reached():
    h = make_h({"http://localhost:9000/v1/models": Resp({"data": [{"id": "c"}]})})
    r = provider_detect_local(h, "http://localhost:9000/v1")
    assert r == {"ok": True, "found": True, "provider": "ollama", "base": "http://localhost:9000/v1",
                 "models": ["c"], "count": 1}


def test_non_loopback_host_skipped():
    h = make_h()
    r = provider_detect_local(h, "http://example.com:11434")
    assert r["found"] is False and h.requests.calls == []


def test_ipv6_loopback_allowed():
    h = make_h({"http://[::1]:9000/v1/models": Resp({"data": [{"id": "v6"}]})})
    r = provider_detect_local(h, "http://[::1]:9000")
    assert r["models"] == ["v6"]


def test_garbage_base_in_no_hostname_skipped():
    h = make_h()
    r = provider_detect_local(h, "not a url")
    assert r["found"] is False and h.requests.calls == []


def test_falsy_base_in_uses_defaults():
    h = make_h()
    provider_detect_local(h, None)
    assert urls(h)[0] == OLL + "/api/tags"


def test_outer_exception_returns_error_dict():
    h = types.SimpleNamespace(requests=FakeRequests(), urllib=None)
    r = provider_detect_local(h)
    assert r["ok"] is False and r["found"] is False
    # urlsplit failure per-candidate is swallowed -> falls to not found
    assert "err" in r


def test_outer_exception_local_detect_error():
    class Bad:
        def __str__(self):
            raise RuntimeError("boom")

    h = make_h()
    r = provider_detect_local(h, Bad())
    assert r == {"ok": False, "found": False, "err": "local detect error: boom"}


def test_missing_attr_raises_outside_try():
    with pytest.raises(AttributeError):
        provider_detect_local(types.SimpleNamespace())


def test_wrapper_default_and_keyword_forwarding(monkeypatch):
    import gama_harness as gh

    seen = []

    def fake(harness, base_in=""):
        seen.append((harness, base_in))
        return {"ok": True}

    monkeypatch.setattr(gh, "_provider_detect_local_core", fake)
    assert gh._provider_detect_local() == {"ok": True}
    assert gh._provider_detect_local("http://x") == {"ok": True}
    assert gh._provider_detect_local(base_in="http://y") == {"ok": True}
    assert seen[0] == (sys.modules["gama_harness"], "")
    assert seen[1][1] == "http://x"
    assert seen[2][1] == "http://y"
    assert seen[2][0] is gh
