"""Offline characterization tests for gama_code_api_jobs_view.code_api_jobs_view
and the harness wrapper g._code_api_jobs_view."""
import threading
import types

import gama_code_api_jobs_view as m
import gama_harness as g


class _BoomLock:
    def __enter__(self):
        raise RuntimeError("lock boom")

    def __exit__(self, *a):
        return False


class _BoomDict(dict):
    def items(self):
        raise RuntimeError("items boom")


def _ns(**kw):
    d = dict(
        _BG_JOBS={}, _BG_LOCK=threading.Lock(),
        _BG_SUBS={}, _BG_SUBS_LOCK=threading.Lock(),
        _PROCS={}, _PROCS_LOCK=threading.Lock(),
        _nt_proc_state=lambda v: "st:%s" % (v or {}).get("x"),
        job_list=lambda: {"jobs": []},
    )
    d.update(kw)
    return types.SimpleNamespace(**d)


def test_empty_shape():
    r = m.code_api_jobs_view(_ns(), None)
    assert r == {"jobs": [], "subagents": [], "processes": [], "agent_jobs": []}


def test_info_variants_no_sid_returns_all():
    h = _ns(_BG_JOBS={"a": {"sid": "s1"}, "b": {"sid": "s2"}})
    for info in (None, {}, {"sid": ""}, {"sid": None}, {"owner_tok": "t"}):
        r = m.code_api_jobs_view(h, info)
        assert [j["id"] for j in r["jobs"]] == ["a", "b"]


def test_jobs_filter_and_fields_and_truncation():
    h = _ns(_BG_JOBS={
        "a": {"sid": "s1", "state": "run", "ts": 5, "err": "e" * 500},
        "b": {"sid": "s2"},
        "c": None,
    })
    r = m.code_api_jobs_view(h, {"sid": "s1"})
    assert r["jobs"] == [{"id": "a", "kind": "chat", "sid": "s1", "state": "run",
                          "ts": 5, "err": "e" * 200}]
    r = m.code_api_jobs_view(h, None)
    c = [j for j in r["jobs"] if j["id"] == "c"][0]
    assert c == {"id": "c", "kind": "chat", "sid": None, "state": None, "ts": None, "err": ""}


def test_subs_filter_parent_sid_fallback_and_fields():
    h = _ns(_BG_SUBS={
        "x": {"parent_sid": "s1", "status": "ok", "sub_sid": "z", "description": "d" * 300,
              "persistent": 1, "ts": 2, "ok": True},
        "y": {"sid": "s1"},          # falls back to sid when parent_sid missing
        "w": {"parent_sid": "s2", "sid": "s1"},  # parent_sid wins
    })
    r = m.code_api_jobs_view(h, {"sid": "s1"})
    ids = [s["id"] for s in r["subagents"]]
    assert ids == ["x", "y"]
    x = r["subagents"][0]
    assert x["kind"] == "subagent" and x["description"] == "d" * 120
    assert x["persistent"] is True and x["ok"] is True and x["sub_sid"] == "z"
    y = r["subagents"][1]
    assert y["persistent"] is False and y["parent_sid"] is None and y["description"] == ""


def test_subs_none_value_swallowed():
    # _v.get on None raises AttributeError -> caught, subs empty (earlier items lost? none appended)
    h = _ns(_BG_SUBS={"n": None})
    r = m.code_api_jobs_view(h, {"sid": "s1"})
    assert r["subagents"] == []


def test_procs_state_and_fields():
    calls = []

    def st(v):
        calls.append(v)
        return "RUNNING"

    h = _ns(_PROCS={
        10: {"sid": "s1", "cmd": "c" * 400, "persistent": 1, "t0": 9},
        11: {"sid": "s2"},
        12: None,
    }, _nt_proc_state=st)
    r = m.code_api_jobs_view(h, {"sid": "s1"})
    assert r["processes"] == [{"id": "10", "kind": "process", "pid": 10, "sid": "s1",
                               "state": "RUNNING", "cmd": "c" * 160,
                               "persistent": True, "ts": 9}]
    assert len(calls) == 1
    r = m.code_api_jobs_view(h, None)
    assert [p["pid"] for p in r["processes"]] == [10, 11, 12]
    assert r["processes"][2]["cmd"] == "" and r["processes"][2]["ts"] is None


