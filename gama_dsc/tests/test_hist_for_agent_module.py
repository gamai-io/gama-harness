"""Offline characterization tests for gama_hist_for_agent.hist_for_agent and the harness wrapper."""
import ast
import os as real_os
import sys
import types
from collections import deque
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import gama_hist_for_agent as mod  # noqa: E402
from gama_hist_for_agent import hist_for_agent  # noqa: E402


def U(c):
    return {"role": "user", "content": c}


def A(c):
    return {"role": "assistant", "content": c}


def S(c):
    return {"role": "system", "content": c}


def make_h(msgs=None, environ=None, deque_exc=None, dedupe=None, sig=None, ctx_exc=None, log_exc=None):
    h = types.SimpleNamespace()
    h.logs = []
    h.stats = []
    h.deque_calls = []

    def _sess_deque(sid):
        h.deque_calls.append(sid)
        if deque_exc:
            raise deque_exc
        return deque(msgs) if msgs is not None else deque()

    def log(m):
        if log_exc:
            raise log_exc
        h.logs.append(m)

    def _ctx_stat(sid, full, out, kind):
        if ctx_exc:
            raise ctx_exc
        h.stats.append((sid, full, out, kind))

    h._sess_deque = _sess_deque
    h.log = log
    h._ctx_stat = _ctx_stat
    h._hist_dedupe = dedupe or (lambda d: list(d))
    h._hist_sig = sig or (lambda t: str(t).strip().lower())
    h.os = types.SimpleNamespace(environ=dict(environ or {}))
    return h


def test_missing_deque_returns_empty_and_logs():
    h = make_h(deque_exc=KeyError("x"))
    assert hist_for_agent(h, "s1") == []
    assert h.logs == ["CTX_AGENT_CAP_V1 sid=s1 hist=0->0"]


def test_empty_deque():
    h = make_h([])
    assert hist_for_agent(h, "s") == []
    assert h.stats == [("s", [], [], "agent")]


def test_basic_shape_and_truncation():
    h = make_h([U("hi"), A("x" * 5000)])
    out = hist_for_agent(h, "s")
    assert out[0] == U("hi")
    assert out[1]["role"] == "assistant" and len(out[1]["content"]) == 4000
    assert set(out[0]) == {"role", "content"}


def test_filters_roles_and_empty_content():
    h = make_h([S("s"), {"role": "tool", "content": "t"}, U(""), U(None), "junk", U("ok")])
    assert hist_for_agent(h, "s") == [U("ok")]


def test_non_string_content_stringified():
    assert hist_for_agent(make_h([U(123)]), "s") == [U("123")]


def test_summary_kept_first_and_copied():
    summ = S("SAZETAK: prior")
    h = make_h([summ, U("a"), A("b")])
    out = hist_for_agent(h, "s")
    assert out[0] == summ and out[0] is not summ
    assert out[1:] == [U("a"), A("b")]
    assert h.logs == ["CTX_AGENT_CAP_V1 sid=s hist=2->3"]


def test_non_summary_system_dropped():
    assert hist_for_agent(make_h([S("other"), U("a")]), "s") == [U("a")]


def test_summary_not_counted_in_keep_window():
    summ = S("SAZETAK")
    msgs = [summ] + [U("m%d" % i) for i in range(5)]
    assert hist_for_agent(make_h(msgs), "s", keep=2) == [summ, U("m3"), U("m4")]


def test_keep_default_24():
    msgs = [U("m%d" % i) for i in range(30)]
    out = hist_for_agent(make_h(msgs), "s")
    assert len(out) == 24 and out[0]["content"] == "m6"


def test_keep_env():
    msgs = [U("m%d" % i) for i in range(30)]
    out = hist_for_agent(make_h(msgs, environ={"GAMA_HIST_KEEP_AGENT": "3"}), "s")
    assert [m["content"] for m in out] == ["m27", "m28", "m29"]


def test_keep_arg_overrides_env():
    msgs = [U("m%d" % i) for i in range(10)]
    out = hist_for_agent(make_h(msgs, environ={"GAMA_HIST_KEEP_AGENT": "3"}), "s", keep=2)
    assert len(out) == 2


def test_keep_env_parse_error_falls_back_to_40():
    msgs = [U("m%d" % i) for i in range(50)]
    out = hist_for_agent(make_h(msgs, environ={"GAMA_HIST_KEEP_AGENT": "abc"}), "s")
    assert len(out) == 40 and out[0]["content"] == "m10"


def test_keep_arg_parse_error_falls_back_to_40():
    msgs = [U("m%d" % i) for i in range(50)]
    assert len(hist_for_agent(make_h(msgs), "s", keep="zz")) == 40


@pytest.mark.parametrize("k", [0, -5])
def test_keep_clamped_to_at_least_one(k):
    msgs = [U("a"), U("b"), U("c")]
    assert hist_for_agent(make_h(msgs), "s", keep=k) == [U("c")]


