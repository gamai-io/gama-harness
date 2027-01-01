"""Batch 111 (group A): wrapper forwarding + package behaviour for extracted gama_harness functions."""
import inspect
import os
import re
import tempfile
import time
import types
import unittest
from unittest import mock

import gama_harness as g
from gama_core.fastpath.try_fast_capital_pct import try_fast_capital_pct
from gama_core.fastpath.try_fast_path_check import try_fast_path_check
from gama_core.mcp.mcp_server_known import _mcp_server_known
from gama_core.media.bbox_to_desc import _bbox_to_desc
from gama_core.memory.recall_hits import _recall_hits
from gama_core.security.sandbox_run import sandbox_run
from gama_core.security.workdir_target_allowed import _workdir_target_allowed
from gama_core.text.rules_sources import _rules_sources
from gama_core.text.slash_parse_md import _slash_parse_md
from gama_core.tools.nt3_code_static_check import _nt3_code_static_check
from gama_core.tools.nt_purge_pycache import _nt_purge_pycache
from gama_core.tools.run_output_tail import _run_output_tail
from gama_core.tools.toolset_parse import _toolset_parse
from gama_core.validation.no_progress_words import _no_progress_words
from gama_core.validation.say_proofs_strip import _say_proofs_strip

import json as _json
import glob as _glob


class Fake(types.SimpleNamespace):
    pass


def _h(**kw):
    base = dict(os=os, re=re, _re=re, json=_json, time=time, _glob=_glob, log=lambda *a, **k: None)
    base.update(kw)
    return Fake(**base)


