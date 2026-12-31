"""Offline characterization tests for gama_nt_apply_patch.nt_apply_patch and harness wrapper g._nt_apply_patch."""
import os
import re
import subprocess
import time
import types

import gama_nt_apply_patch as m
import gama_harness as g


class Env:
    def __init__(self, tmp_path, git=True, roots_ok=True, runs=None, repair=None,
                 fc_warn=None, filt="__default__", repair_raises=None):
        self.repo = str(tmp_path / "repo")
        os.makedirs(self.repo, exist_ok=True)
        if git:
            os.makedirs(os.path.join(self.repo, ".git"), exist_ok=True)
        self.repos_dir = str(tmp_path)
        self.roots_ok = roots_ok
        self.runs = list(runs or [])  # list of (rc, stdout, stderr) or Exception
        self.run_calls = []
        self.repair_calls = []
        self.repair = repair if repair is not None else {"ok": True, "applied": True}
        self.repair_raises = repair_raises
        self.ct_begin_calls = []
        self.ct_end_calls = []
        self.fc_chk_calls = []
        self.fc_rec_calls = []
        self.fc_warn = fc_warn
        self.filt = filt
        self.filter_calls = []
        self.in_roots_calls = []

        def run(argv, **kw):
            self.run_calls.append((argv, kw))
            r = self.runs.pop(0) if self.runs else (0, "", "")
            if isinstance(r, Exception):
                raise r
            return types.SimpleNamespace(returncode=r[0], stdout=r[1], stderr=r[2])

        def in_roots(p):
            self.in_roots_calls.append(p)
            return p if self.roots_ok else None

        def ct_begin(name, paths):
            self.ct_begin_calls.append((name, paths))
            return "tok"

        def ct_end(tok, ok):
            self.ct_end_calls.append((tok, ok))
            return {"id": "chg1"}

        def udiff_repair(patch, repo, apply=True):
            self.repair_calls.append((patch, repo, apply))
            if self.repair_raises:
                raise self.repair_raises
            return dict(self.repair)

        def udiff_filter(patch, idxs):
            self.filter_calls.append((patch, idxs))
            return patch if self.filt == "__default__" else self.filt

        def fc_chk(paths):
            self.fc_chk_calls.append(paths)
            return {"chk": 1}

        def fc_rec(paths, chk):
            self.fc_rec_calls.append((paths, chk))
            return self.fc_warn

        self.h = types.SimpleNamespace(
            _GAMA_REPOS_DIR=self.repos_dir,
            _ct_begin=ct_begin, _ct_end=ct_end,
            _ct_patch_paths=lambda patch, repo: ["a.py"],
            _fc_checks_for_paths=fc_chk, _fc_record_writes=fc_rec,
            _nt_in_roots=in_roots, _re=re,
            _udiff_filter=udiff_filter,
            _udiff_hunks=lambda p: [1, 2],
            _udiff_repair=udiff_repair,
            os=os,
            subprocess=types.SimpleNamespace(run=run, TimeoutExpired=subprocess.TimeoutExpired),
            time=time,
        )

    def call(self, args):
        return m.nt_apply_patch(self.h, args)


PATCH = "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1 +1 @@\n-x\n+y\n"


def test_repo_not_allowed(tmp_path):
    e = Env(tmp_path, roots_ok=False)
    r = e.call({"repo": e.repo, "patch": PATCH})
    assert r["ok"] is False and r["code"] == 403 and "repo path not allowed" in r["err"]


def test_repo_not_dir(tmp_path):
    e = Env(tmp_path)
    r = e.call({"repo": str(tmp_path / "nope"), "patch": PATCH})
    assert r["code"] == 403


def test_relative_repo_joined_with_repos_dir(tmp_path):
    e = Env(tmp_path)
    e.call({"repo": "repo", "patch": ""})
    assert e.in_roots_calls == [os.path.join(e.repos_dir, "repo")]


def test_default_repo_workspace(tmp_path):
    e = Env(tmp_path)
    e.call({"patch": ""})
    assert e.in_roots_calls == [os.path.join(e.repos_dir, "workspace")]


def test_nongit_empty_patch(tmp_path):
    e = Env(tmp_path, git=False)
    r = e.call({"repo": e.repo, "patch": "  \n", "dry_run": True})
    assert r == {"ok": True, "applied": False, "empty": True, "mode": "fuzzy",
                 "check_only": True, "repo": e.repo}
    assert e.repair_calls == []


