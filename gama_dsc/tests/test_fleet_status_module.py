"""Offline characterization tests for gama_fleet_status.fleet_status and the harness wrapper."""
import json
import os
import sys
import time
import types
import urllib.request

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import gama_fleet_status as fs  # noqa: E402


class _Resp:
    def __init__(self, payload):
        self._b = json.dumps(payload).encode("utf-8") if not isinstance(payload, bytes) else payload

    def read(self):
        return self._b


def _make_h(active=None, offline=None, fleet=None, meta=None, tok="", config=None, hc_fn=None, direct_fn=None):
    active = {"a": "10.0.0.1:1"} if active is None else active
    offline = {} if offline is None else offline
    fleet = dict(active) if fleet is None else fleet
    calls = {"hc": [], "direct": []}

    def _hc(cmd, timeout=None):
        calls["hc"].append((cmd, timeout))
        return hc_fn(cmd, timeout) if hc_fn else {"ok": True, "host": "lh", "os": "Linux"}

    def _direct(nd, cmd, timeout=None):
        calls["direct"].append((nd, cmd, timeout))
        return direct_fn(nd, cmd, timeout) if direct_fn else {"ok": True, "host": nd + "-h", "os": "Win"}

    h = types.SimpleNamespace(
        CONFIG=config if config is not None else {},
        _FS_CACHE={},
        _FS_PROBE_DEAD={},
        _direct_hc_node=_direct,
        _fleet_mod=lambda: types.SimpleNamespace(FLEET=meta) if meta is not None else None,
        _fleet_most_nodes=lambda: (fleet, offline, active),
        _fleet_most_tok=lambda: tok,
        hc=_hc,
        json=json,
        os=os,
        time=time,
    )
    h.calls = calls
    return h


@pytest.fixture
def urlopen(monkeypatch):
    state = {"payload": {}, "exc": None, "reqs": [], "timeouts": []}

    def fake(req, timeout=None):
        state["reqs"].append(req)
        state["timeouts"].append(timeout)
        if state["exc"]:
            raise state["exc"]
        return _Resp(state["payload"])

    monkeypatch.setattr(urllib.request, "urlopen", fake)
    return state


def test_cache_hit_returns_cached_object(urlopen):
    h = _make_h()
    cached = {"ok": True, "cvorovi": {str(i): {} for i in range(5)}}
    h._FS_CACHE.update({"v": cached, "t": time.time()})
    assert fs.fleet_status(h) is cached
    assert urlopen["reqs"] == []


def test_cache_miss_when_stale_or_small(urlopen):
    h = _make_h()
    h._FS_CACHE.update({"v": {"ok": True, "cvorovi": {str(i): {} for i in range(5)}}, "t": time.time() - 100})
    r = fs.fleet_status(h, fanout_hc=False)
    assert r["ukupno"] == 1 and urlopen["reqs"]
    h2 = _make_h()
    h2._FS_CACHE.update({"v": {"ok": True, "cvorovi": {"x": {}}}, "t": time.time()})
    assert fs.fleet_status(h2, fanout_hc=False)["ukupno"] == 1


def test_cache_corrupt_ignored(urlopen):
    h = _make_h()
    h._FS_CACHE.update({"v": {"ok": True, "cvorovi": {str(i): {} for i in range(5)}}})  # missing "t"
    r = fs.fleet_status(h, fanout_hc=False)
    assert r["ok"] is True and "a" in r["cvorovi"]


def test_result_shape_and_cache_written(urlopen):
    urlopen["payload"] = {"results": {"a": {"ok": True, "host": "ha", "os": "Win"}}}
    h = _make_h(active={"a": "1.1.1.1:9", "b": "2.2.2.2:9"}, offline={"c": "down"}, fleet={"a": "1.1.1.1:9", "b": "2.2.2.2:9", "c": "3.3.3.3:9"},
                meta={"a": {"role": "R", "host": "mh", "os": "Mac"}, "c": {"host": "ch"}})
    r = fs.fleet_status(h, fanout_hc=False)
    assert set(r) == {"ok", "online", "ukupno", "active", "online_nodes", "offline", "fails", "cvorovi", "results", "nodes"}
    assert r["ok"] is True and r["online"] == 1 and r["ukupno"] == 2
    assert r["active"] == ["a", "b"] and r["online_nodes"] == ["a"] and r["fails"] == ["b"] and r["offline"] == ["c"]
    assert r["cvorovi"] is r["results"] is r["nodes"]
    a = r["cvorovi"]["a"]
    assert a == {"ok": True, "active": True, "host": "ha", "os": "Win", "rola": "R"}
    b = r["cvorovi"]["b"]
    assert b == {"ok": False, "active": True, "host": "2.2.2.2", "os": "Linux", "rola": "GAMA cvor"}
    c = r["cvorovi"]["c"]
    assert c == {"ok": False, "active": False, "offline": True, "err": "down", "host": "ch", "os": "Linux", "rola": "offline"}
    assert h._FS_CACHE["v"] is r and abs(h._FS_CACHE["t"] - time.time()) < 5