class TestWrapperForwarding(unittest.TestCase):
    # (wrapper name, core alias in harness, args, kwargs, expected core kwargs)
    CASES = [
        ("_recall_hits", "_recall_hits_core", ({"a": 1},), {}, {}),
        ("_bbox_to_desc", "_bbox_to_desc_core", ("x",), {"w": 5, "h": 6}, {"w": 5, "h": 6}),
        ("_bbox_to_desc", "_bbox_to_desc_core", ("x",), {}, {"w": None, "h": None}),
        ("_slash_parse_md", "_slash_parse_md_core", ("raw",), {}, {}),
        ("sandbox_run", "sandbox_run_core", ("echo",), {},
         {"image": "python:3.12-slim", "net": False, "timeout": 120, "node": "localnode", "mount": None}),
        ("sandbox_run", "sandbox_run_core", ("echo",), {"net": True, "node": "n1", "mount": "/m", "timeout": 3, "image": "i"},
         {"image": "i", "net": True, "timeout": 3, "node": "n1", "mount": "/m"}),
        ("try_fast_path_check", "try_fast_path_check_core", ("t",), {}, {}),
        ("_mcp_server_known", "_mcp_server_known_core", ("n",), {}, {}),
        ("_nt_purge_pycache", "_nt_purge_pycache_core", ("/r",), {},
         {"maxn": 200, "budget_s": 0.4, "max_dirs": 3000}),
        ("_nt_purge_pycache", "_nt_purge_pycache_core", ("/r",), {"maxn": 1, "budget_s": 2, "max_dirs": 3},
         {"maxn": 1, "budget_s": 2, "max_dirs": 3}),
        ("_no_progress_words", "_no_progress_words_core", ({},), {}, {}),
        ("_say_proofs_strip", "_say_proofs_strip_core", ("t",), {}, {}),
        ("_toolset_parse", "_toolset_parse_core", ("core",), {}, {}),
        ("_workdir_target_allowed", "_workdir_target_allowed_core", ("t", "r", "x"), {}, {}),
        ("_nt3_code_static_check", "_nt3_code_static_check_core", ("1",), {}, {}),
        ("_rules_sources", "_rules_sources_core", (), {}, {}),
        ("_run_output_tail", "_run_output_tail_core", ("t", {}), {}, {}),
        ("try_fast_capital_pct", "try_fast_capital_pct_core", ("t",), {}, {}),
    ]

    def test_forwarding_passes_harness_module_and_defaults(self):
        for name, core, args, kw, exp_kw in self.CASES:
            with self.subTest(name=name, kw=kw):
                fn = getattr(g, name)
                if getattr(fn, "__name__", None) != name:
                    if g._external_profile():
                        continue  # fastpath gate replaces try_fast_* wrappers in external profile
                    self.fail("unexpected wrapper override: %s" % name)
                self.assertTrue(hasattr(g, core), core)
                with mock.patch.object(g, core, return_value="SENTINEL") as m:
                    res = getattr(g, name)(*args, **kw)
                self.assertEqual(res, "SENTINEL")
                m.assert_called_once()
                ca, ckw = m.call_args
                self.assertIs(ca[0], g)  # harness module passed
                self.assertEqual(ca[1:], args)
                self.assertEqual(ckw, exp_kw)

    def test_try_fast_wrappers_forward_even_under_external_profile(self):
        if getattr(g.try_fast_capital_pct, "__name__", None) != "try_fast_capital_pct":
            if g._external_profile():
                self.skipTest("fastpath gate replaces try_fast_* wrappers in external profile")
            self.fail("unexpected fastpath override")
        with mock.patch.object(g, "_external_profile", return_value=True):
            self.assertEqual(g.try_fast_capital_pct("glavni grad srbije")["fastpath"], "capital")
            self.assertIsNone(g.try_fast_path_check("nista"))

    def test_fastpath_gate_exempts_core_aliases(self):
        saved = {n: v for n, v in vars(g).items() if n.startswith("try_fast_")}
        try:
            with mock.patch.object(g, "_external_profile", return_value=False), \
                    mock.patch.object(g, "_FASTPATH_CORE", set()), \
                    mock.patch.dict("os.environ", {"GAMA_FASTPATH_CORE_ONLY": "1"}):
                g._apply_fastpath_core_gate_core()
                self.assertIs(g.try_fast_path_check_core, saved["try_fast_path_check_core"])
                self.assertTrue(callable(g.try_fast_path_check_core))
                self.assertNotEqual(getattr(g.try_fast_path_check, "__name__", ""), "try_fast_path_check")
        finally:
            for n, v in saved.items():
                setattr(g, n, v)

    def test_external_profile_gate_clears_fastpath_sets(self):
        old_core, old_lean = g._FASTPATH_CORE, g._FASTPATH_LEAN
        try:
            with mock.patch.object(g, "_external_profile", return_value=True), \
                    mock.patch.object(g, "_apply_fastpath_core_gate_core", lambda *a, **k: None):
                g._apply_fastpath_core_gate()
                self.assertEqual(g._FASTPATH_CORE, set())
                self.assertEqual(g._FASTPATH_LEAN, set())
        finally:
            g._FASTPATH_CORE, g._FASTPATH_LEAN = old_core, old_lean


class TestSignatures(unittest.TestCase):
    def test_signatures_and_defaults(self):
        def sig(f):
            return [(p.name, p.default) for p in inspect.signature(f).parameters.values()]
        E = inspect.Parameter.empty
        self.assertEqual(sig(_recall_hits), [("harness", E), ("r", E)])
        self.assertEqual(sig(_bbox_to_desc), [("harness", E), ("txt", E), ("w", None), ("h", None)])
        self.assertEqual(sig(sandbox_run), [("harness", E), ("cmd", E), ("image", "python:3.12-slim"), ("net", False),
                                            ("timeout", 120), ("node", "localnode"), ("mount", None)])
        self.assertEqual(sig(_nt_purge_pycache), [("harness", E), ("root", E), ("maxn", 200), ("budget_s", 0.4), ("max_dirs", 3000)])
        self.assertEqual(sig(_workdir_target_allowed), [("harness", E), ("target", E), ("root", E), ("txt", E)])
        self.assertEqual(sig(_rules_sources), [("harness", E)])
        self.assertEqual(sig(_run_output_tail), [("harness", E), ("text", E), ("out", E)])
        for f in (_slash_parse_md, try_fast_path_check, _mcp_server_known, _no_progress_words, _say_proofs_strip,
                  _toolset_parse, _nt3_code_static_check, try_fast_capital_pct):
            self.assertEqual(list(inspect.signature(f).parameters)[0], "harness")
            self.assertEqual(len(inspect.signature(f).parameters), 2)


