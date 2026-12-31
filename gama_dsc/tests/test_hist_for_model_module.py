"""Offline characterization tests for gama_hist_for_model.hist_for_model and its wrapper."""
import ast
import sys
import types
from collections import deque
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import gama_hist_for_model as mod  # noqa: E402
from gama_hist_for_model import hist_for_model  # noqa: E402


def U(content):
    return {"role": "user", "content": content}


def A(content):
    return {"role": "assistant", "content": content}


def S(content):
    return {"role": "system", "content": content}


def make_h(msgs=None, environ=None, deque_exc=None, dedupe=None, hard_facts=None,
           ctx_exc=None, log_exc=None):
    h = types.SimpleNamespace()
    h.logs = []
    h.stats = []
    h.deque_calls = []
    h.hard_fact_calls = []
    h.dedupe_calls = []

    def _sess_deque(sid):
        h.deque_calls.append(sid)
        if deque_exc:
            raise deque_exc
        return deque(msgs) if msgs is not None else deque()

    def _hist_dedupe(items):
        h.dedupe_calls.append(list(items))
        return (dedupe or (lambda values: list(values)))(items)

    def _hard_facts(sid):
        h.hard_fact_calls.append(sid)
        return hard_facts() if callable(hard_facts) else hard_facts

    def log(message):
        if log_exc:
            raise log_exc
        h.logs.append(message)

    def _ctx_stat(sid, full, out, kind):
        if ctx_exc:
            raise ctx_exc
        h.stats.append((sid, full, out, kind))

    h._sess_deque = _sess_deque
    h._hist_dedupe = _hist_dedupe
    h._hard_facts = _hard_facts
    h._ctx_stat = _ctx_stat
    h.log = log
    h.os = types.SimpleNamespace(environ=dict(environ or {}))
    return h


def test_missing_or_empty_deque_returns_empty_and_records_calls():
    missing = make_h(deque_exc=KeyError("missing"))
    assert hist_for_model(missing, "s1") == []
    assert missing.deque_calls == ["s1", "s1"]
    assert missing.hard_fact_calls == ["s1"]
    assert missing.stats == []

    empty = make_h([])
    assert hist_for_model(empty, "s2") == []
    assert empty.stats == [("s2", [], [], "chat")]
    assert empty.logs == ["CTX_HIST_V1 sid=s2 msgs=0 summary=0 hard=0"]


def test_keep_default_uses_model_then_agent_environment_and_custom_overrides():
    msgs = [U("m%d" % i) for i in range(90)]
    assert hist_for_model(make_h(msgs), "s")[0] == U("m10")
    assert hist_for_model(make_h(msgs, {"GAMA_HIST_KEEP_AGENT": "3"}), "s") == msgs[-3:]
    assert hist_for_model(make_h(msgs, {"GAMA_HIST_KEEP_MODEL": "2", "GAMA_HIST_KEEP_AGENT": "9"}), "s") == msgs[-2:]
    assert hist_for_model(make_h(msgs, {"GAMA_HIST_KEEP_MODEL": "2"}), "s", keep=4) == msgs[-4:]


def test_keep_invalid_environment_falls_back_and_invalid_argument_raises():
    msgs = [U("m%d" % i) for i in range(90)]
    assert hist_for_model(make_h(msgs, {"GAMA_HIST_KEEP_MODEL": "bad"}), "s")[0] == U("m10")
    with pytest.raises(ValueError):
        hist_for_model(make_h(msgs), "s", keep="bad")


@pytest.mark.parametrize("keep", [0, -5])
def test_keep_is_clamped_to_one(keep):
    assert hist_for_model(make_h([U("a"), U("b")]), "s", keep=keep) == [U("b")]


def test_summary_is_preserved_and_hard_facts_are_inserted_after_it():
    summary = S("SAZETAK: " + "x" * 10000)
    h = make_h([summary, U("old"), A("new")], hard_facts="fact-1\nfact-2")
    out = hist_for_model(h, "sid", keep=2)
    assert out == [
        S(("SAZETAK: " + "x" * 10000)[:9000]),
        S("TVRDI PODACI (deterministicki; ne mijenjaj):\nfact-1\nfact-2"),
        U("old"),
        A("new"),
    ]
    assert h.hard_fact_calls == ["sid"]
    assert h.logs == ["CTX_HIST_V1 sid=sid msgs=4 summary=1 hard=1"]