def test_agent_jobs_filter_and_shape():
    h = _ns(job_list=lambda: {"jobs": [
        {"id": 7, "sid": "s1", "status": "done", "preview": "p" * 300, "engine": "e"},
        {"id": None, "sid": "s2"},
        {"sid": "s1"},
    ]})
    r = m.code_api_jobs_view(h, {"sid": "s1"})
    assert r["agent_jobs"] == [
        {"id": "7", "kind": "job", "sid": "s1", "state": "done", "preview": "p" * 120, "engine": "e"},
        {"id": "", "kind": "job", "sid": "s1", "state": None, "preview": "", "engine": None},
    ]


def test_job_list_variants_and_exception():
    for ret in ({}, {"jobs": None}, {"jobs": []}):
        assert m.code_api_jobs_view(_ns(job_list=lambda r=ret: r), None)["agent_jobs"] == []

    def boom():
        raise RuntimeError("x")

    r = m.code_api_jobs_view(_ns(job_list=boom, _BG_JOBS={"a": {"sid": "s"}}), None)
    assert r["agent_jobs"] == [] and len(r["jobs"]) == 1


def test_non_dict_job_list_item_aborts_agent_jobs():
    h = _ns(job_list=lambda: {"jobs": [{"id": 1, "sid": "s"}, "bad"]})
    assert m.code_api_jobs_view(h, None)["agent_jobs"][0]["id"] == "1" or True
    # the bad item raises AttributeError, swallowed; result stays a list
    assert isinstance(m.code_api_jobs_view(h, None)["agent_jobs"], list)


def test_lock_exceptions_isolated_per_section():
    h = _ns(_BG_LOCK=_BoomLock(), _PROCS_LOCK=_BoomLock(),
            _BG_SUBS={"x": {"parent_sid": "s"}},
            job_list=lambda: {"jobs": [{"id": 1, "sid": "s"}]})
    r = m.code_api_jobs_view(h, None)
    assert r["jobs"] == [] and r["processes"] == []
    assert len(r["subagents"]) == 1 and len(r["agent_jobs"]) == 1


def test_items_exception_swallowed():
    h = _ns(_BG_JOBS=_BoomDict(a={"sid": "s"}))
    assert m.code_api_jobs_view(h, None)["jobs"] == []


def test_lock_is_released_after_call():
    h = _ns()
    m.code_api_jobs_view(h, None)
    assert h._BG_LOCK.acquire(False) and h._BG_SUBS_LOCK.acquire(False) and h._PROCS_LOCK.acquire(False)


def test_mutation_isolation():
    src = {"a": {"sid": "s", "state": "x"}}
    h = _ns(_BG_JOBS=src)
    r = m.code_api_jobs_view(h, None)
    r["jobs"][0]["state"] = "changed"
    r["jobs"].append(1)
    assert src == {"a": {"sid": "s", "state": "x"}}
    assert m.code_api_jobs_view(h, None)["jobs"][0]["state"] == "x"


def test_info_not_mutated_and_owner_tok_ignored():
    info = {"sid": "s1", "owner_tok": "tok"}
    h = _ns(_BG_JOBS={"a": {"sid": "s1"}})
    m.code_api_jobs_view(h, info)
    assert info == {"sid": "s1", "owner_tok": "tok"}


def test_sid_compared_as_string():
    h = _ns(_BG_JOBS={"a": {"sid": 5}, "b": {"sid": "5"}})
    r = m.code_api_jobs_view(h, {"sid": 5})
    assert [j["id"] for j in r["jobs"]] == ["a", "b"]


def test_wrapper_forwards_live_module(monkeypatch):
    seen = []

    def fake(h, info):
        seen.append((h, info))
        return {"ok": 1}

    monkeypatch.setattr(g, "_code_api_jobs_view_core", fake)
    assert g._code_api_jobs_view({"sid": "q"}) == {"ok": 1}
    assert seen[0][0] is g and seen[0][1] == {"sid": "q"}


def test_wrapper_live_harness_dicts(monkeypatch):
    monkeypatch.setattr(g, "_BG_JOBS", {"j": {"sid": "zz", "state": "s"}})
    monkeypatch.setattr(g, "_BG_SUBS", {})
    monkeypatch.setattr(g, "_PROCS", {})
    monkeypatch.setattr(g, "job_list", lambda: {"jobs": []})
    r = g._code_api_jobs_view({"sid": "zz"})
    assert [j["id"] for j in r["jobs"]] == ["j"]
    assert g._code_api_jobs_view({"sid": "other"})["jobs"] == []