class TestRecallHits(unittest.TestCase):
    def test_variants(self):
        h = _h()
        self.assertEqual(_recall_hits(h, {"hits": [1, 2]}), [1, 2])
        self.assertEqual(_recall_hits(h, {"result": {"hits": [3]}}), [3])
        self.assertEqual(_recall_hits(h, {"results": {"results": [4]}}), [4])
        self.assertEqual(_recall_hits(h, {"result": [5]}), [5])

    def test_text_fallback(self):
        out = _recall_hits(_h(), {"text": "- a\n\n b \n"})
        self.assertEqual([x["text"] for x in out], ["a", "b"])
        self.assertTrue(all(x["ref"] == "memory_search" and x["score"] is None for x in out))

    def test_negative(self):
        h = _h()
        self.assertEqual(_recall_hits(h, None), [])
        self.assertEqual(_recall_hits(h, []), [])
        self.assertEqual(_recall_hits(h, {}), [])
        self.assertEqual(_recall_hits(h, {"text": "  "}), [])
        self.assertEqual(_recall_hits(h, {"hits": "nope"}), [])


class TestBbox(unittest.TestCase):
    def test_positions_and_translation(self):
        t = '[{"bbox_2d":[0,0,100,100],"label":"red button"},{"bbox_2d":[900,900,1000,1000],"label":"icon"}]'
        r = _bbox_to_desc(_h(), t)
        self.assertTrue(r.startswith("Na slici: "))
        self.assertIn("icon (dolje desno)".replace("icon", "ikona"), r)
        self.assertIn("(gore lijevo)", r)
        self.assertTrue(r.endswith("."))

    def test_center(self):
        r = _bbox_to_desc(_h(), '{"bbox_2d":[450,450,550,550],"label":"Window"}')
        self.assertEqual(r, "Na slici: prozor (u sredini).")

    def test_max_eight_and_empty(self):
        one = '{"bbox_2d":[1,1,2,2],"label":"zzz"}'
        r = _bbox_to_desc(_h(), ",".join([one] * 12))
        self.assertEqual(r.count("zzz"), 8)
        self.assertEqual(_bbox_to_desc(_h(), "nothing"), "")
        self.assertEqual(_bbox_to_desc(_h(), None), "")

    def test_error_in_harness(self):
        with self.assertRaises(AttributeError):
            _bbox_to_desc(Fake(), "x")  # eager harness binding outside try


class TestSlashParse(unittest.TestCase):
    def test_frontmatter(self):
        raw = "---\ndescription: \"Do it\"\nargument_hint: <x>\nmodel: " + "m" * 200 + "\ntools: a,b\nbogus\n---\nBody here\n"
        d, b, meta = _slash_parse_md(_h(), raw)
        self.assertEqual(d, "Do it")
        self.assertEqual(b, "Body here")
        self.assertEqual(meta["argument_hint"], "<x>")
        self.assertEqual(len(meta["model"]), 120)
        self.assertEqual(meta["allowed-tools"], "a,b")

    def test_no_frontmatter_desc_from_body(self):
        d, b, meta = _slash_parse_md(_h(), "# Title\n\n" + "x" * 300 + "\nmore")
        self.assertEqual(d, "x" * 160)
        self.assertEqual(meta, {})

    def test_empty(self):
        self.assertEqual(_slash_parse_md(_h(), None), ("", "", {}))


