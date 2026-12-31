"""Offline characterization tests for gama_replay_guard.replay_guard and harness wrapper."""
import os
import re
import sys
import json
import threading
import types

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from gama_replay_guard import replay_guard  # noqa: E402


def _norm(t):
    return " ".join(str(t or "").lower().split())


def _sig(traj):
    if not traj:
        return ""
    t = traj[0] if isinstance(traj[0], dict) else {}
    return str(t.get("tool") or t.get("name") or "") + "|" + json.dumps(t.get("args") or {}, sort_keys=True)


def make_h(bypass=False, **over):
    logs = []
    h = types.SimpleNamespace(
        _LAST_TURN={},
        _LAST_TURN_LOCK=threading.Lock(),
        _MUT_SHELL_REPLAY_RE=re.compile(r"(?i)\b(rm|mv|cp|dd|tee|chmod|kill)\b"),
        _READONLY_REPLAY_RE=re.compile(r"(?i)\b(hc|shell|echo|ls|cat|status)\b"),
        _READONLY_REPLAY_TOOLS={"hc", "hands", "gamashell"},
        _RESUME_RE=re.compile(r"^(nastavi|continue|resume)\b"),
        _norm_text=_norm,
        _repeat_bypass=lambda t: bypass,
        _traj_sig=_sig,
        json=json,
        log=lambda m: logs.append(m),
        re=re,
    )
    for k, v in over.items():
        setattr(h, k, v)
    h.logs = logs
    return h


def traj(tool="deploy", **args):
    return [{"tool": tool, "args": args or {"target": "server-alpha"}}]


def out_for(tool="deploy", **args):
    return {"ok": True, "trajectory": traj(tool, **args)}


def seed(h, sid, text, tr):
    h._LAST_TURN[str(sid)] = (_norm(text), _sig(tr))


def test_non_dict_out_returns_false():
    h = make_h()
    assert replay_guard(h, "x", "s", None) is False
    assert replay_guard(h, "x", "s", [1]) is False
    assert h._LAST_TURN == {}


def test_empty_trajectory_no_sig():
    h = make_h()
    out = {"ok": True}
    assert replay_guard(h, "x", "s", out) is False
    assert h._LAST_TURN == {}
    assert out == {"ok": True}


def test_first_turn_records_state():
    h = make_h()
    out = out_for()
    assert replay_guard(h, "Prvi Zahtjev", 7, out) is False
    assert h._LAST_TURN["7"] == (_norm("Prvi Zahtjev"), _sig(out["trajectory"]))
    assert out["ok"] is True


def test_different_sig_updates_no_stale():
    h = make_h()
    seed(h, "s", "old", traj("other", target="x"))
    out = out_for()
    assert replay_guard(h, "new text", "s", out) is False
    assert h._LAST_TURN["s"][0] == "new text"


def test_same_text_skip():
    h = make_h()
    out = out_for()
    seed(h, "s", "Ponovi  to", out["trajectory"])
    assert replay_guard(h, "ponovi to", "s", out) is False
    assert out["ok"] is True and "replay_suspected" not in out


def test_stale_replay_detected_and_mutates_out():
    h = make_h()
    out = out_for()
    seed(h, "s", "deploy server-alpha now", out["trajectory"])
    assert replay_guard(h, "something totally different", "s", out) is True
    assert out["ok"] is False
    assert out["verified"] is False
    assert out["replay_suspected"] is True
    assert out["replay_tool"] == "deploy"
    assert "deploy" in out["say"]
    assert any(m.startswith("REPLAY_STALE_TOOL_V1: sid=s tool=deploy") for m in h.logs)
    assert h._LAST_TURN["s"][0] == "something totally different"


def test_stale_returns_real_bool():
    h = make_h()
    out = out_for()
    seed(h, "s", "deploy server-alpha", out["trajectory"])
    assert replay_guard(h, "zzz", "s", out) is True


def test_current_text_mentions_token_not_stale():
    h = make_h()
    out = out_for()
    seed(h, "s", "deploy server-alpha", out["trajectory"])
    assert replay_guard(h, "again server-alpha please", "s", out) is False
    assert out["ok"] is True


