import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import gama_interop as io  # noqa: E402


def _w(root, rel, text):
    p = Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


class TestInstructionStack(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.root = os.path.join(self._td.name, "repo")
        os.makedirs(self.root)

    def tearDown(self):
        self._td.cleanup()

    def paths(self, ctx):
        return [p["path"] for p in ctx["precedence"]]

    def test_all_sources_and_order(self):
        _w(self.root, "AGENTS.md", "# Agents\n- be nice\n")
        _w(self.root, "GEMINI.md", "# Gemini\n- gem rule\n")
        _w(self.root, ".clinerules", "cline file rule\n")
        _w(self.root, "src/AGENTS.md", "# Src\n- src rule\n")
        ctx = io.import_instructions(self.root)
        self.assertTrue(ctx["ok"])
        self.assertEqual(self.paths(ctx), ["AGENTS.md", "GEMINI.md", ".clinerules", "src/AGENTS.md"])
        self.assertEqual([s["path"] for s in ctx["sources"]], self.paths(ctx))
        self.assertEqual(ctx["precedence"][-1]["depth"], 1)
        self.assertEqual(ctx["precedence"][-1]["scope"], "src")
        self.assertEqual(ctx["precedence"][0]["scope"], ".")
        self.assertIn("src rule", io.to_prompt(ctx))
        self.assertIsInstance(ctx["warnings"], list)

    def test_clinerules_dir_sorted_and_limited(self):
        for i in range(25):
            _w(self.root, ".clinerules/r%02d.md" % i, "rule %d\n" % i)
        _w(self.root, ".clinerules/notes.txt", "ignored\n")
        ctx = io.import_instructions(self.root)
        cl = [p for p in self.paths(ctx) if p.startswith(".clinerules/")]
        self.assertEqual(len(cl), 20)
        self.assertEqual(cl, sorted(cl))
        self.assertTrue(any(w["kind"] == "too-many" for w in ctx["warnings"]))

    def test_nested_depth_and_skips(self):
        _w(self.root, "a/b/c/AGENTS.md", "depth3\n")
        _w(self.root, "a/b/c/d/AGENTS.md", "depth4\n")
        _w(self.root, "node_modules/x/AGENTS.md", "nm\n")
        _w(self.root, ".git/AGENTS.md", "git\n")
        _w(self.root, "a/CLAUDE.local.md", "local\n")
        ctx = io.import_instructions(self.root)
        self.assertEqual(self.paths(ctx), ["a/CLAUDE.local.md", "a/b/c/AGENTS.md"])

    def test_nested_max_files(self):
        for i in range(35):
            _w(self.root, "d%02d/AGENTS.md" % i, "x%d\n" % i)
        ctx = io.import_instructions(self.root)
        self.assertEqual(len(ctx["precedence"]), 30)
        self.assertTrue(any(w["kind"] == "too-many" for w in ctx["warnings"]))

    def test_precedence_stable_deeper_last(self):
        _w(self.root, "z/AGENTS.md", "z\n")
        _w(self.root, "a/b/AGENTS.md", "ab\n")
        _w(self.root, "a/AGENTS.md", "a\n")
        _w(self.root, "CLAUDE.md", "root\n")
        c1 = io.import_instructions(self.root)
        c2 = io.import_instructions(self.root)
        self.assertEqual(self.paths(c1), self.paths(c2))
        self.assertEqual(self.paths(c1), ["CLAUDE.md", "a/AGENTS.md", "z/AGENTS.md", "a/b/AGENTS.md"])
        depths = [p["depth"] for p in c1["precedence"]]
        self.assertEqual(depths, sorted(depths))

    def test_secret_redaction(self):
        _sk = "sk-" + "abcdefghijklmnop1234"
        _gh = "ghp_" + "abcdefghijkl123456"
        _w(self.root, "AGENTS.md", "key %s and password=hunter22\n" % _sk)
        _w(self.root, "sub/GEMINI.md", "token: %s\n" % _gh)
        ctx = io.import_instructions(self.root)
        p = ctx["system_prompt"]
        self.assertNotIn(_sk, p)
        self.assertNotIn("hunter22", p)
        self.assertNotIn(_gh, p)
        self.assertIn("REDACTED", p)

    def test_max_chars(self):
        _w(self.root, "AGENTS.md", "word " * 500)
        ctx = io.import_instructions(self.root, max_chars=100)
        self.assertLessEqual(ctx["total_chars"], 100)
        self.assertTrue(any(w["kind"] == "oversize" for w in ctx["warnings"]))

    def test_outside_root_and_symlinks_rejected(self):
        outside = os.path.join(self._td.name, "outside")
        os.makedirs(outside)
        _w(outside, "secret.md", "OUTSIDE SECRET\n")
        _w(outside, "AGENTS.md", "OUTSIDE AGENTS\n")
        try:
            os.symlink(os.path.join(outside, "secret.md"), os.path.join(self.root, "CLAUDE.md"))
            os.symlink(outside, os.path.join(self.root, "linked"))
            os.symlink(outside, os.path.join(self.root, ".clinerules"))
            os.symlink(outside, os.path.join(self.root, "docs"))
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        _w(self.root, "AGENTS.md", "inside\n")
        ctx = io.import_instructions(self.root)
        self.assertNotIn("OUTSIDE", ctx["system_prompt"])
        self.assertEqual(self.paths(ctx), ["AGENTS.md"])

    def test_oversize_file_warning(self):
        _w(self.root, "AGENTS.md", "a" * (io.MAX_FILE_BYTES + 1))
        ctx = io.import_instructions(self.root)
        self.assertFalse(ctx["ok"])
        self.assertTrue(any(w["kind"] == "oversize" and w["path"] == "AGENTS.md" for w in ctx["warnings"]))

    def test_conflict_warning(self):
        _w(self.root, "AGENTS.md", "use tabs\n")
        _w(self.root, "CLAUDE.md", "use spaces\n")
        ctx = io.import_instructions(self.root)
        self.assertTrue(any(w["kind"] == "conflict" for w in ctx["warnings"]))

    def test_applies_to_metadata(self):
        _w(self.root, "AGENTS.md", "<!-- applies: src/**/*.py -->\n# T\n- r\n")
        _w(self.root, "src/GEMINI.md", "# applies: *.ts, lib/**\nrule\n")
        _w(self.root, "CLAUDE.md", "plain\n")
        ctx = io.import_instructions(self.root)
        by = {p["path"]: p for p in ctx["precedence"]}
        self.assertEqual(by["AGENTS.md"]["applies_to"], ["src/**/*.py"])
        self.assertEqual(by["src/GEMINI.md"]["applies_to"], ["*.ts", "lib/**"])
        self.assertEqual(by["CLAUDE.md"]["applies_to"], [])

    def test_backward_compat_keys_and_missing_root(self):
        _w(self.root, "README.md", "# T\n\nFirst para.\n\nSecond.\n")
        ctx = io.import_instructions(self.root)
        for k in ("ok", "sources", "system_prompt", "skills", "total_chars", "precedence", "warnings"):
            self.assertIn(k, ctx)
        self.assertNotIn("Second", ctx["system_prompt"])
        bad = io.import_instructions(os.path.join(self.root, "nope"))
        self.assertFalse(bad["ok"])
        self.assertEqual(bad["precedence"], [])


if __name__ == "__main__":
    unittest.main()