class TestSandboxRun(unittest.TestCase):
    def test_empty_cmd(self):
        self.assertEqual(sandbox_run(_h(fleet_shell=None), ""), {"ok": False, "err": "no command"})

    def test_remote_node_builds_quoted_docker_cmd(self):
        calls = []

        def fs(node, cmd, timeout=0):
            calls.append((node, cmd, timeout))
            return {"ok": True, "stdout": "o" * 7000, "err": "e" * 500}
        r = sandbox_run(_h(fleet_shell=fs), "echo 'hi there'", node="n1", timeout=7, mount="/tmp/x")
        self.assertTrue(r["ok"])
        self.assertEqual(r["node"], "n1")
        self.assertEqual(len(r["out"]), 6000)
        self.assertEqual(len(r["err"]), 300)
        node, cmd, to = calls[0]
        self.assertEqual((node, to), ("n1", 7))
        self.assertIn("--network=none", cmd)
        self.assertIn("--cap-drop=ALL", cmd)
        self.assertIn("/tmp/x:/work", cmd)
        self.assertIn("'echo '\"'\"'hi there'\"'\"''", cmd)

    def test_remote_net_true_drops_network_none(self):
        calls = []
        sandbox_run(_h(fleet_shell=lambda n, c, timeout=0: calls.append(c) or {"ok": False}), "x", node="n", net=True)
        self.assertNotIn("--network=none", calls[0])

    def test_remote_exception(self):
        def boom(*a, **k):
            raise RuntimeError("down")
        r = sandbox_run(_h(fleet_shell=boom), "x", node="n")
        self.assertFalse(r["ok"])
        self.assertIn("sandbox ssh: down", r["err"])

    def test_local_uses_fake_subprocess(self):
        fake = types.SimpleNamespace(returncode=0, stdout=b"A" * 7000, stderr=b"warn")
        with mock.patch("subprocess.run", return_value=fake) as m:
            r = sandbox_run(_h(fleet_shell=None), "ls", net=True)
        args = m.call_args[0][0]
        self.assertEqual(args[:3], ["docker", "run", "--rm"])
        self.assertNotIn("--network=none", args)
        self.assertEqual(args[-3:], ["sh", "-c", "ls"])
        self.assertTrue(r["ok"])
        self.assertEqual(len(r["out"]), 6000)
        self.assertEqual(r["err"], "warn")
        self.assertTrue(r["net"])
        self.assertEqual(r["image"], "python:3.12-slim")

    def test_local_failure_and_exception(self):
        fake = types.SimpleNamespace(returncode=1, stdout=b"", stderr=b"x")
        with mock.patch("subprocess.run", return_value=fake):
            self.assertFalse(sandbox_run(_h(fleet_shell=None), "ls")["ok"])
        with mock.patch("subprocess.run", side_effect=OSError("nodocker")):
            r = sandbox_run(_h(fleet_shell=None), "ls")
        self.assertFalse(r["ok"])
        self.assertIn("sandbox: nodocker", r["err"])


class TestPathCheck(unittest.TestCase):
    def test_exists_and_missing(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "f.txt")
            with open(p, "w") as f:
                f.write("abc")
            r = try_fast_path_check(_h(), "postoji li %s?" % p)
            self.assertIn("exists (3 bytes)", r["say"])
            self.assertEqual(r["fastpath"], "path_check")
            self.assertEqual(r["trajectory"][0]["args"]["path"], p)
            r2 = try_fast_path_check(_h(), "does %s exist" % os.path.join(d, "nope"))
            self.assertIn("does not exist", r2["say"])

    def test_negatives(self):
        h = _h()
        self.assertIsNone(try_fast_path_check(h, "hello /tmp"))  # no trigger
        self.assertIsNone(try_fast_path_check(h, "does it exist?"))  # no path
        self.assertIsNone(try_fast_path_check(h, "exists? /tmp " + "x" * 230))  # too long
        self.assertIsNone(try_fast_path_check(h, "exists? /tmp ```"))
        self.assertIsNone(try_fast_path_check(h, "exists? /tmp TASK.md"))
        self.assertIsNone(try_fast_path_check(h, None))

    def test_trailing_punct_stripped_boundary(self):
        r = try_fast_path_check(_h(), "exists? /etc.")
        self.assertIn("`/etc`", r["say"])