def test_offline_empty_reason_and_meta_fallback(urlopen):
    h = _make_h(active={}, offline={"z": ""}, fleet={"z": "9.9.9.9:1"})
    r = fs.fleet_status(h, fanout_hc=False)
    assert r["ukupno"] == 0 and r["online"] == 0
    assert r["cvorovi"]["z"]["err"] == "offline" and r["cvorovi"]["z"]["host"] == "9.9.9.9"


def test_no_raw_results_means_active_ok_true(urlopen):
    urlopen["exc"] = OSError("refused")
    h = _make_h(active={"a": "h:1"})
    r = fs.fleet_status(h, fanout_hc=False)
    assert r["cvorovi"]["a"]["ok"] is True and r["online"] == 1


def test_raw_results_present_missing_node_not_ok(urlopen):
    urlopen["payload"] = {"cvorovi": {"other": {"ok": True}}}
    h = _make_h(active={"a": "h:1"})
    r = fs.fleet_status(h, fanout_hc=False)
    assert r["cvorovi"]["a"]["ok"] is False and r["fails"] == ["a"]


def test_request_token_and_url_handling(urlopen):
    h = _make_h(tok="T0K", config={"fleet_most": "http://example.test:1234/"})
    urlopen["payload"] = {}
    fs.fleet_status(h, fanout_hc=False, timeout=10)
    urls = [r.full_url for r in urlopen["reqs"]]
    assert urls == ["http://127.0.0.1:7200/fleet", "http://example.test:1234/fleet"]
    req = urlopen["reqs"][0]
    assert json.loads(req.data.decode()) == {"cmd": "who", "tok": "T0K"}
    assert req.get_header("X-token") == "T0K"
    assert urlopen["timeouts"] == [4.0, 4.0]  # capped at 4


def test_no_token_body_and_small_timeout(urlopen):
    h = _make_h()
    urlopen["payload"] = {}
    fs.fleet_status(h, fanout_hc=False, timeout=1)
    req = urlopen["reqs"][0]
    assert json.loads(req.data.decode()) == {"cmd": "who"}
    assert req.get_header("X-token") is None
    assert urlopen["timeouts"][0] == 1.0


def test_env_url_used_and_default_not_duplicated(urlopen, monkeypatch):
    monkeypatch.setenv("GAMA_FLEET_MOST", "http://env.test:1/fleet")
    h = _make_h()
    fs.fleet_status(h, fanout_hc=False)
    assert [r.full_url for r in urlopen["reqs"]] == ["http://127.0.0.1:7200/fleet", "http://env.test:1/fleet"]
    monkeypatch.delenv("GAMA_FLEET_MOST")
    urlopen["reqs"].clear()
    fs.fleet_status(_make_h(), fanout_hc=False)
    assert len(urlopen["reqs"]) == 1


def test_first_url_with_results_stops(urlopen):
    urlopen["payload"] = {"results": {"a": {"ok": False}}}
    h = _make_h(config={"fleet_most": "http://x.test/fleet"})
    fs.fleet_status(h, fanout_hc=False)
    assert len(urlopen["reqs"]) == 1


def test_non_dict_entries_and_ok_preference(urlopen):
    urlopen["payload"] = {"results": {"a": {"ok": True, "host": "good"}, "b": "junk"}}
    h = _make_h(active={"a": "x:1", "b": "y:1"})
    r = fs.fleet_status(h, fanout_hc=False)
    assert r["cvorovi"]["a"]["host"] == "good" and r["cvorovi"]["b"]["ok"] is False


def test_fanout_false_does_not_probe(urlopen):
    urlopen["payload"] = {"results": {"zz": {"ok": True}}}
    h = _make_h(active={"a": "x:1"})
    fs.fleet_status(h, fanout_hc=False)
    assert h.calls["hc"] == [] and h.calls["direct"] == []


def test_fanout_true_probes_missing_nodes(urlopen):
    urlopen["payload"] = {"results": {"ok1": {"ok": True, "host": "h1"}}}
    h = _make_h(active={"ok1": "a:1", "localnode": "l:1", "kuca": "k:1", "n9": "n:1"})
    r = fs.fleet_status(h, fanout_hc=True)
    assert h.calls["hc"] == [("who", 2)]
    assert sorted(h.calls["direct"]) == [("kuca", "who", 12), ("n9", "who", 3)]
    assert r["online"] == 4 and r["fails"] == []
    assert r["cvorovi"]["localnode"]["host"] == "lh"
    assert r["cvorovi"]["n9"] == {"ok": True, "active": True, "host": "n9-h", "os": "Win", "rola": "GAMA cvor"}
    assert r["cvorovi"]["ok1"]["host"] == "h1"  # not re-probed


