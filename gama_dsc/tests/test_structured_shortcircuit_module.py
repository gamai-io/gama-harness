"""Offline characterization tests for gama_structured_shortcircuit.structured_shortcircuit and the harness wrapper."""
import contextvars
import os
import re
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_structured_shortcircuit import structured_shortcircuit  # noqa: E402

PRE_NAMES = ["_CUR_SID_V", "_agent_first", "_cur_sid_now", "_fastpath_off", "_get_cur_decision", "_re",
             "_sc_hit", "_sc_is_time_date", "_sc_math_ok", "_sc_norm", "_sc_numeric_ok", "_sc_p10_continue",
             "_sc_p11_file", "_sc_p12_doc", "_sc_p1_screenshot", "_sc_p2_open_app", "_sc_p3_status",
             "_sc_p4_capability", "_sc_p5_news", "_sc_p6_greeting", "_sc_p8_math", "_sc_remember",
             "_sc_try_basic", "_sc_try_fleet", "_sc_try_memory_search", "_sc_try_read_file", "_sc_try_sql",
             "_sc_try_time_date", "_turn_route", "log", "os"]

GATES = ["greeting", "math", "screenshot", "open_app", "status", "capability", "file_mail", "news",
         "make_doc", "continue_retry"]
GATE_ATTR = {"greeting": "_sc_p6_greeting", "math": "_sc_p8_math", "screenshot": "_sc_p1_screenshot",
             "open_app": "_sc_p2_open_app", "status": "_sc_p3_status", "capability": "_sc_p4_capability",
             "file_mail": "_sc_p11_file", "news": "_sc_p5_news", "make_doc": "_sc_p12_doc",
             "continue_retry": "_sc_p10_continue"}
TRY_ATTRS = ["_sc_try_basic", "_sc_try_time_date", "_sc_try_read_file", "_sc_try_fleet",
             "_sc_try_memory_search", "_sc_try_sql"]


def _named(name, fn):
    fn.__name__ = name
    return fn


def make_h(**over):
    h = types.SimpleNamespace()
    h.calls = []
    h.logs = []
    h.remembered = []
    h._CUR_SID_V = contextvars.ContextVar("sid_test", default="")
    h._agent_first = lambda: False
    h._cur_sid_now = lambda: "sid1"
    h._fastpath_off = lambda: False
    h._get_cur_decision = lambda: {}
    h._re = re
    h._sc_hit = lambda name, r: {"ok": True, "shortcircuit": name, "say": r.get("say"), "raw": r}
    h._sc_is_time_date = lambda t: False
    h._sc_math_ok = lambda t: False
    h._sc_norm = lambda t: str(t).strip().lower()
    h._sc_numeric_ok = lambda t: False
    h._sc_remember = lambda sid, name, t, r: h.remembered.append((sid, name, t, r))
    h._turn_route = lambda t: {"arity": "single"}
    h.log = lambda msg, lvl="info": h.logs.append((msg, lvl))
    h.os = os
    for n in TRY_ATTRS:
        setattr(h, n, _named(n, lambda raw, n=n: (h.calls.append((n, raw)), None)[1]))
    for g, a in GATE_ATTR.items():
        setattr(h, a, _named(a, lambda t, raw, a=a: (h.calls.append((a, t, raw)), None)[1]))
    for k, v in over.items():
        setattr(h, k, v)
    return h


def run(h, text, env=None):
    e = {"GAMA_SHORTCIRCUIT": "1"}
    e.update(env or {})
    with mock.patch.dict(os.environ, e):
        return structured_shortcircuit(h, text)