def test_nongit_fuzzy_apply(tmp_path):
    e = Env(tmp_path, git=False)
    r = e.call({"repo": e.repo, "patch": PATCH})
    assert e.repair_calls == [(PATCH, e.repo, True)]
    assert r["ok"] and r["repo"] == e.repo and r["mode"] == "fuzzy"
    assert e.fc_chk_calls == [["a.py"]]
    assert e.fc_rec_calls == [(["a.py"], {"chk": 1})]
    assert "file_conflict" not in r


def test_nongit_fuzzy_file_conflict(tmp_path):
    e = Env(tmp_path, git=False, fc_warn="warn")
    r = e.call({"repo": e.repo, "patch": PATCH})
    assert r["file_conflict"] == "warn"


def test_nongit_check_only_skips_fc(tmp_path):
    e = Env(tmp_path, git=False)
    r = e.call({"repo": e.repo, "patch": PATCH, "check_only": True})
    assert e.repair_calls == [(PATCH, e.repo, False)]
    assert e.fc_chk_calls == [] and e.fc_rec_calls == []
    assert r["ok"]


def test_nongit_repair_failure_no_fc_record(tmp_path):
    e = Env(tmp_path, git=False, repair={"ok": False, "err": "x"})
    r = e.call({"repo": e.repo, "patch": PATCH})
    assert r["ok"] is False and e.fc_rec_calls == []


def test_nongit_repair_exception(tmp_path):
    e = Env(tmp_path, git=False, repair_raises=RuntimeError("boom"))
    r = e.call({"repo": e.repo, "patch": PATCH})
    assert r == {"ok": False, "err": "apply_patch fuzzy: boom", "repo": e.repo}


def test_git_empty_patch(tmp_path):
    e = Env(tmp_path)
    r = e.call({"repo": e.repo, "patch": ""})
    assert r == {"ok": True, "applied": False, "empty": True, "check_only": False,
                 "rc": 0, "stderr": "", "repo": e.repo}
    assert e.run_calls == []


def test_only_multi_file_rejected(tmp_path):
    e = Env(tmp_path)
    r = e.call({"repo": e.repo, "patch": PATCH + PATCH, "only": [1]})
    assert r["ok"] is False and "single file" in r["err"] and r["hunks"] == 2


def test_only_bad_selection(tmp_path):
    e = Env(tmp_path, filt=None)
    r = e.call({"repo": e.repo, "patch": PATCH, "hunks": 3})
    assert r["err"] == "neispravan izbor hunkova" and r["hunks"] == 2
    assert e.filter_calls == [(PATCH, [3])]


def test_only_filters_indices_and_ignores_non_digits(tmp_path):
    e = Env(tmp_path, filt=PATCH, runs=[(0, "", "")])
    e.call({"repo": e.repo, "patch": PATCH, "only": ["1", "x", 2], "dry_run": True})
    assert e.filter_calls[0][1] == [1, 2]


def test_check_only_plain_success(tmp_path):
    e = Env(tmp_path, runs=[(0, "", "ok")])
    r = e.call({"repo": e.repo, "patch": PATCH, "dry_run": True})
    assert r["ok"] and r["applied"] is False and r["check_only"] is True
    assert r["mode"] == "plain" and r["phase"] == "check" and r["stderr"] == "ok"
    assert r["hunks"] == [1, 2] and r["rc"] == 0
    argv, kw = e.run_calls[0]
    assert argv == ["git", "-C", e.repo, "apply", "--check", "--whitespace=nowarn", "-"]
    assert kw["input"] == PATCH and kw["cwd"] == e.repo and kw["timeout"] == 60
    assert kw["env"]["GIT_TERMINAL_PROMPT"] == "0" and kw["env"]["GIT_PAGER"] == "cat"
    assert e.ct_begin_calls == []


def test_unidiff_zero_fallback_check_only(tmp_path):
    e = Env(tmp_path, runs=[(1, "", "bad"), (0, "", "")])
    r = e.call({"repo": e.repo, "patch": PATCH, "check_only": True})
    assert r["ok"] and r["mode"] == "unidiff-zero"
    assert e.run_calls[1][0][4:7] == ["--check", "--unidiff-zero", "--recount"]


