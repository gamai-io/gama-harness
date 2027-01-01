"""Batch 117 (group A): wrappers in gama_harness.py + extracted gama_core package functions.

Only temp dirs / fakes are used: no network, DB, mail or destructive operations.
"""
import contextvars
import importlib
import inspect
import json
import os
import re
import shutil
import tempfile
import time
import unittest
from types import SimpleNamespace as NS
from unittest import mock

# (wrapper name, package module, core alias in gama_harness)
SPECS = [
    ("hc", "gama_core.integrations.hc", "hc_core"),
    ("llm_chat", "gama_core.llm.llm_chat", "llm_chat_core"),
    ("try_fast_context_calc", "gama_core.fastpath.try_fast_context_calc", "try_fast_context_calc_core"),
    ("try_fast_creative", "gama_core.fastpath.try_fast_creative", "try_fast_creative_core"),
    ("try_fast_export", "gama_core.fastpath.try_fast_export", "try_fast_export_core"),
    ("try_fast_file", "gama_core.fastpath.try_fast_file", "try_fast_file_core"),
    ("try_fast_inventory", "gama_core.fastpath.try_fast_inventory", "try_fast_inventory_core"),
    ("try_fast_json_validate", "gama_core.fastpath.try_fast_json_validate", "try_fast_json_validate_core"),
    ("try_fast_kupac", "gama_core.fastpath.try_fast_kupac", "try_fast_kupac_core"),
]
EMPTY = inspect.Parameter.empty
_H = None


def harness_mod():
    global _H
    if _H is None:
        _H = importlib.import_module("gama_harness")
    return _H


def pkg_fn(modname, fname):
    return getattr(importlib.import_module(modname), fname)


def F(name):
    for n, m, _ in SPECS:
        if n == name:
            return pkg_fn(m, n)
    raise KeyError(name)


def _sig(fn):
    return [(p.name, p.default) for p in inspect.signature(fn).parameters.values()]


def _boom(*a, **k):
    raise RuntimeError("boom")


def _gated(hm, name):
    """True when the harness wrapper was replaced by the fastpath gate (returns None always)."""
    if not name.startswith("try_fast_"):
        return False
    f = getattr(hm, name)
    return getattr(f, "__name__", "") == "<lambda>"