class TestStructuredShortcircuit(unittest.TestCase):
    def test_preamble_deps_complete(self):
        src = (ROOT / "gama_core" / "llm" / "structured_shortcircuit.py").read_text()
        used = sorted(set(re.findall(r"^    (\w+) = h\.(\w+)$", src, re.M)))
        self.assertEqual(len(used), 31)
        self.assertEqual(sorted(a for a, _ in used), sorted(PRE_NAMES))
        self.assertEqual(sorted(make_h().__dict__.keys() & set(PRE_NAMES)), sorted(PRE_NAMES))

    def test_fastpath_off_returns_none_without_calls(self):
        h = make_h(_fastpath_off=lambda: True)
        self.assertIsNone(run(h, "bok"))
        self.assertEqual(h.calls, [])

    def test_fastpath_off_but_time_date_proceeds(self):
        h = make_h(_fastpath_off=lambda: True, _sc_is_time_date=lambda t: True)
        h._sc_try_time_date = _named("_sc_try_time_date", lambda raw: {"ok": True, "shortcircuit": "time", "say": "12:00"})
        r = run(h, "koliko je sati")
        self.assertEqual(r["say"], "12:00")
        self.assertEqual(h.remembered[0][:2], ("sid1", "time"))

    def test_fastpath_check_exception_ignored(self):
        def boom():
            raise RuntimeError("x")
        h = make_h(_fastpath_off=boom)
        h._sc_p6_greeting = _named("_sc_p6_greeting", lambda t, raw: {"say": "Bok!"})
        self.assertEqual(run(h, "bok")["shortcircuit"], "greeting")

    def test_compound_route_none(self):
        h = make_h(_turn_route=lambda t: {"arity": "compound"})
        self.assertIsNone(run(h, "bok i otvori chrome"))
        self.assertEqual(h.calls, [])

    def test_turn_route_error_ignored(self):
        def boom(t):
            raise ValueError("r")
        h = make_h(_turn_route=boom)
        h._sc_p6_greeting = _named("_sc_p6_greeting", lambda t, raw: {"say": "Bok!"})
        self.assertIsNotNone(run(h, "bok"))

    def test_agent_first_blocks_non_numeric(self):
        h = make_h(_agent_first=lambda: True)
        self.assertIsNone(run(h, "bok"))
        self.assertEqual(h.calls, [])

    def test_agent_first_error_first_gate_ignored_later_raises(self):
        def boom():
            raise RuntimeError("af")
        h = make_h(_agent_first=boom)
        h._sc_p6_greeting = _named("_sc_p6_greeting", lambda t, raw: {"say": "hi"})
        self.assertIsNone(run(h, "bok"))
        self.assertFalse(any(c[0] in GATE_ATTR.values() for c in h.calls))

    def test_agent_first_numeric_runs_try_chain_then_none(self):
        h = make_h(_agent_first=lambda: True, _sc_numeric_ok=lambda t: True)
        self.assertIsNone(run(h, "12345"))
        self.assertEqual([c[0] for c in h.calls], TRY_ATTRS)
        # no gate called in agent-first mode
        self.assertFalse(any(c[0] in GATE_ATTR.values() for c in h.calls))

    def test_agent_first_try_hit(self):
        h = make_h(_agent_first=lambda: True, _sc_numeric_ok=lambda t: True)
        h._sc_try_basic = _named("_sc_try_basic", lambda raw: {"ok": True, "shortcircuit": "basic", "say": "42"})
        r = run(h, "6*7")
        self.assertEqual(r["say"], "42")
        self.assertEqual(h.remembered, [("sid1", "basic", "6*7", r)])

    def test_agent_first_math_resolved(self):
        seen = {}

        def p8(t, raw):
            seen["args"] = (t, raw)
            return {"say": "42"}
        h = make_h(_agent_first=lambda: True, _sc_math_ok=lambda t: True)
        h._sc_p8_math = _named("_sc_p8_math", p8)
        r = run(h, "Samo broj: 6*7")
        self.assertEqual(r["shortcircuit"], "math")
        self.assertEqual(seen["args"], ("6*7", "6*7"))
        self.assertEqual(h.remembered[0][1], "math")
        self.assertEqual(h.remembered[0][2], "samo broj: 6*7")

    def test_agent_first_math_prefix_variants(self):
        seen = []
        h = make_h(_agent_first=lambda: True, _sc_math_ok=lambda t: True)
        h._sc_p8_math = _named("_sc_p8_math", lambda t, raw: (seen.append(raw), {"say": "1"})[1])
        run(h, "odgovori samo brojem 1+0")
        run(h, "rezultat: 1+0")
        self.assertEqual(seen, ["1+0", "1+0"])

    def test_agent_first_math_no_say_or_error_none(self):
        h = make_h(_agent_first=lambda: True, _sc_math_ok=lambda t: True)
        h._sc_p8_math = _named("_sc_p8_math", lambda t, raw: {"say": ""})
        self.assertIsNone(run(h, "1+1"))

        def boom(t, raw):
            raise RuntimeError("m")
        h._sc_p8_math = boom
        self.assertIsNone(run(h, "1+1"))

    def test_env_disabled_values(self):
        for v in ("0", "false", "OFF", " no "):
            h = make_h()
            self.assertIsNone(run(h, "bok", {"GAMA_SHORTCIRCUIT": v}))
            self.assertEqual(h.calls, [])

    def test_empty_and_overlong_text(self):
        for t in ("", "   ", None, "x" * 401):
            h = make_h()
            self.assertIsNone(run(h, t))
            self.assertEqual(h.calls, [])

    def test_length_400_allowed(self):
        h = make_h()
        run(h, "x" * 400)
        self.assertEqual(h.calls[0][0], "_sc_try_basic")

    def test_send_irreversible_tier_blocks(self):
        for tier in ("send", "IRREVERSIBLE"):
            h = make_h(_get_cur_decision=lambda tier=tier: {"tier": tier})
            self.assertIsNone(run(h, "bok"))
            self.assertEqual(h.calls, [])

    def test_other_tier_and_decision_error_ok(self):
        h = make_h(_get_cur_decision=lambda: {"tier": "READ"})
        run(h, "bok")
        self.assertTrue(h.calls)

        def boom():
            raise RuntimeError("d")
        h = make_h(_get_cur_decision=boom)
        run(h, "bok")
        self.assertTrue(h.calls)

    def test_empty_normalization_none(self):
        h = make_h(_sc_norm=lambda t: "")
        self.assertIsNone(run(h, "???"))
        self.assertEqual(h.calls, [])

    def test_normalization_passed_to_gates_and_raw_stripped(self):
        h = make_h(_sc_norm=lambda t: "NORM:" + t)
        run(h, "  Bok  ")
        gate = [c for c in h.calls if c[0] == "_sc_p6_greeting"][0]
        self.assertEqual(gate[1:], ("NORM:Bok", "Bok"))
        self.assertEqual(h.calls[0], ("_sc_try_basic", "Bok"))

    def test_sid_fallbacks(self):
        h = make_h(_cur_sid_now=lambda: "", )
        h._CUR_SID_V.set("ctxsid")
        h._sc_try_basic = _named("_sc_try_basic", lambda raw: {"ok": True, "shortcircuit": "b"})
        run(h, "x")
        self.assertEqual(h.remembered[0][0], "ctxsid")

        def boom():
            raise RuntimeError("s")
        h = make_h(_cur_sid_now=boom)
        h._sc_try_basic = _named("_sc_try_basic", lambda raw: {"ok": True, "shortcircuit": "b"})
        run(h, "x")
        self.assertEqual(h.remembered[0][0], "")

    def test_try_chain_order_and_stops_at_first_ok(self):
        h = make_h()
        h._sc_try_read_file = _named("_sc_try_read_file", lambda raw: (h.calls.append(("_sc_try_read_file", raw)),
                                                                        {"ok": True, "shortcircuit": "read_file", "say": "c"})[1])
        r = run(h, "procitaj a.txt")
        self.assertEqual([c[0] for c in h.calls], ["_sc_try_basic", "_sc_try_time_date", "_sc_try_read_file"])
        self.assertEqual(r["shortcircuit"], "read_file")

    def test_each_try_hit_remembered(self):
        for attr in TRY_ATTRS:
            h = make_h()
            res = {"ok": True, "shortcircuit": attr[8:], "say": "s"}
            setattr(h, attr, _named(attr, lambda raw, res=res: res))
            r = run(h, "Upit")
            self.assertIs(r, res)
            self.assertEqual(h.remembered, [("sid1", attr[8:], "upit", res)])

    def test_try_not_ok_or_non_dict_falls_through(self):
        h = make_h()
        h._sc_try_basic = _named("_sc_try_basic", lambda raw: {"ok": False, "say": "x"})
        h._sc_try_time_date = _named("_sc_try_time_date", lambda raw: "str")
        self.assertIsNone(run(h, "q"))
        self.assertEqual(h.remembered, [])

    def test_try_error_logged_and_continues(self):
        def boom(raw):
            raise RuntimeError("zlo" * 100)
        h = make_h()
        h._sc_try_basic = _named("_sc_try_basic", boom)
        h._sc_try_fleet = _named("_sc_try_fleet", lambda raw: {"ok": True, "shortcircuit": "fleet", "say": "f"})
        r = run(h, "flota")
        self.assertEqual(r["shortcircuit"], "fleet")
        self.assertEqual(len(h.logs), 1)
        msg, lvl = h.logs[0]
        self.assertTrue(msg.startswith("STRUCTURED_SHORTCIRCUIT_V1 _sc_try_basic greska: "))
        self.assertEqual(lvl, "warn")
        self.assertLessEqual(len(msg.split("greska: ")[1]), 120)

    def test_log_failure_swallowed(self):
        def boom(raw):
            raise RuntimeError("e")

        def badlog(*a, **k):
            raise OSError("log")
        h = make_h(log=badlog)
        h._sc_try_basic = _named("_sc_try_basic", boom)
        self.assertIsNone(run(h, "q"))

    def test_each_gate_hit_shape_and_remember(self):
        for name in GATES:
            h = make_h()
            payload = {"say": "odg-" + name}
            setattr(h, GATE_ATTR[name], _named(GATE_ATTR[name], lambda t, raw, p=payload: p))
            r = run(h, "Upit")
            self.assertEqual(r, {"ok": True, "shortcircuit": name, "say": "odg-" + name, "raw": payload})
            self.assertEqual(h.remembered, [("sid1", name, "upit", r)])

    def test_gate_order(self):
        h = make_h()
        run(h, "x")
        gate_calls = [c[0] for c in h.calls if c[0] in GATE_ATTR.values()]
        self.assertEqual(gate_calls, [GATE_ATTR[g] for g in GATES])

    def test_gate_earlier_wins(self):
        h = make_h()
        h._sc_p1_screenshot = _named("_sc_p1_screenshot", lambda t, raw: {"say": "shot"})
        h._sc_p5_news = _named("_sc_p5_news", lambda t, raw: {"say": "news"})
        self.assertEqual(run(h, "x")["shortcircuit"], "screenshot")

    def test_gate_accepts_file_or_text_without_say(self):
        for key in ("file", "text"):
            h = make_h()
            h._sc_p11_file = _named("_sc_p11_file", lambda t, raw, key=key: {key: "v"})
            self.assertEqual(run(h, "x")["shortcircuit"], "file_mail")

    def test_gate_rejects_empty_payload_or_ok_false(self):
        for payload in ({}, {"say": ""}, {"ok": False, "say": "x"}, "txt", None, ["say"]):
            h = make_h()
            h._sc_p6_greeting = _named("_sc_p6_greeting", lambda t, raw, p=payload: p)
            # later gates return None -> falls through to None
            self.assertIsNone(run(h, "x"), payload)
            self.assertEqual(h.remembered, [])

    def test_gate_ok_true_explicit_accepted(self):
        h = make_h()
        h._sc_p4_capability = _named("_sc_p4_capability", lambda t, raw: {"ok": True, "say": "mogu"})
        self.assertEqual(run(h, "x")["shortcircuit"], "capability")

    def test_gate_error_logged_and_continues(self):
        def boom(t, raw):
            raise RuntimeError("g")
        h = make_h()
        h._sc_p6_greeting = _named("_sc_p6_greeting", boom)
        h._sc_p3_status = _named("_sc_p3_status", lambda t, raw: {"say": "ok"})
        r = run(h, "x")
        self.assertEqual(r["shortcircuit"], "status")
        self.assertEqual(h.logs[0][0], "STRUCTURED_SHORTCIRCUIT_V1 greeting greska: g")
        self.assertEqual(h.logs[0][1], "warn")

    def test_continue_retry_resumed(self):
        h = make_h()
        h._sc_p10_continue = _named("_sc_p10_continue", lambda t, raw: {"say": "nastavljam", "resumed": True})
        r = run(h, "nastavi")
        self.assertEqual(r["shortcircuit"], "continue_retry")
        self.assertTrue(r["raw"]["resumed"])

    def test_all_gates_none_returns_none(self):
        h = make_h()
        self.assertIsNone(run(h, "nesto sasvim neobicno"))
        self.assertEqual(h.remembered, [])

    def test_outer_exception_returns_none(self):
        def boom(t):
            raise RuntimeError("n")
        h = make_h(_sc_norm=boom)
        self.assertIsNone(run(h, "x"))

    def test_remember_error_returns_none(self):
        def boom(*a):
            raise RuntimeError("mem")
        h = make_h(_sc_remember=boom)
        h._sc_try_basic = _named("_sc_try_basic", lambda raw: {"ok": True, "shortcircuit": "b"})
        self.assertIsNone(run(h, "x"))

    def test_missing_dep_raises_attribute_error(self):
        h = make_h()
        del h._sc_try_sql
        with self.assertRaises(AttributeError):
            run(h, "x")

    def test_semantic_scenarios(self):
        scen = {"screenshot": "uslikaj ekran", "open_app": "otvori chrome", "news": "vijesti",
                "make_doc": "napravi dokument", "status": "status", "capability": "sto mozes",
                "greeting": "bok", "math": "2+2", "file_mail": "posalji fajl"}
        for name, text in scen.items():
            h = make_h()
            setattr(h, GATE_ATTR[name], _named(GATE_ATTR[name],
                                               lambda t, raw, text=text: {"say": "ok"} if raw == text else None))
            r = run(h, text)
            self.assertEqual(r["shortcircuit"], name)

    def test_semantic_try_scenarios(self):
        scen = {"_sc_try_basic": "basic", "_sc_try_time_date": "datum", "_sc_try_read_file": "citaj /x",
                "_sc_try_fleet": "flota", "_sc_try_memory_search": "trazi memoriju", "_sc_try_sql": "select 1"}
        for attr, text in scen.items():
            h = make_h()
            setattr(h, attr, _named(attr, lambda raw, text=text: {"ok": True, "shortcircuit": "x", "say": "y"} if raw == text else None))
            self.assertEqual(run(h, text)["say"], "y")


class TestWrapper(unittest.TestCase):
    def test_harness_wrapper_source_and_forwarding(self):
        src = (ROOT / "gama_harness.py").read_text()
        self.assertIn("from gama_structured_shortcircuit import structured_shortcircuit as _structured_shortcircuit_core", src)
        m = re.search(r"def _structured_shortcircuit\(text\):\n    return _structured_shortcircuit_core\(sys\.modules\[__name__\], text\)", src)
        self.assertIsNotNone(m)
        got = []
        fake_mod = types.ModuleType("fake_harness_mod")
        ns = fake_mod.__dict__
        ns["sys"] = sys
        ns["_structured_shortcircuit_core"] = lambda hh, t: got.append((hh, t)) or {"ok": True}
        sys.modules["fake_harness_mod"] = fake_mod
        try:
            exec(m.group(0).replace("__name__", "'fake_harness_mod'"), ns)
            self.assertEqual(ns["_structured_shortcircuit"]("hej"), {"ok": True})
        finally:
            sys.modules.pop("fake_harness_mod", None)
        self.assertEqual(got, [(fake_mod, "hej")])


if __name__ == "__main__":
    unittest.main()