def test_summary_without_hard_facts_and_non_summary_system_are_shaped():
    h = make_h([S("other"), U("u"), A("a"), S("SAZETAK later")], hard_facts=None)
    assert hist_for_model(h, "s") == [U("u"), A("a")]
    h = make_h([S("SAZETAK"), U("u")])
    assert hist_for_model(h, "s") == [S("SAZETAK"), U("u")]


def test_dedupe_receives_tail_window_and_output_is_reversed_back():
    msgs = [U("a"), U("b"), A("c"), U("d")]

    def dedupe(items):
        return [items[0], items[-1]]

    h = make_h(msgs, dedupe=dedupe)
    assert hist_for_model(h, "s", keep=3) == [U("b"), U("d")]
    assert h.dedupe_calls == [[U("b"), A("c"), U("d")]]


@pytest.mark.parametrize("dedupe_result", ["abc", None])
def test_non_list_dedupe_result_is_not_normalized(dedupe_result):
    h = make_h([U("a")], dedupe=lambda _items: dedupe_result)
    if dedupe_result is None:
        with pytest.raises(TypeError):
            hist_for_model(h, "s")
    else:
        assert hist_for_model(h, "s") == []


def test_role_and_content_filtering_stringification_and_copying():
    h = make_h([S("SAZETAK"), U(""), U(None), {"role": "tool", "content": "x"},
                "junk", U(123), A("answer")])
    out = hist_for_model(h, "s")
    assert out == [S("SAZETAK"), U("123"), A("answer")]
    assert all(set(message) == {"role", "content"} for message in out)


@pytest.mark.parametrize("max_chars, expected", [(4000, 4000), (3, 3), (-2, 8)])
def test_max_chars_default_custom_negative_and_truncation(max_chars, expected):
    message = "0123456789"
    out = hist_for_model(make_h([U(message)]), "s", max_chars=max_chars)
    assert out == [U(message[:expected])]


def test_character_budget_stops_after_first_selected_message():
    h = make_h([U("a" * 4), A("b" * 4), U("c" * 4)], {"GAMA_HIST_CHARS": "5"})
    assert hist_for_model(h, "s") == [U("c" * 4)]


def test_hard_facts_none_empty_and_non_string_shapes():
    assert hist_for_model(make_h([U("u")], hard_facts=None), "s") == [U("u")]
    assert hist_for_model(make_h([U("u")], hard_facts=""), "s") == [U("u")]
    with pytest.raises(TypeError):
        hist_for_model(make_h([U("u")], hard_facts=["fact"]), "s")


def test_log_and_stats_errors_are_swallowed_but_core_errors_are_not():
    h = make_h([U("u")], ctx_exc=RuntimeError("stats"), log_exc=RuntimeError("log"))
    assert hist_for_model(h, "s") == [U("u")]
    with pytest.raises(RuntimeError, match="dedupe"):
        hist_for_model(make_h([U("u")], dedupe=lambda _items: (_ for _ in ()).throw(RuntimeError("dedupe"))), "s")


def test_module_exports():
    assert callable(mod.hist_for_model)


# Extract only the small wrapper function; importing gama_harness would make this
# characterization test depend on its unrelated runtime integrations.
def _load_wrapper(monkeypatch, calls):
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    fn = next(node for node in tree.body
              if isinstance(node, ast.FunctionDef) and node.name == "_hist_for_model")
    code = compile(ast.Module(body=[fn], type_ignores=[]), "gama_harness_wrapper", "exec")

    def core(harness, sid, keep=None, max_chars=4000):
        calls.append((harness, sid, keep, max_chars))
        return ["ret"]

    fake_harness = types.ModuleType("fake_harness_ns")
    ns = {"__name__": "fake_harness_ns", "sys": sys, "_hist_for_model_core": core}
    monkeypatch.setitem(sys.modules, "fake_harness_ns", fake_harness)
    exec(code, ns)
    return ns["_hist_for_model"], fake_harness


def test_wrapper_defaults(monkeypatch):
    calls = []
    wrapper, fake_harness = _load_wrapper(monkeypatch, calls)
    assert wrapper("sid") == ["ret"]
    assert calls == [(fake_harness, "sid", None, 4000)]


def test_wrapper_keyword_forwarding(monkeypatch):
    calls = []
    wrapper, fake_harness = _load_wrapper(monkeypatch, calls)
    wrapper("s1", keep=7, max_chars=123)
    wrapper("s2", 2, 9)
    assert calls == [(fake_harness, "s1", 7, 123), (fake_harness, "s2", 2, 9)]


def test_wrapper_imports_core_from_module():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8")
    assert "from gama_hist_for_model import hist_for_model as _hist_for_model_core" in src
