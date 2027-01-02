"""Batch 183 offline tests: agent profile helpers, agent_defs frontmatter, tool_subagent profile, batch/bg queue."""
import contextvars
import hashlib
import os
import sys
import threading
import time as _time
import types

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from gama_core.agent import agent_profile as ap
from gama_core.agent import subagent_tools as st
from gama_core.integrations import agent_defs as ad
from gama_core.tools import tool_subagent as gts


# ---------------- agent_profile helpers ----------------

def test_normalize_permission_mode_aliases_and_invalid():
    assert ap.normalize_permission_mode("Accept-Edits") == "acceptEdits"
    assert ap.normalize_permission_mode("accept_edits") == "acceptEdits"
    assert ap.normalize_permission_mode("read-only") == "plan"
    assert ap.normalize_permission_mode(" YOLO ") == "yolo"
    assert ap.normalize_permission_mode("full") == "yolo"
    for bad in (None, "", "  ", "bogus", {"a": 1}, ["plan"], True, 5):
        assert ap.normalize_permission_mode(bad) is None


def test_normalize_agent_mode():
    assert ap.normalize_agent_mode("Primary") == "primary"
    assert ap.normalize_agent_mode("sub") == "subagent"
    assert ap.normalize_agent_mode("any") == "all"
    for bad in (None, "", "x", {"a": 1}, True, 3):
        assert ap.normalize_agent_mode(bad) is None


def test_parse_steps_clamp_default():
    assert ap.parse_steps("7") == 7
    assert ap.parse_steps(7.0) == 7
    assert ap.parse_steps(0) == 1
    assert ap.parse_steps(10 ** 6, max_steps=50) == 50
    assert ap.parse_steps(None) is None
    assert ap.parse_steps("abc") is None
    assert ap.parse_steps(True) is None
    assert ap.parse_steps(2.5) is None
    assert ap.parse_steps("abc", default=9) == 9
    assert ap.parse_steps(float("nan"), default=4) == 4


def test_parse_temperature_range():
    assert ap.parse_temperature("0.5") == 0.5
    assert ap.parse_temperature(0) == 0.0
    assert ap.parse_temperature(2) == 2.0
    assert ap.parse_temperature(2.1) is None
    assert ap.parse_temperature(-0.1) is None
    assert ap.parse_temperature(float("inf")) is None
    assert ap.parse_temperature(True) is None
    assert ap.parse_temperature("x", default=0.7) == 0.7
    assert ap.parse_temperature(None) is None


def test_is_full_access_tools():
    assert ap.is_full_access_tools({"tools": ["*"]}) is True
    assert ap.is_full_access_tools({"tools": "*"}) is True
    assert ap.is_full_access_tools({"tools": [" * "]}) is True
    assert ap.is_full_access_tools({"tools": ["*", "read_file"]}) is False
    assert ap.is_full_access_tools({"tools": ["read_file"]}) is False
    assert ap.is_full_access_tools({}) is False
    assert ap.is_full_access_tools(None) is False


def test_resolve_profile_steps_priority():
    d = {"name": "a", "steps": 5}
    p = ap.resolve_agent_profile(d, caller_max_steps=3, fallback_steps=8)
    assert p["steps"] == 3 and p["steps_from_def"] is False
    p = ap.resolve_agent_profile(d, caller_max_steps=None, fallback_steps=8)
    assert p["steps"] == 5 and p["steps_from_def"] is True
    p = ap.resolve_agent_profile({"name": "a"}, fallback_steps=8)
    assert p["steps"] == 8 and p["steps_from_def"] is False
    p = ap.resolve_agent_profile(d, caller_max_steps=9999, max_steps=20)
    assert p["steps"] == 20
    p = ap.resolve_agent_profile({"steps": "zzz"})
    assert "invalid_steps" in p["warnings"] and p["steps"] == 8