class TestWrapperImportAndSignature(unittest.TestCase):
    def test_core_alias_is_package_function(self):
        hm = harness_mod()
        for name, mod, alias in SPECS:
            with self.subTest(name=name):
                self.assertIs(getattr(hm, alias), pkg_fn(mod, name))

    def test_package_signature_first_param_harness(self):
        for name, mod, _ in SPECS:
            with self.subTest(name=name):
                self.assertEqual(_sig(pkg_fn(mod, name))[0], ("harness", EMPTY))

    def test_wrapper_signature_is_package_minus_harness(self):
        hm = harness_mod()
        for name, mod, _ in SPECS:
            with self.subTest(name=name):
                if _gated(hm, name):
                    self.skipTest("gated by fastpath gate")
                pk = _sig(pkg_fn(mod, name))
                if name == "llm_chat":
                    # second (logging) wrapper takes (messages, *args, **kwargs)
                    self.assertEqual([p[0] for p in _sig(hm.llm_chat)], ["messages", "args", "kwargs"])
                    continue
                self.assertEqual(_sig(getattr(hm, name)), pk[1:])

    def test_known_defaults(self):
        self.assertEqual(_sig(F("hc")), [("harness", EMPTY), ("cmd", EMPTY), ("timeout", 30)])
        self.assertEqual(_sig(F("llm_chat")), [("harness", EMPTY), ("messages", EMPTY), ("tools", None),
                                               ("tool_choice", None), ("model", None), ("timeout", 65),
                                               ("temperature", None), ("seed", None)])
        self.assertEqual(_sig(F("try_fast_context_calc")),
                         [("harness", EMPTY), ("text", EMPTY), ("sid", None)])
        for n in ("try_fast_creative", "try_fast_export", "try_fast_file", "try_fast_inventory",
                  "try_fast_json_validate", "try_fast_kupac"):
            self.assertEqual(_sig(F(n)), [("harness", EMPTY), ("text", EMPTY)])

    def test_inner_llm_chat_is_first_wrapper(self):
        hm = harness_mod()
        inner = hm._LLM_CHAT_INNER
        self.assertIsNot(inner, hm.llm_chat)
        self.assertEqual(_sig(inner)[0][0], "messages")
        with mock.patch.object(hm, "llm_chat_core", return_value="SENT") as m:
            self.assertEqual(inner([{"role": "user", "content": "x"}], model="mm"), "SENT")
        args, kw = m.call_args
        self.assertIs(args[0], hm)
        self.assertEqual(kw["model"], "mm")
        self.assertEqual(kw["timeout"], 65)
        self.assertIsNone(kw["tools"])
        self.assertIsNone(kw["seed"])

    def test_wrappers_forward_harness_module_and_args(self):
        hm = harness_mod()
        calls = {
            "hc": ((("ping",), {"timeout": 4}), ("ping",), {"timeout": 4}),
            "llm_chat": ((([{"a": 1}],), {"tools": [1], "tool_choice": "auto", "model": "m", "timeout": 3,
                                          "temperature": 0.1, "seed": 7}),
                         ([{"a": 1}],), {"tools": [1], "tool_choice": "auto", "model": "m", "timeout": 3,
                                         "temperature": 0.1, "seed": 7}),
            "try_fast_context_calc": ((("t",), {"sid": "s"}), ("t",), {"sid": "s"}),
            "try_fast_creative": ((("t",), {}), ("t",), {}),
            "try_fast_export": ((("t",), {}), ("t",), {}),
            "try_fast_file": ((("t",), {}), ("t",), {}),
            "try_fast_inventory": ((("t",), {}), ("t",), {}),
            "try_fast_json_validate": ((("t",), {}), ("t",), {}),
            "try_fast_kupac": ((("t",), {}), ("t",), {}),
        }
        for name, mod, alias in SPECS:
            with self.subTest(name=name):
                if _gated(hm, name):
                    self.skipTest("gated by fastpath gate")
                (a, kw), ea, ekw = calls[name]
                with mock.patch.object(hm, alias, return_value="SENTINEL") as m:
                    r = getattr(hm, name)(*a, **kw)
                self.assertEqual(r, "SENTINEL")
                args, kwargs = m.call_args
                self.assertIs(args[0], hm)
                self.assertEqual(tuple(args[1:]), ea)
                self.assertEqual(kwargs, ekw)

    def test_wrapper_defaults_preserved(self):
        hm = harness_mod()
        with mock.patch.object(hm, "hc_core", return_value=1) as m:
            hm.hc("x")
        self.assertEqual(m.call_args[1], {"timeout": 30})
        with mock.patch.object(hm, "llm_chat_core", return_value=1) as m:
            hm._LLM_CHAT_INNER([])
        self.assertEqual(m.call_args[1], {"tools": None, "tool_choice": None, "model": None,
                                          "timeout": 65, "temperature": None, "seed": None})
        if not _gated(hm, "try_fast_context_calc"):
            with mock.patch.object(hm, "try_fast_context_calc_core", return_value=1) as m:
                hm.try_fast_context_calc("t")
            self.assertEqual(m.call_args[1], {"sid": None})

    def test_gated_wrappers_return_none(self):
        hm = harness_mod()
        for name, _, alias in SPECS:
            if _gated(hm, name):
                with mock.patch.object(hm, alias, side_effect=AssertionError("no")):
                    self.assertIsNone(getattr(hm, name)("anything"))

    def test_bad_harness_raises_attribute_error_eagerly(self):
        bad = NS()
        argsets = {
            "hc": ("x",), "llm_chat": ([],), "try_fast_context_calc": ("t",),
            "try_fast_creative": ("t",), "try_fast_export": ("t",), "try_fast_file": ("t",),
            "try_fast_inventory": ("t",), "try_fast_json_validate": ("t",), "try_fast_kupac": ("t",),
        }
        for name, a in argsets.items():
            with self.subTest(name=name):
                with self.assertRaises(AttributeError):
                    F(name)(bad, *a)
        # incomplete harness: first attribute present, later one missing
        with self.assertRaises(AttributeError):
            F("hc")(NS(CONFIG={}), "x")


class _FakeSock:
    def __init__(self, reply=b'{"ok": true, "v": 1}\n', fail=False):
        self.sent = []
        self.reply = reply
        self.fail = fail
        self.to = None

    def settimeout(self, t):
        self.to = t

    def sendall(self, b):
        if self.fail:
            raise OSError("sendfail")
        self.sent.append(b)

    def recv(self, n):
        r, self.reply = self.reply, b""
        return r


def _hc_harness(reply=b'{"ok": true, "v": 1}\n', fail=False, pool=False, config=None):
    drops, socks, sleeps = [], [], []

    def create(addr, timeout=None):
        s = _FakeSock(reply, fail)
        socks.append((addr, timeout, s))
        return s

    fake_socket = NS(create_connection=create)
    h = NS(CONFIG=config if config is not None else {}, HC_LOCK=mock.MagicMock(), _HC_POOL_ON=pool,
           _NULL_LOCK=mock.MagicMock(), _hc_conn=lambda host, port, to: create((host, port), to),
           _hc_drop=lambda host, port: drops.append((host, port)), json=json, os=os,
           socket=fake_socket, time=NS(sleep=lambda s: sleeps.append(s)))
    h.drops, h.socks, h.sleeps = drops, socks, sleeps
    return h