def test_probe_host_fallback_to_node_name(urlopen):
    urlopen["payload"] = {"results": {"x": {"ok": True}}}
    h = _make_h(active={"n1": "a:1"}, direct_fn=lambda nd, c, t: {"ok": True})
    r = fs.fleet_status(h)
    assert r["cvorovi"]["n1"]["host"] == "n1" and r["cvorovi"]["n1"]["ok"] is True


def test_probe_errors_leave_node_failed_not_marked_dead(urlopen):
    urlopen["payload"] = {"results": {"x": {"ok": True}}}

    def direct(nd, c, t):
        if nd == "e1":
            raise RuntimeError("boom")
        if nd == "e2":
            return {"ok": False}
        if nd == "e3":
            return {"err": "bad"}
        return "notadict"

    h = _make_h(active={"e1": "a", "e2": "b", "e3": "c", "e4": "d"}, direct_fn=direct)
    r = fs.fleet_status(h)
    assert r["fails"] == ["e1", "e2", "e3", "e4"] and r["online"] == 0
    assert h._FS_PROBE_DEAD == {}


def test_dead_cache_skips_recent_and_reprobes_old(urlopen):
    urlopen["payload"] = {"results": {"x": {"ok": True}}}
    h = _make_h(active={"dead": "a", "old": "b"})
    h._FS_PROBE_DEAD["dead"] = time.time() - 10
    h._FS_PROBE_DEAD["old"] = time.time() - 500
    r = fs.fleet_status(h)
    assert [c[0] for c in h.calls["direct"]] == ["old"]
    assert r["cvorovi"]["dead"]["ok"] is False and r["cvorovi"]["old"]["ok"] is True
    assert "old" not in h._FS_PROBE_DEAD and "dead" in h._FS_PROBE_DEAD


def test_timeout_marks_dead_and_does_not_hang(urlopen, monkeypatch):
    import concurrent.futures as cf

    urlopen["payload"] = {"results": {"x": {"ok": True}}}
    real_wait = cf.wait
    monkeypatch.setattr(cf, "wait", lambda fl, timeout=None: real_wait(fl, timeout=0.2))
    import threading

    ev = threading.Event()

    def slow(nd, c, t):
        if nd == "slow":
            ev.wait(5)
        return {"ok": True, "host": nd}

    h = _make_h(active={"slow": "a", "fast": "b"}, direct_fn=slow)
    t0 = time.time()
    r = fs.fleet_status(h)
    ev.set()
    assert time.time() - t0 < 3
    assert r["cvorovi"]["fast"]["ok"] is True and r["cvorovi"]["slow"]["ok"] is False
    assert "slow" in h._FS_PROBE_DEAD and "fast" not in h._FS_PROBE_DEAD


def test_localnode_hc_exception_is_failure(urlopen):
    urlopen["payload"] = {"results": {"x": {"ok": True}}}

    def bad(cmd, timeout):
        raise RuntimeError("x")

    h = _make_h(active={"localnode": "l"}, hc_fn=bad)
    r = fs.fleet_status(h)
    assert r["cvorovi"]["localnode"]["ok"] is False


def test_fleet_mod_none_and_missing_fleet(urlopen):
    h = _make_h(active={"a": "ip:1"}, meta=None)
    r = fs.fleet_status(h, fanout_hc=False)
    assert r["cvorovi"]["a"]["rola"] == "GAMA cvor" and r["cvorovi"]["a"]["host"] == "ip"
    h2 = _make_h(active={"a": "ip:1"})
    h2._fleet_mod = lambda: types.SimpleNamespace()
    assert fs.fleet_status(h2, fanout_hc=False)["cvorovi"]["a"]["os"] == "Linux"


def test_fleet_mod_non_dict_meta_ignored(urlopen):
    h = _make_h(active={"a": "ip:1"}, meta={"a": "str"})
    assert fs.fleet_status(h, fanout_hc=False)["cvorovi"]["a"]["rola"] == "GAMA cvor"


def test_active_value_none_host_falls_back_to_key(urlopen):
    h = _make_h(active={"a": None})
    assert fs.fleet_status(h, fanout_hc=False)["cvorovi"]["a"]["host"] == "a"


def test_cache_write_failure_swallowed(urlopen):
    class Bad(dict):
        def __setitem__(self, k, v):
            raise RuntimeError("ro")

    h = _make_h()
    h._FS_CACHE = Bad()
    assert fs.fleet_status(h, fanout_hc=False)["ok"] is True


def test_wrapper_forwards_kwargs(monkeypatch):
    gh = pytest.importorskip("gama_harness")
    seen = {}

    def fake(harness, fanout_hc=None, timeout=None):
        seen.update(h=harness, f=fanout_hc, t=timeout)
        return {"sentinel": 1}

    monkeypatch.setattr(gh, "fleet_status_core", fake)
    assert gh.fleet_status(fanout_hc=False, timeout=3) == {"sentinel": 1}
    assert seen == {"h": sys.modules[gh.__name__], "f": False, "t": 3}
    gh.fleet_status()
    assert seen["f"] is True and seen["t"] == 8