class TestMcpKnown(unittest.TestCase):
    def test_sources(self):
        bridge = types.SimpleNamespace(servers=lambda: {"stdio": {"servers": {"alpha": {}}}})
        h = _h(_mcp_bridge=bridge, _nt4_mcp_disabled=lambda: ["beta"])
        self.assertTrue(_mcp_server_known(h, "alpha"))
        self.assertTrue(_mcp_server_known(h, "beta"))
        self.assertFalse(_mcp_server_known(h, "gamma"))
        self.assertFalse(_mcp_server_known(h, ""))
        self.assertFalse(_mcp_server_known(h, None))

    def test_errors_tolerated(self):
        def boom():
            raise RuntimeError
        bridge = types.SimpleNamespace(servers=boom)
        h = _h(_mcp_bridge=bridge, _nt4_mcp_disabled=boom)
        self.assertFalse(_mcp_server_known(h, "zzz_unlikely_server"))
        self.assertFalse(_mcp_server_known(_h(_mcp_bridge=None, _nt4_mcp_disabled=lambda: None), "zzz_unlikely_server"))


class TestPurgePycache(unittest.TestCase):
    def test_purges_and_skips(self):
        with tempfile.TemporaryDirectory() as d:
            for sub in ("a", "b/c", "node_modules/x", ".git/y"):
                os.makedirs(os.path.join(d, sub, "__pycache__"))
            n = _nt_purge_pycache(_h(), d)
            self.assertEqual(n, 2)
            self.assertFalse(os.path.exists(os.path.join(d, "a", "__pycache__")))
            self.assertFalse(os.path.exists(os.path.join(d, "b/c", "__pycache__")))
            self.assertTrue(os.path.exists(os.path.join(d, "node_modules/x", "__pycache__")))
            self.assertTrue(os.path.exists(os.path.join(d, ".git/y", "__pycache__")))

    def test_maxn_and_missing_root(self):
        with tempfile.TemporaryDirectory() as d:
            for sub in ("a", "b", "c"):
                os.makedirs(os.path.join(d, sub, "__pycache__"))
            self.assertEqual(_nt_purge_pycache(_h(), d, maxn=1), 1)
            self.assertEqual(_nt_purge_pycache(_h(), os.path.join(d, "nonexistent")), 0)

    def test_budget_zero_dirs(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "a", "__pycache__"))
            self.assertEqual(_nt_purge_pycache(_h(), d, max_dirs=0), 0)
            self.assertTrue(os.path.exists(os.path.join(d, "a", "__pycache__")))


class TestNoProgressWords(unittest.TestCase):
    H = dict(_NO_PROGRESS_META_KEYS=("ok", "err", "error", "tool", "args", "ts", "status"))

    def test_dict(self):
        h = _h(**self.H)
        r = _no_progress_words(h, {"ok": True, "tool": "x", "say": "Hello, World!", "n": 5, "flag": False, "l": ["ab"]})
        self.assertEqual(r, frozenset({"hello", "world", "5", "ab", "l"}) - {"l"})

    def test_list_str_none(self):
        h = _h(**self.H)
        self.assertEqual(_no_progress_words(h, ["A", "b"]), frozenset({"a", "b"}))
        self.assertEqual(_no_progress_words(h, "Foo-bar"), frozenset({"foo", "bar"}))
        self.assertEqual(_no_progress_words(h, None), frozenset())
        self.assertEqual(_no_progress_words(h, {}), frozenset())

    def test_error_returns_empty(self):
        self.assertEqual(_no_progress_words(_h(**self.H, json=None), ["x"]), frozenset())