class TestHc(unittest.TestCase):
    def setUp(self):
        self.hc = F("hc")
        self._env = mock.patch.dict(os.environ, {}, clear=False)
        self._env.start()
        for k in ("GAMA_HC_TOKEN", "GAMA_HARNESS_TOKEN"):
            os.environ.pop(k, None)

    def tearDown(self):
        self._env.stop()

    def test_none_cmd(self):
        self.assertEqual(self.hc(_hc_harness(), None), {"ok": False, "err": "empty command"})

    def test_success_dict_and_defaults(self):
        h = _hc_harness()
        r = self.hc(h, "who")
        self.assertEqual(r, {"ok": True, "v": 1})
        addr, to, s = h.socks[0]
        self.assertEqual(addr, ("127.0.0.1", 7100))
        self.assertEqual(to, 5)  # min(5, 30)
        self.assertEqual(s.to, 30)
        self.assertEqual(json.loads(s.sent[0].decode()), {"cmd": "who"})
        self.assertTrue(s.sent[0].endswith(b"\n"))

    def test_config_host_port_token_and_non_str_cmd(self):
        h = _hc_harness(config={"hc_host": "h1", "hc_port": "7200", "hc_tok": "T"})
        self.hc(h, 42, timeout=2)
        addr, to, s = h.socks[0]
        self.assertEqual(addr, ("h1", 7200))
        self.assertEqual(to, 2)
        self.assertEqual(json.loads(s.sent[0].decode()), {"cmd": "42", "tok": "T"})

    def test_env_token(self):
        os.environ["GAMA_HC_TOKEN"] = "ENVT"
        h = _hc_harness()
        self.hc(h, "x")
        self.assertEqual(json.loads(h.socks[0][2].sent[0].decode())["tok"], "ENVT")

    def test_non_dict_json_wrapped(self):
        r = self.hc(_hc_harness(reply=b"[1,2]\n"), "x")
        self.assertEqual(r, {"ok": True, "value": [1, 2]})

    def test_non_json_raw(self):
        r = self.hc(_hc_harness(reply=b"plain text\n"), "x")
        self.assertEqual(r, {"ok": True, "raw": "plain text"})

    def test_connection_error_retries_twice(self):
        h = _hc_harness(fail=True)
        r = self.hc(h, "x")
        self.assertEqual(r, {"ok": False, "err": "HC error: sendfail"})
        self.assertEqual(len(h.socks), 2)
        self.assertEqual(len(h.drops), 2)
        self.assertEqual(h.sleeps, [0.3, 0.3])

    def test_closed_connection(self):
        h = _hc_harness(reply=b"")
        r = self.hc(h, "x")
        self.assertEqual(r, {"ok": False, "err": "HC error: HC closed"})

    def test_empty_line_reply(self):
        h = _hc_harness(reply=b"\n")
        r = self.hc(h, "x")
        self.assertEqual(r, {"ok": False, "err": "HC error: prazan odgovor HC"})
        self.assertEqual(len(h.socks), 2)

    def test_pool_lock_selection(self):
        h = _hc_harness(pool=True)
        self.hc(h, "click 1 2")
        h.HC_LOCK.__enter__.assert_called()
        h2 = _hc_harness(pool=True)
        self.hc(h2, "  Screenshot")
        h2._NULL_LOCK.__enter__.assert_called()
        h2.HC_LOCK.__enter__.assert_not_called()
        h3 = _hc_harness(pool=False)
        self.hc(h3, "click")
        h3._NULL_LOCK.__enter__.assert_called()

    def test_bad_port_raises_value_error(self):
        with self.assertRaises(ValueError):
            self.hc(_hc_harness(config={"hc_port": "abc"}), "x")


def _llm_harness(core, ovr=None, req=None, st=None, should=False, canon="canon-model", fb="fb-model"):
    logs, costs, marks, sets = [], [], [], []
    h = NS(_cost_track=lambda r, m: costs.append((r, m)), _llm_chat_core=core,
           _model_canonical=lambda: canon, _model_fail_reason=lambda r: "reason",
           _model_fallback_mark=lambda a, b: marks.append((a, b)),
           _model_fallback_state=lambda: st, _model_fallback_target=lambda: fb,
           _model_override_get=lambda: ovr, _model_override_set=lambda m: sets.append(m),
           _model_should_fallback=lambda r, e, o: should, _req_model_get=lambda: req,
           log=lambda m, *a: logs.append(m))
    h.logs, h.costs, h.marks, h.sets = logs, costs, marks, sets
    return h