def test_prev_text_not_containing_tokens_not_stale():
    h = make_h()
    out = out_for()
    seed(h, "s", "unrelated words here", out["trajectory"])
    assert replay_guard(h, "other thing", "s", out) is False


def test_bypass_repeat_skips_and_records():
    h = make_h(bypass=True)
    out = out_for()
    seed(h, "s", "deploy server-alpha", out["trajectory"])
    assert replay_guard(h, "ponovi", "s", out) is False
    assert out["ok"] is True
    assert h._LAST_TURN["s"][0] == "ponovi"


def test_resume_regex_skips():
    h = make_h()
    out = out_for()
    seed(h, "s", "deploy server-alpha", out["trajectory"])
    assert replay_guard(h, "Nastavi dalje", "s", out) is False
    assert "replay_suspected" not in out
    assert h._LAST_TURN["s"][0] == "nastavi dalje"


def test_resume_regex_exception_is_swallowed():
    class Bad:
        def match(self, _):
            raise RuntimeError("boom")

    h = make_h(_RESUME_RE=Bad())
    out = out_for()
    seed(h, "s", "deploy server-alpha", out["trajectory"])
    assert replay_guard(h, "zzz", "s", out) is True


def test_readonly_tool_not_stale():
    h = make_h()
    out = out_for("hc", target="server-alpha")
    seed(h, "s", "hc server-alpha", out["trajectory"])
    assert replay_guard(h, "zzz", "s", out) is False
    assert out["ok"] is True


def test_readonly_tool_names_subset_without_regex():
    h = make_h(_READONLY_REPLAY_RE=re.compile(r"(?!x)x"))
    out = out_for("hands", target="server-alpha")
    seed(h, "s", "hands server-alpha", out["trajectory"])
    assert replay_guard(h, "zzz", "s", out) is False


def test_readonly_regex_in_args_not_stale():
    h = make_h()
    out = out_for("deploy", cmd="ls /srv/data")
    seed(h, "s", "deploy srv data", out["trajectory"])
    assert replay_guard(h, "zzz", "s", out) is False


def test_mutating_shell_overrides_readonly():
    h = make_h()
    out = out_for("hc", cmd="rm -rf /tmpdir-target")
    seed(h, "s", "hc tmpdir-target", out["trajectory"])
    assert replay_guard(h, "zzz", "s", out) is True
    assert out["replay_tool"] == "hc"


def test_mutating_overrides_readonly_tools_subset():
    h = make_h()
    out = out_for("gamashell", cmd="chmod 777 server-alpha")
    seed(h, "s", "gamashell server-alpha", out["trajectory"])
    assert replay_guard(h, "zzz", "s", out) is True


def test_tool_name_via_name_key_and_blank():
    h = make_h()
    tr = [{"name": "HC", "args": {"t": "server-alpha"}}, "junk", {"args": {}}]
    out = {"trajectory": tr}
    h._LAST_TURN["s"] = (_norm("hc server-alpha"), _sig(tr))
    # blank tool name discarded; "hc" lowercase subset of readonly -> not stale
    assert replay_guard(h, "zzz", "s", out) is False


def test_ignored_tokens_only_not_stale():
    h = make_h()
    tr = [{"tool": "deploy", "args": {"a": True, "b": None, "c": "echo"}}]
    out = {"trajectory": tr}
    h._LAST_TURN["s"] = ("true false null echo none", _sig(tr))
    assert replay_guard(h, "zzz", "s", out) is False


def test_short_tokens_ignored():
    h = make_h()
    tr = [{"tool": "deploy", "args": {"a": "abc"}}]
    out = {"trajectory": tr}
    h._LAST_TURN["s"] = ("abc", _sig(tr))
    assert replay_guard(h, "zzz", "s", out) is False


def test_sid_isolation_and_str_key():
    h = make_h()
    out = out_for()
    seed(h, "A", "deploy server-alpha", out["trajectory"])
    assert replay_guard(h, "zzz", "B", out) is False
    assert "B" in h._LAST_TURN and h._LAST_TURN["A"][0] == "deploy server-alpha"
    out2 = out_for()
    h._LAST_TURN["12"] = (_norm("deploy server-alpha"), _sig(out2["trajectory"]))
    assert replay_guard(h, "zzz", 12, out2) is True