def test_apply_success_plain(tmp_path):
    e = Env(tmp_path, runs=[(0, "", ""), (0, "", "")])
    r = e.call({"repo": e.repo, "patch": PATCH})
    assert r["ok"] and r["applied"] is True and r["phase"] == "apply"
    assert r["mode"] == "plain" and r["change_id"] == "chg1" and r["check_only"] is False
    assert e.ct_begin_calls == [("apply_patch", ["a.py"])]
    assert e.ct_end_calls == [("tok", True)]
    assert e.fc_rec_calls == [(["a.py"], {"chk": 1})]
    assert "--check" not in e.run_calls[1][0]


def test_apply_success_unidiff_zero_with_conflict(tmp_path):
    e = Env(tmp_path, runs=[(1, "", "a"), (0, "", ""), (0, "", "")], fc_warn="w")
    r = e.call({"repo": e.repo, "patch": PATCH})
    assert r["mode"] == "unidiff-zero" and r["file_conflict"] == "w"
    assert e.run_calls[2][0][4:6] == ["--unidiff-zero", "--recount"]


def test_apply_fails_after_check(tmp_path):
    e = Env(tmp_path, runs=[(0, "", ""), (1, "out", "err")])
    r = e.call({"repo": e.repo, "patch": PATCH})
    assert r["ok"] is False and r["applied"] is False and r["rc"] == 1
    assert r["stderr"] == "err\nout"
    assert e.ct_end_calls == [("tok", False)]
    assert e.fc_rec_calls == []


def test_check_fail_falls_back_to_repair_success(tmp_path):
    e = Env(tmp_path, runs=[(1, "", "e1"), (1, "", "e2")])
    r = e.call({"repo": e.repo, "patch": PATCH})
    assert r["ok"] and r["fallback_from"] == "git apply"
    assert "git apply --check pao: e1" in r["git_apply_err"]
    assert "unidiff-zero fallback: e2" in r["git_apply_err"]
    assert e.repair_calls == [(PATCH, e.repo, True)]
    assert e.fc_rec_calls == [(["a.py"], {"chk": 1})]


def test_check_fail_repair_check_only_no_fc(tmp_path):
    e = Env(tmp_path, runs=[(1, "", "e"), (1, "", "e")])
    r = e.call({"repo": e.repo, "patch": PATCH, "check_only": True})
    assert r["ok"] and e.repair_calls[0][2] is False
    assert e.fc_chk_calls == [] and e.fc_rec_calls == []
    assert "unidiff-zero fallback" not in r["git_apply_err"]


def test_check_fail_repair_fails(tmp_path):
    e = Env(tmp_path, repair={"ok": False, "err": "nope", "errors": list(range(8))},
            runs=[(1, "", "e1"), (2, "", "e2")])
    r = e.call({"repo": e.repo, "patch": PATCH})
    assert r["ok"] is False and r["applied"] is False and r["phase"] == "check"
    assert r["rc"] == 2 and r["rc_plain"] == 1
    assert r["mode"] == "plain+unidiff-zero"
    assert r["repair"] == {"err": "nope", "errors": [0, 1, 2, 3, 4]}
    assert r["err"].startswith("patch does not apply")
    assert "e1" in r["stderr"] and "e2" in r["stderr"]


def test_subprocess_timeout_and_exception(tmp_path):
    e = Env(tmp_path, runs=[subprocess.TimeoutExpired("git", 60), RuntimeError("oops")],
            repair={"ok": False})
    r = e.call({"repo": e.repo, "patch": PATCH})
    assert r["ok"] is False and r["rc"] is None and r["rc_plain"] is None
    assert "timeout 60s" in r["stderr"] and "oops" in r["stderr"]
    assert r["ms"] == 60000


def test_wrapper_forwards_harness(monkeypatch):
    seen = []
    monkeypatch.setattr(g, "_nt_apply_patch_core",
                        lambda h, a: seen.append((h, a)) or {"ok": 1})
    out = g._nt_apply_patch({"patch": "x"})
    assert out == {"ok": 1}
    assert seen[0][0] is g and seen[0][1] == {"patch": "x"}


def test_wrapper_live_empty_patch(tmp_path, monkeypatch):
    monkeypatch.setattr(g, "_nt_in_roots", lambda p: p)
    r = g._nt_apply_patch({"repo": str(tmp_path), "patch": ""})
    assert r["ok"] and r["empty"] is True