class TestLlmChat(unittest.TestCase):
    def setUp(self):
        self.f = F("llm_chat")

    def test_default_model_canonical(self):
        seen = []

        def core(msgs, **k):
            seen.append(k)
            return {"ok": True}
        h = _llm_harness(core)
        r = self.f(h, [{"role": "user", "content": "x"}])
        self.assertEqual(r, {"ok": True})
        self.assertEqual(seen[0]["model"], "canon-model")
        self.assertEqual(seen[0]["timeout"], 65)
        self.assertIsNone(seen[0]["tools"])
        self.assertEqual(h.costs, [({"ok": True}, "canon-model")])

    def test_override_wins_over_model(self):
        seen = []
        h = _llm_harness(lambda m, **k: seen.append(k) or {"ok": True}, ovr="ovr")
        self.f(h, [], model="explicit")
        self.assertEqual(seen[0]["model"], "ovr")

    def test_req_model_fallback_for_override(self):
        seen = []
        h = _llm_harness(lambda m, **k: seen.append(k) or {"ok": True}, req="rq")
        self.f(h, [])
        self.assertEqual(seen[0]["model"], "rq")

    def test_passthrough_params(self):
        seen = []
        h = _llm_harness(lambda m, **k: seen.append((m, k)) or {"ok": True})
        self.f(h, ["m"], tools=[1], tool_choice="auto", model="x", timeout=9, temperature=0.3, seed=5)
        self.assertEqual(seen[0], (["m"], {"tools": [1], "tool_choice": "auto", "model": "x",
                                           "timeout": 9, "temperature": 0.3, "seed": 5}))

    def test_sticky_fallback_state_annotates(self):
        seen = []
        h = _llm_harness(lambda m, **k: seen.append(k) or {"ok": True, "via": "v"},
                         st={"from": "bad", "to": "good"})
        r = self.f(h, [], model="bad")
        self.assertEqual(seen[0]["model"], "good")
        self.assertEqual(r["fallback_from"], "bad")
        self.assertEqual(r["model"], "v")

    def test_fallback_retry_success(self):
        results = [{"ok": False, "err": "timeout"}, {"ok": True, "via": "vv"}]
        models = []

        def core(m, **k):
            models.append(k["model"])
            return results.pop(0)
        h = _llm_harness(core, should=True)
        r = self.f(h, [], model="slow")
        self.assertEqual(models, ["slow", "fb-model"])
        self.assertTrue(r["ok"])
        self.assertEqual(r["fallback_from"], "slow")
        self.assertEqual(r["model"], "vv")
        self.assertEqual(h.sets, ["fb-model"])
        self.assertEqual(h.marks, [("slow", "vv")])
        self.assertTrue(any("MODEL_FALLBACK: slow -> fb-model" in m for m in h.logs))

    def test_fallback_retry_fails_returns_first(self):
        first = {"ok": False, "err": "a"}
        results = [first, {"ok": False, "err": "b"}]
        h = _llm_harness(lambda m, **k: results.pop(0), should=True)
        r = self.f(h, [], model="slow")
        self.assertIs(r, first)
        self.assertTrue(any("MODEL_FALLBACK_FAIL" in m for m in h.logs))
        self.assertEqual(h.sets, [])

    def test_no_fallback_when_not_needed(self):
        calls = []
        h = _llm_harness(lambda m, **k: calls.append(1) or {"ok": False}, should=False)
        r = self.f(h, [], model="x")
        self.assertEqual(r, {"ok": False})
        self.assertEqual(len(calls), 1)

    def test_override_getter_errors_tolerated(self):
        h = _llm_harness(lambda m, **k: {"ok": True})
        h._model_override_get = _boom
        h._req_model_get = _boom
        self.assertEqual(self.f(h, []), {"ok": True})

    def test_canonical_error_gives_empty_model(self):
        seen = []
        h = _llm_harness(lambda m, **k: seen.append(k) or {"ok": True})
        h._model_canonical = _boom
        self.f(h, [])
        self.assertEqual(seen[0]["model"], "")

    def test_core_error_propagates(self):
        h = _llm_harness(_boom)
        with self.assertRaises(RuntimeError):
            self.f(h, [])

    def test_should_fallback_exception_returns_first(self):
        h = _llm_harness(lambda m, **k: {"ok": False})
        h._model_should_fallback = _boom
        self.assertEqual(self.f(h, [], model="x"), {"ok": False})