def test_resolve_profile_mode_primary_and_defaults():
    p = ap.resolve_agent_profile({"name": "m", "mode": "primary"})
    assert p["mode"] == "primary" and p["allowed_as_subagent"] is False
    p = ap.resolve_agent_profile({"name": "m", "mode": "subagent"})
    assert p["allowed_as_subagent"] is True
    p = ap.resolve_agent_profile({"name": "m", "mode": "weird"})
    assert p["mode"] == "all" and "invalid_mode" in p["warnings"]
    p = ap.resolve_agent_profile(None)
    assert p["mode"] == "all" and p["allowed_as_subagent"] is True and p["permission"] is None
    p = ap.resolve_agent_profile("notadict")
    assert "agent_def_not_dict" in p["warnings"]


def test_resolve_profile_permission_forms():
    p = ap.resolve_agent_profile({"permission": "read-only"})
    assert p["permission_mode"] == "plan" and p["permission"] == "plan"
    p = ap.resolve_agent_profile({"permission_mode": "accept-edits"})
    assert p["permission_mode"] == "acceptEdits"
    p = ap.resolve_agent_profile({"permission": {"bash": "deny", "edit": True}})
    assert p["permission_dict"] == {"bash": "deny", "edit": True}
    assert p["permission_mode"] is None and p["permission"] == p["permission_dict"]
    p = ap.resolve_agent_profile({"permission": "nonsense"})
    assert p["permission"] is None and "invalid_permission" in p["warnings"]


def test_resolve_profile_temperature():
    p = ap.resolve_agent_profile({"temperature": "0.25"})
    assert p["temperature"] == 0.25
    p = ap.resolve_agent_profile({"temperature": 9})
    assert p["temperature"] is None and "invalid_temperature" in p["warnings"]


def test_resolve_profile_full_access_restrictions():
    d = {"name": "s", "tools": ["*"]}
    p = ap.resolve_agent_profile(d)
    assert p["tools_star"] and p["full_access_explicit"] is True
    for kw in ({"external_profile": True}, {"from_sub": True}, {"tools_allow": ["x"]},
               {"tools_deny": ["run"]}, {"sandbox": "restricted"}):
        p = ap.resolve_agent_profile(d, **kw)
        assert p["tools_star"] is True and p["full_access_explicit"] is False, kw
        assert "full_access_blocked" in p["warnings"]
    p = ap.resolve_agent_profile({"tools": ["read_file"]})
    assert p["tools_star"] is False and p["full_access_explicit"] is False


# ---------------- agent_defs frontmatter ----------------

def test_parse_agent_md_profile_fields():
    a = ad.parse_agent_md("---\nname: prof\npermission: read-only\nsteps: 7\n"
                          "temperature: 0.3\nmode: sub\n---\nBody prompt\n")
    assert a["permission"] == "plan"
    assert a["steps"] == 7
    assert a["temperature"] == 0.3
    assert a["mode"] == "subagent"


def test_parse_agent_md_permission_alias_keys():
    for key in ("permission_mode", "permission-mode"):
        a = ad.parse_agent_md("---\nname: al\n%s: accept-edits\n---\nBody\n" % key)
        assert a["permission"] == "acceptEdits", key
        assert a["permission_mode"] == "acceptEdits", key


def test_parse_agent_md_permission_json_dict():
    a = ad.parse_agent_md('---\nname: pd\npermission: {"bash": "deny", "edit": true}\n---\nBody\n')
    assert a["permission"] == {"bash": "deny", "edit": True}
    assert "permission_mode" not in a


def test_parse_agent_md_out_of_range_ignored():
    a = ad.parse_agent_md("---\nname: bad\npermission: bogus\nsteps: 999\n"
                          "temperature: 5\nmode: zzz\n---\nBody\n")
    assert a is not None
    for k in ("permission", "steps", "temperature", "mode"):
        assert k not in a, k
    a = ad.parse_agent_md("---\nname: bad2\nsteps: 0\ntemperature: -1\n---\nBody\n")
    assert "steps" not in a and "temperature" not in a


def test_parse_agent_md_no_profile_fields_by_default():
    a = ad.parse_agent_md("---\nname: plain\n---\nBody\n")
    for k in ("permission", "permission_mode", "steps", "temperature", "mode"):
        assert k not in a