def test_non_dict_trajectory_items_tolerated():
    h = make_h()
    tr = [{"tool": "deploy", "args": {"t": "server-alpha"}}, 5, None]
    out = {"trajectory": tr}
    h._LAST_TURN["s"] = ("deploy server-alpha", _sig(tr))
    assert replay_guard(h, "zzz", "s", out) is True


def test_none_args_ok():
    h = make_h()
    tr = [{"tool": "deploy", "args": None}]
    out = {"trajectory": tr}
    h._LAST_TURN["s"] = ("prev", _sig(tr))
    assert replay_guard(h, "zzz", "s", out) is False


def test_malformed_json_args_returns_false():
    h = make_h()
    tr = [{"tool": "deploy", "args": {"x": object()}}]
    out = {"trajectory": tr}
    h._LAST_TURN["s"] = ("prev", "deploy|{}")
    h._traj_sig = lambda t: "deploy|{}"
    assert replay_guard(h, "zzz", "s", out) is False
    assert "replay_suspected" not in out


def test_trajectory_not_iterable_returns_false():
    h = make_h()
    assert replay_guard(h, "x", "s", {"trajectory": 5}) is False


def test_lock_used_and_released():
    class CountLock:
        def __init__(self):
            self.n = 0
            self.held = False

        def __enter__(self):
            assert not self.held
            self.held = True
            self.n += 1

        def __exit__(self, *a):
            self.held = False

    lk = CountLock()
    h = make_h(_LAST_TURN_LOCK=lk)
    out = out_for()
    replay_guard(h, "a", "s", out)
    assert lk.n == 2 and not lk.held  # read + write
    seed(h, "s", "deploy server-alpha", out["trajectory"])
    lk.n = 0
    assert replay_guard(h, "zzz", "s", out) is True
    assert lk.n == 2 and not lk.held


def test_lock_not_held_during_log_or_bypass():
    h = make_h()
    seen = []

    def bypass(t):
        seen.append(h._LAST_TURN_LOCK.acquire(False))
        if seen[-1]:
            h._LAST_TURN_LOCK.release()
        return False

    h._repeat_bypass = bypass
    out = out_for()
    seed(h, "s", "deploy server-alpha", out["trajectory"])
    replay_guard(h, "zzz", "s", out)
    assert seen == [True]


def test_threads_concurrent_no_exception():
    h = make_h()
    errs = []

    def run(i):
        try:
            for j in range(50):
                replay_guard(h, "t%d" % j, "s%d" % (i % 3), out_for())
        except Exception as e:  # pragma: no cover
            errs.append(e)

    ts = [threading.Thread(target=run, args=(i,)) for i in range(6)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not errs


def test_exception_in_dependency_returns_false():
    def boom(_):
        raise ValueError("x")

    h = make_h(_norm_text=boom)
    assert replay_guard(h, "x", "s", out_for()) is False


def test_missing_dependency_returns_false():
    h = make_h()
    del h._RESUME_RE
    # attribute resolution happens before the try block
    with pytest.raises(AttributeError):
        replay_guard(h, "x", "s", out_for())


def test_wrapper_forwarding(monkeypatch):
    src = open(os.path.join(os.path.dirname(__file__), "..", "..", "gama_harness.py"),
               encoding="utf-8").read()
    assert "from gama_replay_guard import replay_guard as _replay_guard_core" in src
    assert "return _replay_guard_core(sys.modules[__name__], text, sid, out)" in src
    m = re.search(r"def _replay_guard\(text, sid, out\):\n(.*?)\n\n", src, re.S)
    assert m
    calls = []
    import gama_replay_guard as mod

    def fake(h, t, s, o):
        calls.append((h, t, s, o))
        return "sentinel"

    ns = {"sys": sys, "__name__": "fake_harness_ns", "_replay_guard_core": fake}
    fake_mod = types.ModuleType("fake_harness_ns")
    monkeypatch.setitem(sys.modules, "fake_harness_ns", fake_mod)
    exec("def _replay_guard(text, sid, out):\n" + m.group(1), ns)
    o = {}
    assert ns["_replay_guard"]("t", "s", o) == "sentinel"
    assert calls == [(fake_mod, "t", "s", o)]
    assert mod.replay_guard is replay_guard