class TestContextCalc(unittest.TestCase):
    def setUp(self):
        self.f = F("try_fast_context_calc")
        self.store = {}
        self.sid = contextvars.ContextVar("sid", default="cur")
        self.h = NS(_CUR_SID_V=self.sid, _calc_ctx_get=lambda s: self.store.get(s),
                    _calc_ctx_set=lambda s, b, r: self.store.__setitem__(s, {"base": b, "rate": r}),
                    _fmtnum=lambda x: ("%g" % x), _re=re)

    def test_add_percent(self):
        self.store["cur"] = {"base": 100.0}
        r = self.f(self.h, "dodaj 17%")
        self.assertTrue(r["ok"])
        self.assertEqual(r["fastpath"], "math_ctx")
        self.assertIn("Ukupno: **117.00**", r["say"])
        self.assertIn("PDV: 17.00", r["say"])
        self.assertEqual(self.store["cur"], {"base": 100.0, "rate": 17.0})

    def test_comma_rate_and_explicit_sid(self):
        self.store["zz"] = {"base": 200}
        r = self.f(self.h, "pdv 20,5%", sid="zz")
        self.assertIn("Ukupno: **241.00**", r["say"])

    def test_what_if_branch(self):
        self.store["cur"] = {"base": 50}
        r = self.f(self.h, "ali ako je pdv 10 %?")
        self.assertIn("Osnovica 50.00 + PDV 10%", r["say"])
        self.assertIn("55.00", r["say"])

    def test_no_context_none(self):
        self.assertIsNone(self.f(self.h, "dodaj 17%"))

    def test_zero_or_negative_base_none(self):
        self.store["cur"] = {"base": 0}
        self.assertIsNone(self.f(self.h, "dodaj 17%"))
        self.store["cur"] = {"base": -5}
        self.assertIsNone(self.f(self.h, "dodaj 17%"))

    def test_text_boundaries(self):
        self.store["cur"] = {"base": 100}
        self.assertIsNone(self.f(self.h, ""))
        self.assertIsNone(self.f(self.h, None))
        self.assertIsNone(self.f(self.h, "dodaj 17% " + "x" * 160))
        self.assertIsNotNone(self.f(self.h, ("dodaj 17%" + " " * 200)[:160]))

    def test_no_match_none(self):
        self.store["cur"] = {"base": 100}
        self.assertIsNone(self.f(self.h, "koliko je sati"))
        self.assertIsNone(self.f(self.h, "pdv 17%"[:0] + "pdv je 17 posto"))

    def test_internal_error_swallowed(self):
        self.h._calc_ctx_get = _boom
        self.assertIsNone(self.f(self.h, "dodaj 17%"))


class TestCreative(unittest.TestCase):
    def setUp(self):
        self.f = F("try_fast_creative")
        self.calls = []

    def _h(self, reply=None, env=None):
        def llm(msgs, **k):
            self.calls.append((msgs, k))
            return reply if reply is not None else {"message": {"content": " ideje 1,2,3 "}}
        return NS(_folda=lambda s: s, _re=re, _sane_model=lambda m: "sane:" + str(m),
                  llm_chat=llm, os=NS(environ=env if env is not None else {}))

    def test_success(self):
        r = self.f(self._h(), "daj mi tri ideje za slogan")
        self.assertEqual(r["engine"], "creative")
        self.assertEqual(r["say"], "ideje 1,2,3")
        self.assertEqual(r["trajectory"], [{"tool": "llm_creative", "ok": True}])
        msgs, k = self.calls[0]
        self.assertEqual(msgs[1]["content"], "daj mi tri ideje za slogan")
        self.assertIsNone(k["tools"])
        self.assertEqual(k["timeout"], 60)
        self.assertEqual(k["temperature"], 0.5)
        self.assertEqual(k["model"], "sane:deepseek/deepseek-flash")

    def test_env_model(self):
        self.f(self._h(env={"GAMA_EXPLAIN_MODEL": "m/x"}), "predlozi ideje za brend?")
        self.assertEqual(self.calls[0][1]["model"], "sane:m/x")

    def test_length_bounds(self):
        h = self._h()
        self.assertIsNone(self.f(h, "idej"))  # 4 chars
        self.assertIsNone(self.f(h, ""))
        self.assertIsNone(self.f(h, "daj ideje " + "a" * 600))
        self.assertEqual(self.calls, [])

    def test_blocked_topics_and_paths(self):
        h = self._h()
        for t in ("daj ideje za fajl", "daj ideje za sql", "daj ideje za /etc/passwd x",
                  "daj ideje za main.py", "daj ideje, provjeri kod", "daj ideje za bug"):
            with self.subTest(t=t):
                self.assertIsNone(self.f(h, t))
        self.assertEqual(self.calls, [])

    def test_requires_topic_and_request(self):
        h = self._h()
        self.assertIsNone(self.f(h, "danas je lijep dan"))
        self.assertIsNone(self.f(h, "ideja je dobra stvar"))  # statement, no request marker
        self.assertEqual(self.calls, [])

    def test_empty_llm_reply_none(self):
        self.assertIsNone(self.f(self._h(reply={"message": {"content": "  "}}), "daj ideje za brend"))
        self.assertIsNone(self.f(self._h(reply={}), "daj ideje za brend"))

    def test_truncates_to_3500(self):
        r = self.f(self._h(reply={"message": {"content": "x" * 5000}}), "daj ideje za brend")
        self.assertEqual(len(r["say"]), 3500)

    def test_llm_error_swallowed(self):
        h = self._h()
        h.llm_chat = _boom
        self.assertIsNone(self.f(h, "daj ideje za brend"))