def test_as_agent_types_profile_fields(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("GAMA_AGENTS_DIRS", raising=False)
    d = tmp_path / "proj" / ".gama" / "agents"
    d.mkdir(parents=True)
    (d / "withprof.md").write_text(
        "---\nname: withprof\npermission: plan\nsteps: 4\ntemperature: 1.0\nmode: subagent\n---\nPrompt\n",
        encoding="utf-8")
    (d / "noprof.md").write_text("---\nname: noprof\n---\nPrompt\n", encoding="utf-8")
    items = {x["type"]: x for x in ad.as_agent_types(str(tmp_path / "proj"))}
    w = items["withprof"]
    assert w["permission"] == "plan" and w["steps"] == 4
    assert w["temperature"] == 1.0 and w["mode"] == "subagent"
    n = items["noprof"]
    for k in ("permission", "steps", "temperature", "mode"):
        assert k not in n


# ---------------- tool_subagent profile application ----------------

class _FakePM:
    def __init__(self):
        self.calls = []

    def set_mode(self, sid, mode):
        self.calls.append(("set", sid, mode))

    def current_mode(self, sid):
        return "parent-mode"

    def clear_mode(self, sid):
        self.calls.append(("clear", sid))

    def child_profile_for_sid(self, sid, kind=None, **kw):
        return None


class _FakePP:
    @staticmethod
    def set_active_profile(p):
        return "tok"

    @staticmethod
    def reset_active_profile(t):
        pass


@pytest.fixture
def fake_perm(monkeypatch):
    pm = _FakePM()
    monkeypatch.setitem(sys.modules, "gama_permission_modes", pm)
    monkeypatch.setitem(sys.modules, "gama_permission_profiles", _FakePP)
    return pm


def _harness(agent_types=(), ext=False, superadmin=False, cur_sid="parent", sess_meta=True):
    rec = types.SimpleNamespace(run=[], grants=[], active_set=[], hist=[], logs=[], saves=[])
    cur = contextvars.ContextVar("sid", default=cur_sid)
    tok = contextvars.ContextVar("tok", default="")
    chat = contextvars.ContextVar("chat", default=None)
    tls = threading.local()

    def run_bounded(task, sid=None, max_steps=None, model=None, timeout=None):
        rec.run.append({"sid": sid, "max_steps": max_steps})
        return {"ok": True, "say": "done", "steps": 2, "engine": "e"}

    h = types.SimpleNamespace(
        _BUDGET_TLS=threading.local(), _CHAT_HIST_CTX=chat, _CUR_SID_V=cur, _CUR_TOKEN_V=tok,
        _MISSING=object(), _PUBMEM=None, _REQ_USAGE={}, _REQ_USAGE_LOCK=threading.Lock(),
        _REQ_USAGE_ORDER=[], _SUBAGENT_MAX_DEPTH=2, _SUBAGENT_MAX_STEPS=20,
        _SUBAGENT_RESTRICTED_TOOLS=("run", "fs_write"), _SUBAGENT_TIMEOUT=600.0,
        _SUB_DEPTH=threading.local(), _TOOLSPEC_TLS=tls,
        _USAGE={"prompt": 0, "completion": 0, "cache_hit": 0, "cost_usd": 0.0, "calls": 0},
        _USAGE_LOCK=threading.Lock(), _WT_TLS=threading.local(),
        _agent_types_all=lambda: list(agent_types),
        _budget_begin=lambda: None, _budget_precheck=lambda *a, **k: None,
        _budget_state=lambda: (0.0, 0, 0), _budget_status=lambda sid: {},
        _cwd_effective=lambda: "/cwd", _external_profile=lambda: ext,
        _grant_set=lambda sid, lvl, ttl=None: rec.grants.append((sid, lvl)),
        _hist_user_begin=lambda sid, t: None, _hk_emit=lambda n, p: None,
        _known_tool_names=lambda: ["read_file", "run", "fs_write", "grep"],
        _live_begin=lambda sid, t: None, _live_end=lambda sid: None,
        _live_track_model=lambda sid, m: None,
        _llm_ctx_get=lambda k: "o", _llm_ctx_set=lambda **kw: None,
        _model_canonical=lambda: "canon", _model_override_get=lambda: "",
        _no_limit=lambda: False, _product_desktop=lambda: False, _req_usage=lambda r: {},
        _run_agent_bounded=run_bounded,
        _running_add=lambda s: None, _running_del=lambda s: None,
        _sess_owner_claim=lambda s, t: None, _sess_owner_ok=lambda s, t: True,
        _sess_persist=lambda: None, _stop_flagged=lambda s: False,
        _subagent_active_set=lambda sid, r: rec.active_set.append((sid, r)),
        _subagent_active_update=lambda sid, **kw: None,
        _subagent_build_prompt=lambda role, t, d: t,
        _subagent_hist_add=lambda r: rec.hist.append(r),
        _subagent_link_bg=lambda *a, **k: None,
        _subagent_spec=lambda allow, deny, sb: (None, [], "none") if (
            allow is None and deny is None and str(sb).lower() != "restricted") else ("read_file,grep", [], str(sb)),
        _subagent_spend_add=lambda u: None,
        _subagent_wait_background=lambda sid, start_ts=None, timeout_s=None: {"waited_s": 0, "items": [], "pending": 0},
        _subagent_worktree_create=lambda *a, **k: ("/tmp/x", {}),
        _subagent_worktree_finish=lambda *a, **k: {},
        _superadmin=lambda sid: superadmin, _token_admin_ok=lambda: False,
        _tool_canon=lambda n: str(n).strip().lower(), _toolset_allowed=lambda n: True,
        _toolset_current=lambda: None, _workdir_directive_root=lambda: (None, ""),
        emit_event=lambda e: None, hashlib=hashlib, log=lambda m: rec.logs.append(m), os=os,
        stop_requested=lambda s: False,
        time=types.SimpleNamespace(time=lambda: 1000.0, time_ns=lambda: 123456789),
    )
    if sess_meta:
        h.SESS_META = {}
        h._sess_meta_save = lambda: rec.saves.append(1)
    h.rec = rec
    return h


def test_tool_subagent_primary_agent_rejected(fake_perm):
    h = _harness([{"type": "boss", "tools": ["read_file"], "mode": "primary"}])
    r = gts.tool_subagent(h, "task", agent="boss")
    assert r["ok"] is False and r["guard"] == "agent_mode"
    assert "primary" in r["err"]
    assert h.rec.run == []


def test_tool_subagent_subagent_mode_allowed_and_result_fields(fake_perm):
    h = _harness([{"type": "worker", "tools": ["read_file"], "mode": "subagent",
                   "permission": "plan", "permission_mode": "plan", "temperature": 0.4}])
    r = gts.tool_subagent(h, "task", agent="worker")
    assert r["ok"] is True
    assert r["agent_mode"] == "subagent"
    assert r["agent_permission"] == "plan"
    assert r["temperature"] == 0.4


def test_tool_subagent_no_profile_fields_none(fake_perm):
    h = _harness()
    r = gts.tool_subagent(h, "task")
    assert r["ok"] is True
    assert r["agent_mode"] == "all" and r["agent_permission"] is None and r["temperature"] is None


def test_tool_subagent_steps_from_def_and_caller_priority(fake_perm):
    defs = [{"type": "stp", "tools": ["read_file"], "steps": 5}]
    h = _harness(defs)
    gts.tool_subagent(h, "task", agent="stp")
    assert h.rec.run[0]["max_steps"] == 5
    h = _harness(defs)
    gts.tool_subagent(h, "task", agent="stp", max_steps=3)
    assert h.rec.run[0]["max_steps"] == 3
    # def steps clamped to _SUBAGENT_MAX_STEPS (20)
    h = _harness([{"type": "big", "tools": ["read_file"], "steps": 150}])
    gts.tool_subagent(h, "task", agent="big")
    assert h.rec.run[0]["max_steps"] == 20


def test_tool_subagent_permission_mode_set_on_child(fake_perm):
    h = _harness([{"type": "pm", "tools": ["read_file"], "permission": "plan", "permission_mode": "plan"}])
    r = gts.tool_subagent(h, "task", agent="pm")
    sets = [c for c in fake_perm.calls if c[0] == "set"]
    assert sets and sets[0][1] == r["sub_sid"] and sets[0][2] == "plan"
    # without profile permission: inherits parent mode
    fake_perm.calls.clear()
    h = _harness()
    r = gts.tool_subagent(h, "task")
    sets = [c for c in fake_perm.calls if c[0] == "set"]
    assert sets and sets[0][2] == "parent-mode"


def test_tool_subagent_explicit_star_requires_privileged_parent(fake_perm):
    d = [{"type": "star", "tools": ["*"]}]
    h = _harness(d)
    r = gts.tool_subagent(h, "task", agent="star")
    assert r["ok"] is True and r["full_access"] is False and h.rec.grants == []
    h = _harness(d, superadmin=True)
    r = gts.tool_subagent(h, "task", agent="star")
    assert r["ok"] is True and r["full_access"] is True
    assert (r["sub_sid"], "superadmin") in h.rec.grants
    assert r["tools_restricted"] is False


def test_tool_subagent_star_not_granted_external_or_from_sub_or_restricted(fake_perm):
    d = [{"type": "star", "tools": ["*"]}]
    h = _harness(d, ext=True, superadmin=True)
    r = gts.tool_subagent(h, "task", agent="star")
    assert r["full_access"] is False and h.rec.grants == []
    h = _harness(d, cur_sid="sub-parent", superadmin=True)
    r = gts.tool_subagent(h, "task", agent="star")
    assert r["full_access"] is False and h.rec.grants == []
    h = _harness(d, superadmin=True)
    r = gts.tool_subagent(h, "task", agent="star", tools_deny=["run"])
    assert r["full_access"] is False and h.rec.grants == []


def test_tool_subagent_non_star_agent_not_full_access(fake_perm):
    h = _harness([{"type": "ro", "tools": ["read_file"]}])
    r = gts.tool_subagent(h, "task", agent="ro")
    assert r["full_access"] is False and h.rec.grants == []


def test_tool_subagent_durable_sess_meta(fake_perm):
    h = _harness([{"type": "dur", "tools": ["read_file"], "mode": "subagent"}], cur_sid="parent-1")
    r = gts.tool_subagent(h, "task", agent="dur", description="my desc")
    m = h.SESS_META[r["sub_sid"]]
    assert m["parent_sid"] == "parent-1"
    assert m["role"] == "dur"
    assert m["description"] == "my desc"
    assert m["model"] == "canon"
    assert m["agent_mode"] == "subagent"
    assert h.rec.saves, "_sess_meta_save should be called"


def test_tool_subagent_sess_meta_missing_is_fail_open(fake_perm):
    h = _harness(sess_meta=False)
    assert gts.tool_subagent(h, "task")["ok"] is True


def test_tool_subagent_resets_then_clears_cancel_token(fake_perm):
    from gama_core.agent import cancel_token as ct
    seen = {}
    h = _harness()

    def run_bounded(task, sid=None, max_steps=None, model=None, timeout=None):
        seen["cancelled_during"] = ct.is_cancelled(sid)
        ct.cancel_sid(sid, "x")
        seen["after_cancel"] = ct.is_cancelled(sid)
        return {"ok": True, "say": "d", "steps": 1}

    h._run_agent_bounded = run_bounded
    # stale cancelled token from previous life must be reset
    r = gts.tool_subagent(h, "task")
    assert seen["cancelled_during"] is False and seen["after_cancel"] is True
    # cleared afterwards
    assert ct.is_cancelled(r["sub_sid"]) is False


def test_tool_subagent_active_rec_has_profile_metadata(fake_perm):
    h = _harness([{"type": "meta", "tools": ["read_file"], "mode": "all", "temperature": 1.5,
                   "permission": "ask", "permission_mode": "ask"}])
    gts.tool_subagent(h, "task", agent="meta")
    rec = h.rec.active_set[0][1]
    assert rec["agent_mode"] == "all" and rec["agent_permission"] == "ask" and rec["temperature"] == 1.5
    assert rec["full_access"] is False


# ---------------- batch queue ----------------

class _CV:
    def __init__(self, v=""):
        self.v = v

    def get(self, default=None):
        return self.v

    def set(self, v):
        self.v = v


def _bns(tool_subagent, **kw):
    d = dict(
        _BG_SUBS={}, _BG_SUBS_LOCK=threading.RLock(),
        _ACTIVE_SUBS={}, _ACTIVE_SUBS_LOCK=threading.RLock(),
        _CUR_SID_V=_CV("parent"), _CUR_TOKEN_V=_CV("tok"), _CUR_USER_V=_CV("u"),
        _PLAN_MODE_V=_CV(""), _PROFILE_V=types.SimpleNamespace(val="prof"),
        _MISSING=object(), _SUBAGENT_BG_MAX=2, _SUBAGENT_MAX_DEPTH=1, _SUBAGENT_MAX_STEPS=20,
        _SUB_DEPTH=types.SimpleNamespace(d=0), _TOOLSPEC_TLS=types.SimpleNamespace(),
        _bg_subs_ensure_loaded=lambda: None, _bg_subs_notify=lambda *a, **k: None,
        _bg_subs_save=lambda: None, _external_profile=lambda: False,
        _model_override_get=lambda: None, _model_override_set=lambda m: None,
        _no_limit=lambda: False, _plan_mode_set=lambda m: None, _profile=lambda: "p",
        _push_notify_async=lambda *a, **k: None, _set_cur_sid=lambda s: None,
        _set_profile=lambda p: None, _superadmin=lambda s: False, _threading=threading,
        _token_admin_ok=lambda: False, emit_event=lambda e: None, log=lambda m: None,
        time=_time, tool_subagent=tool_subagent,
        _deadline_mark=lambda k: None, _stop_flag_set=lambda k: None, os=os,
    )
    d.update(kw)
    return types.SimpleNamespace(**d)


def _fast_ts(calls=None, lock=None):
    def ts(task, **k):
        if calls is not None:
            calls.append(task)
        return {"ok": True, "say": "r:" + task, "steps": 1, "sub_sid": "sub-" + task}
    return ts


def test_batch_all_tasks_queued_not_truncated(monkeypatch):
    monkeypatch.setenv("GAMA_SUBAGENT_BATCH_MAX", "2")
    monkeypatch.delenv("GAMA_SUBAGENT_BATCH_QUEUE_MAX", raising=False)
    calls = []
    h = _bns(_fast_ts(calls))
    r = st.tool_subagent_batch(h, {"tasks": ["t%d" % i for i in range(6)]})
    assert r["ok"] is True
    assert r["count"] == 6 and r["requested"] == 6
    assert r["queued"] == 4 and r["max_parallel"] == 2
    assert "truncated" not in r
    assert sorted(calls) == sorted("t%d" % i for i in range(6))
    assert [x["task"] for x in r["results"]] == ["t%d" % i for i in range(6)]


def test_batch_small_has_no_queue(monkeypatch):
    monkeypatch.setenv("GAMA_SUBAGENT_BATCH_MAX", "4")
    h = _bns(_fast_ts())
    r = st.tool_subagent_batch(h, {"tasks": ["a", "b"]})
    assert r["queued"] == 0 and r["max_parallel"] == 2 and r["count"] == 2


def test_batch_concurrency_bounded(monkeypatch):
    monkeypatch.setenv("GAMA_SUBAGENT_BATCH_MAX", "2")
    lock = threading.Lock()
    cur = {"n": 0, "max": 0}

    def ts(task, **k):
        with lock:
            cur["n"] += 1
            cur["max"] = max(cur["max"], cur["n"])
        _time.sleep(0.02)
        with lock:
            cur["n"] -= 1
        return {"ok": True, "say": task}

    r = st.tool_subagent_batch(_bns(ts), {"tasks": ["t%d" % i for i in range(6)]})
    assert r["count"] == 6 and cur["max"] <= 2


def test_batch_queue_max_truncates_only_over_limit(monkeypatch):
    monkeypatch.setenv("GAMA_SUBAGENT_BATCH_MAX", "2")
    monkeypatch.setenv("GAMA_SUBAGENT_BATCH_QUEUE_MAX", "5")
    calls = []
    r = st.tool_subagent_batch(_bns(_fast_ts(calls)), {"tasks": ["t%d" % i for i in range(8)]})
    assert r["count"] == 5 and r["requested"] == 8
    assert r["truncated"] == 3 and r["max_tasks"] == 5
    assert r["queued"] == 3 and len(calls) == 5


def test_batch_queue_max_never_below_batch_max(monkeypatch):
    monkeypatch.setenv("GAMA_SUBAGENT_BATCH_MAX", "4")
    monkeypatch.setenv("GAMA_SUBAGENT_BATCH_QUEUE_MAX", "1")
    r = st.tool_subagent_batch(_bns(_fast_ts()), {"tasks": ["t%d" % i for i in range(6)]})
    assert r["count"] == 4 and r["truncated"] == 2 and r["max_tasks"] == 4


def test_batch_child_fanout_caps_parallel_to_two_but_queues_all(monkeypatch):
    monkeypatch.setenv("GAMA_SUBAGENT_BATCH_MAX", "8")
    monkeypatch.delenv("GAMA_SUBAGENT_BATCH_QUEUE_MAX", raising=False)
    calls = []
    h = _bns(_fast_ts(calls), _CUR_SID_V=_CV("sub-abc"), _SUBAGENT_MAX_DEPTH=2)
    r = st.tool_subagent_batch(h, {"tasks": ["t%d" % i for i in range(5)]})
    assert r["ok"] is True
    assert r["count"] == 5 and r["max_parallel"] == 2 and r["queued"] == 3
    assert "truncated" not in r and len(calls) == 5


def test_batch_invalid_tasks():
    r = st.tool_subagent_batch(_bns(_fast_ts()), {"tasks": []})
    assert r["ok"] is False and "queue up to" in r["err"]
    assert st.tool_subagent_batch(_bns(_fast_ts()), {})["ok"] is False


# ---------------- bg queue ----------------

class _Gate:
    """tool_subagent that blocks until released per task."""

    def __init__(self):
        self.events = {}
        self.started = []
        self.lock = threading.Lock()

    def ev(self, task):
        with self.lock:
            return self.events.setdefault(task, threading.Event())

    def __call__(self, task, **k):
        with self.lock:
            self.started.append(task)
        self.ev(task).wait(3.0)
        return {"ok": True, "say": "r:" + task, "steps": 1, "sub_sid": "sub-" + task}


def _wait(cond, timeout=2.0):
    end = _time.time() + timeout
    while _time.time() < end:
        if cond():
            return True
        _time.sleep(0.005)
    return bool(cond())


@pytest.fixture(autouse=True)
def _clear_bg_queue():
    st._BG_QUEUE.clear()
    yield
    st._BG_QUEUE.clear()


def test_bg_at_limit_queues_with_position():
    gate = _Gate()
    h = _bns(gate, _SUBAGENT_BG_MAX=1)
    try:
        r1 = st.tool_subagent_bg(h, {"task": "a"})
        assert r1["status"] == "running"
        r2 = st.tool_subagent_bg(h, {"task": "b"})
        r3 = st.tool_subagent_bg(h, {"task": "c"})
        assert r2["ok"] and r2["status"] == "queued" and r2["queue_position"] == 1
        assert r3["status"] == "queued" and r3["queue_position"] == 2
        assert "busy" not in r2
        assert h._BG_SUBS[r2["id"]]["status"] == "queued"
        assert r2["id"] in st._BG_QUEUE and r3["id"] in st._BG_QUEUE
        assert _wait(lambda: gate.started == ["a"]) and gate.started == ["a"]
    finally:
        for t in "abc":
            gate.ev(t).set()


def test_bg_drain_runs_all_queued_in_order_after_completion():
    gate = _Gate()
    h = _bns(gate, _SUBAGENT_BG_MAX=1)
    ids = []
    try:
        for t in ("a", "b", "c"):
            ids.append(st.tool_subagent_bg(h, {"task": t})["id"])
        assert gate.started == ["a"] or _wait(lambda: gate.started == ["a"])
        gate.ev("a").set()
        assert _wait(lambda: "b" in gate.started)
        assert h._BG_SUBS[ids[1]]["status"] in ("running", "done")
        assert "c" not in gate.started or h._BG_SUBS[ids[1]]["status"] == "done"
        gate.ev("b").set()
        assert _wait(lambda: "c" in gate.started)
        gate.ev("c").set()
        assert _wait(lambda: all(h._BG_SUBS[i]["status"] == "done" for i in ids))
        assert gate.started == ["a", "b", "c"]
        assert all(h._BG_SUBS[i]["ok"] is True for i in ids)
        assert st._BG_QUEUE == {}
    finally:
        for t in "abc":
            gate.ev(t).set()


def test_bg_cancelled_queued_never_starts():
    gate = _Gate()
    h = _bns(gate, _SUBAGENT_BG_MAX=1)
    try:
        st.tool_subagent_bg(h, {"task": "a"})
        rb = st.tool_subagent_bg(h, {"task": "b"})
        rc = st.tool_subagent_bg(h, {"task": "c"})
        assert rb["status"] == "queued"
        with h._BG_SUBS_LOCK:
            h._BG_SUBS[rb["id"]]["status"] = "cancelled"
        gate.ev("a").set()
        assert _wait(lambda: "c" in gate.started)
        gate.ev("c").set()
        assert _wait(lambda: h._BG_SUBS[rc["id"]]["status"] == "done")
        assert "b" not in gate.started
        assert h._BG_SUBS[rb["id"]]["status"] == "cancelled"
        assert rb["id"] not in st._BG_QUEUE
    finally:
        for t in "abc":
            gate.ev(t).set()


def test_bg_under_limit_runs_immediately():
    gate = _Gate()
    h = _bns(gate, _SUBAGENT_BG_MAX=3)
    try:
        r = [st.tool_subagent_bg(h, {"task": t}) for t in ("a", "b")]
        assert all(x["status"] == "running" for x in r)
        assert _wait(lambda: sorted(gate.started) == ["a", "b"])
        assert st._BG_QUEUE == {}
    finally:
        for t in "ab":
            gate.ev(t).set()


def test_as_agent_types_star_env_opt_in(tmp_path, monkeypatch):
    from gama_core.integrations import agent_defs as ad
    d = tmp_path / ".gama" / "agents"
    d.mkdir(parents=True)
    (d / "star.md").write_text("---\nname: star\nsteps: 3\ntools: '*'\n---\nBody\n", encoding="utf-8")
    monkeypatch.delenv("GAMA_AGENT_STAR_FULL", raising=False)
    got = {a["type"]: a for a in ad.as_agent_types(str(tmp_path))}
    assert got["star"]["tools"] == ad.READONLY_DEFAULT_TOOLS
    monkeypatch.setenv("GAMA_AGENT_STAR_FULL", "1")
    got2 = {a["type"]: a for a in ad.as_agent_types(str(tmp_path))}
    assert got2["star"]["tools"] == ["*"]
    assert got2["star"]["steps"] == 3


def test_star_agent_does_not_elevate_unprivileged_parent(tmp_path):
    from gama_core.agent.agent_profile import resolve_agent_profile
    prof = resolve_agent_profile({"tools": ["*"]}, fallback_steps=8, max_steps=20,
                                 external_profile=False, from_sub=False,
                                 tools_allow=None, tools_deny=None, sandbox="auto")
    assert prof["full_access_explicit"] is True
    # tool_subagent must still require _parent_full; verify source gate
    import inspect
    from gama_core.tools import tool_subagent as ts
    src = inspect.getsource(ts.tool_subagent)
    assert "_eff_full = bool(_parent_full and not _restricted_req" in src
    assert "(_parent_full or _prof_star)" not in src