def test_keep_string_numeric():
    msgs = [U("m%d" % i) for i in range(5)]
    assert len(hist_for_agent(make_h(msgs), "s", keep="2")) == 2


def test_hist_dedupe_applied_to_tail_window():
    seen = []

    def dd(d):
        seen.append(list(d))
        return d[:1]

    msgs = [U("a"), U("b"), U("c")]
    out = hist_for_agent(make_h(msgs, dedupe=dd), "s", keep=2)
    assert seen == [[U("b"), U("c")]]
    assert out == [U("b")]


def test_repeated_pair_dedup_drops_earlier():
    msgs = [U("q"), A("ans"), U("other"), A("o"), U("Q"), A("ANS")]
    out = hist_for_agent(make_h(msgs), "s")
    assert out == [U("other"), A("o"), U("Q"), A("ANS")]


def test_repeated_user_different_answer_kept():
    msgs = [U("q"), A("one"), U("q"), A("two")]
    assert hist_for_agent(make_h(msgs), "s") == msgs


def test_repeated_user_without_assistant_kept():
    msgs = [U("q"), U("q"), A("x")]
    assert hist_for_agent(make_h(msgs), "s") == msgs


def test_sig_error_swallowed_keeps_sequence():
    def bad(_t):
        raise RuntimeError("boom")

    msgs = [U("q"), A("a")]
    assert hist_for_agent(make_h(msgs, sig=bad), "s") == msgs


def test_empty_sig_not_deduped():
    msgs = [U("q"), A("a"), U("q"), A("a")]
    assert hist_for_agent(make_h(msgs, sig=lambda t: ""), "s") == msgs


def test_ctx_stat_called_with_full_deque_and_out():
    msgs = [U("a"), A("b"), U("c")]
    h = make_h(msgs)
    out = hist_for_agent(h, "sid", keep=1)
    assert h.stats == [("sid", msgs, out, "agent")]
    assert out == [U("c")]


def test_ctx_stat_error_swallowed():
    h = make_h([U("a")], ctx_exc=RuntimeError("x"))
    assert hist_for_agent(h, "s") == [U("a")]


def test_log_it_false_no_log():
    h = make_h([U("a")])
    hist_for_agent(h, "s", log_it=False)
    assert h.logs == []
    assert len(h.stats) == 1


def test_log_error_swallowed():
    h = make_h([U("a")], log_exc=RuntimeError("x"))
    assert hist_for_agent(h, "s") == [U("a")]
    assert len(h.stats) == 1


def test_log_sid_truncated_and_none():
    h = make_h([U("a")])
    hist_for_agent(h, "x" * 50)
    hist_for_agent(h, None)
    assert h.logs[0] == "CTX_AGENT_CAP_V1 sid=%s hist=1->1" % ("x" * 30)
    assert h.logs[1] == "CTX_AGENT_CAP_V1 sid= hist=1->1"


def test_input_not_mutated():
    msgs = [S("SAZETAK"), U("a")]
    out = hist_for_agent(make_h(msgs), "s")
    out[0]["content"] = "changed"
    assert msgs[0]["content"] == "SAZETAK"


def test_real_os_namespace_attr(monkeypatch):
    monkeypatch.delenv("GAMA_HIST_KEEP_AGENT", raising=False)
    h = make_h([U("a"), U("b")])
    h.os = real_os
    assert len(hist_for_agent(h, "s")) == 2


def test_module_exports():
    assert callable(mod.hist_for_agent)


# ---- harness wrapper (source-extracted so the heavy harness is not imported) ----
def _load_wrapper(monkeypatch, calls):
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_hist_for_agent")
    code = compile(ast.Module(body=[fn], type_ignores=[]), "gama_harness_wrapper", "exec")

    def core(harness, sid, keep=None, log_it=True):
        calls.append((harness, sid, keep, log_it))
        return ["ret"]

    fake_mod = types.ModuleType("fake_harness_ns")
    ns = {"__name__": "fake_harness_ns", "sys": sys, "_hist_for_agent_core": core}
    monkeypatch.setitem(sys.modules, "fake_harness_ns", fake_mod)
    exec(code, ns)
    return ns["_hist_for_agent"], fake_mod


def test_wrapper_defaults(monkeypatch):
    calls = []
    w, fake = _load_wrapper(monkeypatch, calls)
    assert w("sid") == ["ret"]
    assert calls == [(fake, "sid", None, True)]


def test_wrapper_keyword_forwarding(monkeypatch):
    calls = []
    w, fake = _load_wrapper(monkeypatch, calls)
    w("s2", keep=5, log_it=False)
    w("s3", 7, False)
    assert calls == [(fake, "s2", 5, False), (fake, "s3", 7, False)]


def test_wrapper_imports_core_from_module():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8")
    assert "from gama_hist_for_agent import hist_for_agent as _hist_for_agent_core" in src