class TestExport(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.f = F("try_fast_export")
        self.exports = []
        self.logs = []

    def _h(self, off=False, last=None, sid="s1", nodes=("workstation", "server")):
        return NS(DATA_DIR=self.tmp, NODES=list(nodes), _LAST_FILE=[last], _cur_sid_now=lambda: sid,
                  _export_to=lambda n, s: self.exports.append((n, s)) or {"ok": True, "node": n, "src": s},
                  _fastpath_off=lambda: off, _folda=lambda s: s, log=lambda m, *a: self.logs.append(m),
                  os=os, time=time)

    def _file(self, name="a.pdf", age=0):
        p = os.path.join(self.tmp, name)
        with open(p, "w") as fh:
            fh.write("x")
        if age:
            t = time.time() - age
            os.utime(p, (t, t))
        return p

    def test_fastpath_off(self):
        self.assertIsNone(self.f(self._h(off=True), "posalji fajl na server"))

    def test_last_file_exported(self):
        p = self._file()
        r = self.f(self._h(last=p), "posalji fajl na server")
        self.assertEqual(r, {"ok": True, "node": "server", "src": p})

    def test_desktop_defaults_to_workstation(self):
        p = self._file()
        r = self.f(self._h(last=p), "prebaci ponudu na desktop")
        self.assertEqual(r["node"], "workstation")

    def test_negative_gates(self):
        p = self._file()
        h = self._h(last=p)
        self.assertIsNone(self.f(h, "napravi pdf i posalji na server"))  # creation verb
        self.assertIsNone(self.f(h, "hello"))  # no send verb
        self.assertIsNone(self.f(h, "posalji fajl"))  # no node, no desktop
        self.assertIsNone(self.f(h, "posalji nesto na server"))  # no content keyword
        self.assertIsNone(self.f(h, ""))
        self.assertIsNone(self.f(h, None))
        self.assertEqual(self.exports, [])

    def test_export_keyword_needs_no_content_word(self):
        p = self._file()
        r = self.f(self._h(last=p), "export na server")
        self.assertEqual(r["node"], "server")

    def test_picks_newest_recent_from_out_dir(self):
        out = os.path.join(self.tmp, "out")
        os.makedirs(out)
        for n, age in (("old.pdf", 500), ("new.docx", 10), ("_hidden.pdf", 1), ("x.db", 0)):
            p = os.path.join(out, n)
            open(p, "w").write("x")
            t = time.time() - age
            os.utime(p, (t, t))
        self.f(self._h(last=None), "export na server")
        self.assertEqual(self.exports[0][1], os.path.join(out, "new.docx"))

    def test_stale_out_file_skipped_with_sid(self):
        out = os.path.join(self.tmp, "out")
        os.makedirs(out)
        p = os.path.join(out, "stale.pdf")
        open(p, "w").write("x")
        t = time.time() - 9000
        os.utime(p, (t, t))
        self.assertIsNone(self.f(self._h(sid="s1"), "export na server"))
        self.assertEqual(self.f(self._h(sid=""), "export na server")["src"], p)

    def test_no_source_none(self):
        self.assertIsNone(self.f(self._h(), "export na server"))
        self.assertIsNone(self.f(self._h(last="/nonexistent/zz.pdf"), "export na server"))

    def test_export_error_logged_none(self):
        p = self._file()
        h = self._h(last=p)
        h._export_to = _boom
        self.assertIsNone(self.f(h, "export na server"))
        self.assertTrue(any("try_fast_export greska" in m for m in self.logs))


class TestFile(unittest.TestCase):
    def setUp(self):
        self.f = F("try_fast_file")
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def _h(self, off=False):
        nodes = ["kuca", "server", "localnode"]

        def hits(t):
            tl = t.lower()
            return [n for n in nodes if n in tl or any(a in tl for a in {"server": ["srv"]}.get(n, []))]
        return NS(NODES=nodes, NODE_ALIASES={"server": ["srv"], "kuca": ["home"]},
                  _fastpath_off=lambda: off, _re=re, node_hits=hits, os=os)

    def test_off(self):
        self.assertIsNone(self.f(self._h(off=True), "prebaci /a/b sa kuca na server"))

    def test_copy(self):
        r = self.f(self._h(), "prebaci /a/b.txt sa kuca na server")
        self.assertEqual(r, ("copy", "kuca", "/a/b.txt", "server", "/a/b.txt"))

    def test_copy_two_paths_and_alias(self):
        r = self.f(self._h(), "prekopiraj /a/b.txt /c/d.txt od home na srv")
        self.assertEqual(r, ("copy", "kuca", "/a/b.txt", "server", "/c/d.txt"))

    def test_copy_src_default_kuca_dst_from_hits(self):
        r = self.f(self._h(), "kopiraj fajl /x/y server")
        self.assertEqual(r, ("copy", "kuca", "/x/y", "server", "/x/y"))

    def test_copy_no_dst_falls_through(self):
        self.assertIsNone(self.f(self._h(), "prebaci /a/b.txt"))

    def test_get_existing_local(self):
        p = os.path.join(self.tmp, "f.txt")
        open(p, "w").write("x")
        self.assertEqual(self.f(self._h(), "procitaj " + p), ("get", "localnode", p))

    def test_get_missing_and_node(self):
        self.assertEqual(self.f(self._h(), "procitaj /nonexistent/q.txt"), ("get", "kuca", "/nonexistent/q.txt"))
        self.assertEqual(self.f(self._h(), "procitaj /nonexistent/q.txt na server"),
                         ("get", "server", "/nonexistent/q.txt"))

    def test_list(self):
        self.assertEqual(self.f(self._h(), "izlistaj /tmp"), ("list", "kuca", "/tmp"))  # path present -> default node kuca
        self.assertEqual(self.f(self._h(), "izlistaj server"), ("list", "server", "."))
        self.assertEqual(self.f(self._h(), "izlistaj server /var/x"), ("list", "server", "/var/x"))

    def test_none_cases(self):
        h = self._h()
        self.assertIsNone(self.f(h, "bok"))
        self.assertIsNone(self.f(h, "procitaj fajl"))  # no path
        self.assertIsNone(self.f(h, "prebaci " + "/a " * 200))  # > 300 chars
        self.assertEqual(self.f(h, 123), None)  # non-str coerced

    def test_windows_path(self):
        r = self.f(self._h(), "procitaj C:\\x\\y.txt")
        self.assertEqual(r[0], "get")


class TestInventory(unittest.TestCase):
    def setUp(self):
        self.f = F("try_fast_inventory")
        self.logs = []
        self.calls = []

    def _h(self, reply=None, off=False, role=None):
        def fleet(node, cmd, timeout=None):
            self.calls.append((node, cmd, timeout))
            return reply
        return NS(_NODE_ROLE=role if role is not None else {"server": "baza"}, _fastpath_off=lambda: off,
                  _re=re, fleet_hc=fleet, log=lambda m, *a: self.logs.append((m, a)))

    def test_off(self):
        self.assertIsNone(self.f(self._h(off=True), "koliko ram ima server"))

    def test_success_nested_out(self):
        rep = {"ok": True, "out": {"ok": True, "host": "H", "ram_gb": 32, "cpu": "i9",
                                   "disk_free_gb": 10, "disk_total_gb": 100, "os": "Win"}}
        r = self.f(self._h(rep), "koliko ram ima server")
        self.assertTrue(r["ok"])
        self.assertEqual(self.calls, [("server", "inventory", 40)])
        self.assertIn("RAM: **32 GB**", r["say"])
        self.assertIn("Namjena: baza", r["say"])
        self.assertEqual(r["fastpath"], "inventory")
        self.assertTrue(r["trajectory"][0]["ok"])

    def test_success_flat_reply_no_role(self):
        rep = {"ok": True, "ram_gb": 8}
        r = self.f(self._h(rep, role={}), "cpu na workstation")
        self.assertTrue(r["ok"])
        self.assertIn("RAM: **8 GB**", r["say"])
        self.assertIn("CPU: ?", r["say"])
        self.assertNotIn("Namjena", r["say"])

    def test_failure_reply(self):
        r = self.f(self._h({"ok": False, "err": "timeout"}), "ram server")
        self.assertFalse(r["ok"])
        self.assertIn("Unable to retrieve resources for server: timeout", r["say"])
        self.assertFalse(r["trajectory"][0]["ok"])

    def test_role_question(self):
        r = self.f(self._h({"ok": True, "ram_gb": 1}), "cemu sluzi kuca")
        self.assertEqual(self.calls[0][0], "kuca")
        self.assertTrue(r["ok"])

    def test_machine_question(self):
        self.f(self._h({"ok": True}), "sta ima na masini nodeb")
        self.assertEqual(self.calls[0][0], "nodeb")

    def test_no_signal_or_no_node(self):
        h = self._h({"ok": True})
        self.assertIsNone(self.f(h, "bok svima"))
        self.assertIsNone(self.f(h, "koliko ram ima nepoznato"))
        self.assertIsNone(self.f(h, None))
        self.assertEqual(self.calls, [])

    def test_fleet_error_logged_none(self):
        h = self._h()
        h.fleet_hc = _boom
        self.assertIsNone(self.f(h, "ram server"))
        self.assertIn("INVENTORY_FP_V1 greska", self.logs[0][0])
        self.assertEqual(self.logs[0][1], ("warn",))

    def test_none_reply_is_error_caught(self):
        r = self.f(self._h(None), "ram server")
        self.assertTrue(r is None or r["ok"] is False)


class TestJsonValidate(unittest.TestCase):
    def setUp(self):
        self.f = F("try_fast_json_validate")
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.logs = []

    def _h(self, off=None):
        return NS(_TL_FAST=NS(off=off), _re=re, json=json, log=lambda m, *a: self.logs.append(m), os=os)

    def _w(self, name, txt):
        p = os.path.join(self.tmp, name)
        with open(p, "w") as fh:
            fh.write(txt)
        return p

    def test_valid(self):
        p = self._w("ok.json", '{"a": 1}')
        r = self.f(self._h(), "je li %s validan?" % p)
        self.assertIn("validan JSON", r["say"])
        self.assertNotIn("NIJE", r["say"])
        self.assertEqual(r["proof"]["note"], "valid")
        self.assertTrue(r["verified"])
        self.assertEqual(r["engine"], "json_validate")

    def test_invalid_reports_error(self):
        p = self._w("bad.json", '{"a": ')
        r = self.f(self._h(), "je li %s valid?" % p)
        self.assertIn("NIJE validan JSON", r["say"])
        self.assertNotEqual(r["proof"]["note"], "valid")
        self.assertTrue(r["ok"])
        self.assertTrue(any("ok=False" in m for m in self.logs))

    def test_trailing_punct_stripped(self):
        p = self._w("t.json", "[]")
        r = self.f(self._h(), "valid %s?" % p)
        self.assertIn("validan", r["say"])

    def test_off_flag(self):
        p = self._w("ok.json", "{}")
        self.assertIsNone(self.f(self._h(off=True), "valid %s" % p))
        self.assertIsNotNone(self.f(self._h(off=False), "valid %s" % p))

    def test_negative_cases(self):
        p = self._w("ok.json", "{}")
        h = self._h()
        self.assertIsNone(self.f(h, p))  # no trigger word
        self.assertIsNone(self.f(h, "popravi i provjeri valid %s" % p))  # fix intent
        self.assertIsNone(self.f(h, "valid /nonexistent/nofile.json"))
        self.assertIsNone(self.f(h, "valid file without path"))
        self.assertIsNone(self.f(h, None))

    def test_error_swallowed(self):
        p = self._w("ok.json", "{}")
        h = self._h()
        h.log = _boom
        self.assertIsNone(self.f(h, "valid %s" % p))


class TestKupac(unittest.TestCase):
    def setUp(self):
        self.f = F("try_fast_kupac")
        self.sqls = []

    def _h(self, rows=None, biz=True, allowed=True, hint=False, reply="default"):
        def sql(q, db):
            self.sqls.append((q, db))
            if reply != "default":
                return reply
            return {"rows": rows if rows is not None else []}
        return NS(_biz_fp_allowed=lambda: allowed, _business_signal=lambda t: biz, _folda=lambda s: s,
                  _local_sql=sql, _ponuda_has_items_hint=lambda t: hint, _re=re, _typo_fix=lambda s: s)

    ROWS = [("K1", "IVEX d.o.o.", "Sarajevo", "123", "111", "062")]

    def test_success(self):
        r = self.f(self._h(self.ROWS), "nadji kupac IVEX USORA")
        self.assertEqual(r["fastpath"], "kupac")
        self.assertEqual(r["steps"], 0)
        self.assertIn("IVEX d.o.o.", r["say"])
        self.assertIn("konto **K1**", r["say"])
        self.assertIn("tel 062", r["say"])
        q, db = self.sqls[0]
        self.assertEqual(db, "appdb")
        self.assertIn("'%IVEX%'", q)

    def test_sql_quote_escaped(self):
        self.f(self._h(self.ROWS), "nadji kupac O'Brien")
        self.assertIn("O''Brien", self.sqls[0][0])

    def test_missing_fields_dashes(self):
        r = self.f(self._h([("K", "Naz", None, None, None, None)]), "nadji kupac Naziv")
        self.assertIn("Naz", r["say"])
        self.assertIn("matbr -", r["say"])
        self.assertIn("tel -", r["say"])

    def test_gates(self):
        self.assertIsNone(self.f(self._h(self.ROWS, biz=False), "nadji kupac IVEX"))
        self.assertIsNone(self.f(self._h(self.ROWS, allowed=False), "nadji kupac IVEX"))
        self.assertEqual(self.sqls, [])

    def test_negative_texts(self):
        h = self._h(self.ROWS)
        for t in ("nadji kupac IVEX za ponudu", "koliko kupac IVEX ima", "izvuci kupac IVEX",
                  "nadji nesto", "kupac", "iz teksta: kupac IVEX"):
            with self.subTest(t=t):
                self.assertIsNone(self.f(h, t))
        self.assertIsNone(self.f(self._h(self.ROWS, hint=True), "ipak kupac IVEX"))
        self.assertEqual(self.sqls, [])
        self.assertIsNone(self.f(self._h([]), "nadji kupac ab,"))  # no rows -> None

    def test_no_rows_none(self):
        self.assertIsNone(self.f(self._h([]), "nadji kupac IVEX"))
        self.assertIsNone(self.f(self._h(reply=None), "nadji kupac IVEX"))
        self.assertIsNone(self.f(self._h(reply="str"), "nadji kupac IVEX"))

    def test_sql_error_swallowed(self):
        h = self._h(self.ROWS)
        h._local_sql = _boom
        self.assertIsNone(self.f(h, "nadji kupac IVEX"))


if __name__ == "__main__":
    unittest.main()