class TestSayProofsStrip(unittest.TestCase):
    H = dict(_PROOF_LABEL_RE=g._PROOF_LABEL_RE, _PROOF_NOISE_TOK=g._PROOF_NOISE_TOK)

    def test_strips_noisy_tail(self):
        h = _h(**self.H)
        r = _say_proofs_strip(h, "Rezultat je 42 za ovaj zadatak.\nProof: {ok:true, receipt ab12cd}")
        self.assertEqual(r, "Rezultat je 42 za ovaj zadatak.")

    def test_inline_receipt_removed(self):
        h = _h(**self.H)
        r = _say_proofs_strip(h, "Gotovo je uspjesno obavljeno, receipt abcdef12 (chain seq 3, potpisan).")
        self.assertNotIn("receipt", r)
        self.assertNotIn("chain seq", r)

    def test_non_noisy_tail_kept(self):
        h = _h(**self.H)
        t = "Uvod dugacak tekst ovdje.\nProof: obican tekst bez suma"
        self.assertEqual(_say_proofs_strip(h, t), t)

    def test_huge_noisy_tail_kept(self):
        h = _h(**self.H)
        t = "Uvod dugacak tekst ovdje.\nProof: receipt " + "x" * 900
        self.assertIn("Proof:", _say_proofs_strip(h, t))

    def test_short_result_returns_original(self):
        h = _h(**self.H)
        t = "Ok.\nProof: {ok:true, receipt ab12cd, sha256 of something long enough here}"
        self.assertEqual(_say_proofs_strip(h, t), t)

    def test_none_and_error(self):
        self.assertEqual(_say_proofs_strip(_h(**self.H), None), "")
        self.assertEqual(_say_proofs_strip(_h(_PROOF_LABEL_RE=None, _PROOF_NOISE_TOK=(), ), "abc"), "abc")


class TestToolsetParse(unittest.TestCase):
    def _h(self, known=("sql", "code", "fs_read")):
        return _h(TOOLSET_BUNDLES={"core": ["sql", "fs_read"], "code": ["fs_write", "run"]},
                  _known_tool_names=lambda: list(known), _tool_canon=lambda x: str(x).strip().lower())

    def test_none_and_invalid(self):
        self.assertEqual(_toolset_parse(self._h(), None), (None, []))
        self.assertEqual(_toolset_parse(self._h(), 5), ({"__none__"}, ["invalid"]))
        self.assertEqual(_toolset_parse(self._h(), ""), ({"__none__"}, []))
        self.assertEqual(_toolset_parse(self._h(), " , "), ({"__none__"}, []))

    def test_bundle_and_list(self):
        self.assertEqual(_toolset_parse(self._h(), "core"), ({"sql", "fs_read"}, []))
        n, u = _toolset_parse(self._h(), ["SQL", "nope"])
        self.assertEqual(n, {"sql", "nope"})
        self.assertEqual(u, ["nope"])

    def test_bundle_collision_real_tool_wins(self):
        n, u = _toolset_parse(self._h(), "code")
        self.assertEqual(n, {"code"})
        n2, _ = _toolset_parse(self._h(known=("sql",)), "code")
        self.assertEqual(n2, {"fs_write", "run"})

    def test_known_names_error(self):
        def boom():
            raise RuntimeError
        h = self._h()
        h._known_tool_names = boom
        self.assertEqual(_toolset_parse(h, "zzz"), ({"zzz"}, []))


class TestWorkdirAllowed(unittest.TestCase):
    def test_cases(self):
        with tempfile.TemporaryDirectory() as d:
            root = os.path.realpath(d)
            h = _h(_cwd_effective=lambda: root)
            self.assertTrue(_workdir_target_allowed(h, "", root, ""))
            self.assertTrue(_workdir_target_allowed(h, "/dev/null", root, ""))
            self.assertTrue(_workdir_target_allowed(h, "sub/f.txt", root, ""))  # relative -> cwd
            self.assertTrue(_workdir_target_allowed(h, os.path.join(root, "a"), root, ""))
            self.assertTrue(_workdir_target_allowed(h, root, root, ""))
            self.assertFalse(_workdir_target_allowed(h, "/etc/passwd", root, "nothing"))
            self.assertFalse(_workdir_target_allowed(h, root + "_evil/x", root, ""))  # prefix boundary
            self.assertTrue(_workdir_target_allowed(h, "/etc/passwd", "", ""))  # no root
            self.assertTrue(_workdir_target_allowed(h, "/etc/x/out.txt", root, "create /etc/x now."))
            self.assertFalse(_workdir_target_allowed(h, "/etc/y/out.txt", root, "create /etc/x now."))

    def test_error_allows(self):
        self.assertTrue(_workdir_target_allowed(_h(_cwd_effective=lambda: 1 / 0), "rel", "/r", ""))


class TestNt3Static(unittest.TestCase):
    H = dict(_NT3_CODE_BAN_ATTR=g._NT3_CODE_BAN_ATTR, _NT3_CODE_BAN_CALL=g._NT3_CODE_BAN_CALL,
             _NT3_CODE_BAN_MOD=g._NT3_CODE_BAN_MOD)

    def chk(self, s):
        return _nt3_code_static_check(_h(**self.H), s)

    def test_ok(self):
        self.assertEqual(self.chk("import json\nprint(json.dumps(1))"), "")
        self.assertEqual(self.chk(""), "")

    def test_bans(self):
        self.assertIn("zabranjen import 'subprocess'", self.chk("import subprocess"))
        self.assertIn("zabranjen import 'socket'", self.chk("from socket.x import y"))
        self.assertIn("zabranjen poziv 'eval()'", self.chk("eval('1')"))
        self.assertIn("zabranjen poziv 'os.system()'", self.chk("import os\nos.system('x')"))
        self.assertIn("linija 2", self.chk("import os\nos.system('x')"))

    def test_syntax_error(self):
        r = self.chk("def (")
        self.assertTrue(r.startswith("syntax error linija 1"))


class TestRulesSources(unittest.TestCase):
    def test_precedence(self):
        with tempfile.TemporaryDirectory() as d:
            ud = os.path.join(d, "rules")
            os.makedirs(ud)
            for n in ("b.md", "a.md"):
                open(os.path.join(ud, n), "w").close()
            open(os.path.join(ud, "skip.txt"), "w").close()
            cwd = os.path.join(d, "proj")
            os.makedirs(cwd)
            open(os.path.join(cwd, "AGENTS.md"), "w").close()
            team = os.path.join(d, "team", "AGENTS.md")
            os.makedirs(os.path.dirname(team))
            open(team, "w").close()
            h = _h(RULES_TEAM_FILE=team)
            with mock.patch.dict(os.environ, {"GAMA_RULES_DIR": ud}), mock.patch("os.getcwd", return_value=cwd):
                r = _rules_sources(h)
            self.assertEqual([s for s, _ in r], ["user", "user", "project", "team"])
            self.assertEqual([os.path.basename(p) for _, p in r[:2]], ["a.md", "b.md"])

    def test_dedup_team_equals_project_and_missing(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "AGENTS.md")
            open(p, "w").close()
            with mock.patch.dict(os.environ, {"GAMA_RULES_DIR": os.path.join(d, "none")}), \
                    mock.patch("os.getcwd", return_value=d):
                r = _rules_sources(_h(RULES_TEAM_FILE=p))
            self.assertEqual(r, [("team", p)])
            with mock.patch.dict(os.environ, {"GAMA_RULES_DIR": os.path.join(d, "none")}), \
                    mock.patch("os.getcwd", return_value=d):
                self.assertEqual(_rules_sources(_h(RULES_TEAM_FILE=os.path.join(d, "missing"))), [("project", p)])

    def test_getcwd_error(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.dict(os.environ, {"GAMA_RULES_DIR": d}), mock.patch("os.getcwd", side_effect=OSError):
            self.assertEqual(_rules_sources(_h(RULES_TEAM_FILE=os.path.join(d, "x"))), [])


class TestRunOutputTail(unittest.TestCase):
    def run_it(self, text, out, env=None, logs=None):
        logs = logs if logs is not None else []
        h = _h(log=lambda *a, **k: logs.append(a))
        with mock.patch.dict(os.environ, env or {}):
            _run_output_tail(h, text, out)
        return out

    def test_appends(self):
        out = {"say": "Gotovo.", "trajectory": [{"ok": True, "out_tail": "+ cmd\nhello world\n3 1:2 python x"}]}
        logs = []
        self.run_it("napravi i pokreni", out, logs=logs)
        self.assertEqual(out["say"], "Gotovo.\n\nOutput: hello world")
        self.assertEqual(len(logs), 1)

    def test_skips(self):
        base = lambda: {"say": "x", "trajectory": [{"ok": True, "out_tail": "hello world"}]}
        o = base(); self.run_it("napravi", o); self.assertEqual(o["say"], "x")  # no run verb
        o = base(); self.run_it("pokreni", o, env={"GAMA_RUN_OUTPUT_TAIL": "off"}); self.assertEqual(o["say"], "x")
        o = {"say": "hello world here", "trajectory": [{"ok": True, "out_tail": "hello world"}]}
        self.run_it("run it", o); self.assertEqual(o["say"], "hello world here")  # already present
        o = {"say": "Output: z", "trajectory": [{"ok": True, "out_tail": "hello world"}]}
        self.run_it("run it", o); self.assertEqual(o["say"], "Output: z")
        o = {"say": "x", "trajectory": [{"ok": True, "out_tail": "0"}]}
        self.run_it("run it", o); self.assertEqual(o["say"], "x")
        o = {"say": "x", "trajectory": [{"ok": True, "out_tail": "short"}]}  # < 8 chars
        self.run_it("run it", o); self.assertEqual(o["say"], "x")
        o = {"say": "x", "trajectory": [{"ok": False, "out_tail": "hello world"}]}
        self.run_it("run it", o); self.assertEqual(o["say"], "x")

    def test_non_dict_and_error(self):
        self.assertIsNone(_run_output_tail(_h(), "run", "notdict"))
        self.assertIsNone(_run_output_tail(_h(), "run", None))
        with self.assertRaises(AttributeError):
            _run_output_tail(Fake(), "run", {})  # eager harness binding before try


class TestCapitalPct(unittest.TestCase):
    H = dict(_CAPITALS=g._CAPITALS, _folda=lambda s: s)

    def f(self, t):
        return try_fast_capital_pct(_h(**self.H), t)

    def test_capital_only(self):
        r = self.f("Koji je glavni grad Srbije?")
        self.assertEqual(r, {"ok": True, "say": "Glavni grad: **Beograd**", "steps": 0, "fastpath": "capital"})

    def test_pct(self):
        r = self.f("glavni grad hrvatske i 15,5% od 200")
        self.assertEqual(r["fastpath"], "capital_pct")
        self.assertIn("**Zagreb**", r["say"])
        self.assertIn("**31.00**", r["say"])

    def test_city_vat_format_and_rounding(self):
        r = self.f("glavni grad Italije CITY= VAT= 12.5% od 0.01")
        self.assertEqual(r["say"], "CITY=Rim;VAT=0.00")
        r = self.f("glavni grad Italije CITY= 12.5% of 0.04")
        self.assertEqual(r["say"], "CITY=Rim;VAT=0.01")  # ROUND_HALF_UP of 0.005

    def test_negatives(self):
        self.assertIsNone(self.f("bez tema"))
        self.assertIsNone(self.f("zapamti glavni grad srbije"))
        self.assertIsNone(self.f("glavni grad juzne amerike"))
        self.assertIsNone(self.f("glavni grad nepoznate zemlje"))
        self.assertIsNone(self.f("glavni grad srbije i hrvatske"))  # ambiguous
        self.assertIsNone(self.f(None))


if __name__ == "__main__":
    unittest.main()
