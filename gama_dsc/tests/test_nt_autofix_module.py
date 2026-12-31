"""Offline characterization tests for gama_nt_autofix.nt_autofix and harness wrapper g._nt_autofix."""
import os
import sys
import time
import types

import gama_nt_autofix as m
import gama_harness as g


class Env:
    def __init__(self, tmp_path, runs=None, tests=None, llm=None, fuzzy=None, ruff="/usr/bin/ruff"):
        self.root = str(tmp_path)
        self.bak = str(tmp_path / "bak")
        os.makedirs(self.bak, exist_ok=True)
        self.runs = list(runs or [])  # results for _nt_run calls
        self.run_calls = []
        self.tests = list(tests or [])
        self.test_calls = []
        self.llm_replies = list(llm or [])
        self.llm_calls = []
        self.fuzzy = fuzzy
        self.fuzzy_calls = []
        self.fmt_calls = []
        self.ruff = ruff
        self.allowed = {self.root}
        self.ns = types.SimpleNamespace(
            _NT_CMD_ALLOW=("python", "pytest"),
            _af_argv=self._af_argv,
            _af_ruff=lambda: self.ruff,
            _fmt_after_write=lambda p: self.fmt_calls.append(p),
            _fs_ok=lambda p: p if self._under(p) else None,
            _fuzzy_apply=self._fuzzy_apply,
            _mfe_backup_dir=lambda tag: self.bak,
            _mfe_ok=lambda p: p if self._under(p) else None,
            _nt4_first_json=self._first_json,
            _nt_in_roots=lambda p: None,
            _nt_run=self._nt_run,
            _nt_test_run=self._nt_test_run,
            llm_chat=self._llm,
            os=os, sys=sys, time=time,
        )

    def _under(self, p):
        return p if os.path.abspath(p).startswith(self.root) else None

    def _af_argv(self, cmd):
        parts = cmd.split()
        return parts if parts and parts[0] in ("python", "pytest") else None

    def _first_json(self, txt):
        import json
        try:
            return json.loads(txt)
        except Exception:
            return None

    def _nt_run(self, argv, cwd, tmo):
        self.run_calls.append((list(argv), cwd, tmo))
        if self.runs:
            return self.runs.pop(0)
        return {"ok": True, "rc": 0, "out": ""}

    def _nt_test_run(self, a):
        self.test_calls.append(a)
        if self.tests:
            return self.tests.pop(0)
        return {"ok": True, "rc": 0, "out": ""}

    def _llm(self, msgs, timeout=None):
        self.llm_calls.append((msgs, timeout))
        if self.llm_replies:
            return self.llm_replies.pop(0)
        return {"ok": False, "err": "no reply"}

    def _fuzzy_apply(self, text, old, new, all_):
        self.fuzzy_calls.append((text, old, new, all_))
        if self.fuzzy is not None:
            return self.fuzzy
        if old in text:
            return {"ok": True, "text": text.replace(old, new), "match": "exact", "score": 1.0}
        return {"ok": False, "err": "not found", "candidate": "cand"}


def reply(txt):
    return {"ok": True, "message": {"content": txt}}


def bad(out="boom", rc=1):
    return {"ok": False, "rc": rc, "out": out}


def mkfile(tmp_path, name="a.py", text="x = 1\n"):
    p = tmp_path / name
    p.write_text(text)
    return str(p)


def test_args_validation(tmp_path):
    e = Env(tmp_path)
    assert m.nt_autofix(e.ns, None) == {"ok": False, "err": "path ili repo je obavezan"}
    assert m.nt_autofix(e.ns, {"path": "  "})["ok"] is False
    r = m.nt_autofix(e.ns, {"path": str(tmp_path / "missing.py")})
    assert r["ok"] is False and r["code"] == 403 and "does not exist" in r["err"]
    r = m.nt_autofix(e.ns, {"path": "/etc/hostname_nope"})
    assert r["code"] == 403


def test_repo_key_and_disallowed_test_cmd(tmp_path):
    e = Env(tmp_path)
    r = m.nt_autofix(e.ns, {"repo": e.root, "test_cmd": "rm -rf /"})
    assert r["ok"] is False and r["code"] == 403
    assert "python|pytest" in r["err"]


def test_already_ok_pyfile_uses_py_compile_and_ruff(tmp_path):
    p = mkfile(tmp_path)
    e = Env(tmp_path)
    r = m.nt_autofix(e.ns, {"path": p, "timeout": 500, "lint": "F"})
    assert r["ok"] and r["already_ok"] and not r["fixed"]
    assert r["iters"] == 1 and r["applied"] == 0 and r["target"] == p
    assert r["final_rc"] == 0 and r["lint_rc"] == 0 and r["max_iters"] == 2
    lint, comp = e.run_calls
    assert lint[0] == ["/usr/bin/ruff", "check", "--select", "F", "--output-format", "concise", "--no-cache", p]
    assert lint[2] == 90  # min(tmo=180, 90)
    assert comp[0] == [sys.executable, "-m", "py_compile", p]
    assert comp[1] == e.root
    assert e.llm_calls == []
    assert r["evidence"][0]["phase"] == "check" and r["evidence"][0]["ok"] is True


def test_ruff_fallback_no_lint_and_missing_ruff(tmp_path):
    p = mkfile(tmp_path)
    for kw, ruff in (({"no_lint": True}, "/usr/bin/ruff"), ({}, None)):
        e = Env(tmp_path, ruff=ruff)
        r = m.nt_autofix(e.ns, dict({"path": p}, **kw))
        assert r["ok"] and r["already_ok"]
        assert len(e.run_calls) == 1  # only py_compile
        assert r["lint_rc"] == 0  # skipped placeholder rc


def test_directory_uses_nt_test_run_and_lint_on_root(tmp_path):
    e = Env(tmp_path)
    r = m.nt_autofix(e.ns, {"path": e.root, "timeout": 5})
    assert r["ok"] and r["already_ok"]
    assert e.test_calls == [{"cwd": e.root, "timeout": 10}]  # tmo clamped to min 10
    assert e.run_calls[0][0][-1] == e.root


def test_test_cmd_substitution(tmp_path):
    p = mkfile(tmp_path)
    e = Env(tmp_path)
    m.nt_autofix(e.ns, {"path": p, "test_cmd": "pytest {file} {path}", "no_lint": 1})
    assert e.run_calls[0][0] == ["pytest", p, p]


def test_bad_numeric_args_default(tmp_path):
    p = mkfile(tmp_path)
    e = Env(tmp_path)
    r = m.nt_autofix(e.ns, {"path": p, "max_iters": "x", "timeout": "y"})
    assert r["max_iters"] == 2
    assert e.run_calls[0][2] == 90 and e.run_calls[1][2] == 90
    e = Env(tmp_path)
    r = m.nt_autofix(e.ns, {"path": p, "max_iters": 99})
    assert r["max_iters"] == 3


def test_llm_fix_applies_edit_with_backup_and_fixes(tmp_path):
    p = mkfile(tmp_path, text="x = (\n")
    spec = '{"edits":[{"path":"a.py","old":"x = (","new":"x = 1"}]}'
    e = Env(tmp_path, runs=[bad("lint err"), {"ok": True, "rc": 0}, {"ok": True, "rc": 0}, {"ok": True, "rc": 0}],
            llm=[reply(spec)])
    # iter1: lint bad, compile ok -> fix; iter2: both ok
    r = m.nt_autofix(e.ns, {"path": p})
    assert r["ok"] and r["fixed"] is True and r["already_ok"] is False
    assert r["iters"] == 2 and r["applied"] == 1
    assert open(p).read() == "x = 1\n"
    assert open(os.path.join(e.bak, "a.py")).read() == "x = (\n"
    assert e.fmt_calls == [p]
    assert e.llm_calls[0][1] == 20
    prompt = e.llm_calls[0][0][0]["content"]
    assert "LINT (rc=1):\nlint err" in prompt and "TEST" not in prompt.split("GRESKE:")[1]
    ph = [x["phase"] for x in r["evidence"]]
    assert ph == ["check", "patch", "check"]
    assert r["evidence"][1]["edits"][0]["ok"] is True
    assert r["evidence"][1]["edits"][0]["match"] == "exact"


def test_test_failure_in_prompt_uses_err_fallback(tmp_path):
    p = mkfile(tmp_path)
    e = Env(tmp_path, runs=[{"ok": True, "rc": 0}, {"ok": False, "rc": 2, "err": "E!"}], llm=[{"ok": True}])
    r = m.nt_autofix(e.ns, {"path": p, "max_iters": 1})
    assert "TEST (rc=2):\nE!" in e.llm_calls[0][0][0]["content"]
    assert r["fixed"] is False and r["final_rc"] == 2


def test_llm_no_json_and_llm_error(tmp_path):
    p = mkfile(tmp_path)
    e = Env(tmp_path, runs=[bad()], llm=[reply("not json")])
    r = m.nt_autofix(e.ns, {"path": p, "no_lint": 1})
    assert r["iters"] == 1 and r["applied"] == 0
    ev = r["evidence"][-1]
    assert ev["phase"] == "llm" and ev["err"] == "model nije dao JSON edite" and ev["raw"] == "not json"

    e = Env(tmp_path, runs=[bad()], llm=[{"ok": False, "err": "down"}])
    r = m.nt_autofix(e.ns, {"path": p, "no_lint": 1})
    assert r["evidence"][-1]["err"] == "down"

    e = Env(tmp_path, runs=[bad()], llm=[reply('{"edits":[]}')])
    r = m.nt_autofix(e.ns, {"path": p, "no_lint": 1})
    assert r["evidence"][-1]["phase"] == "llm"


def test_fuzzy_failure_and_path_disallowed_stop_loop(tmp_path):
    p = mkfile(tmp_path)
    spec = ('{"edits":[{"path":"a.py","old":"zzz","new":"q"},'
            '{"path":"/outside/none.py","old":"a","new":"b"},'
            '{"path":"","old":"a","new":"b"},"junk",{"path":"a.py","old":"a"}]}')
    e = Env(tmp_path, runs=[bad(), bad(), bad()], llm=[reply(spec), reply(spec)])
    r = m.nt_autofix(e.ns, {"path": p, "no_lint": 1, "max_iters": 3})
    assert r["iters"] == 1 and r["applied"] == 0 and r["fixed"] is False
    patch = r["evidence"][-1]
    assert patch["phase"] == "patch" and patch["ok"] is False
    assert patch["edits"][0] == {"path": "a.py", "ok": False, "err": "not found", "candidate": "cand"}
    assert patch["edits"][1]["err"] == "path not allowed/does not exist"
    assert len(patch["edits"]) == 2  # empty path, junk, missing "new" skipped
    assert open(p).read() == "x = 1\n"


def test_loop_limit_when_never_fixed(tmp_path):
    p = mkfile(tmp_path, text="x = 1\n")
    spec = '{"edits":[{"path":"a.py","old":"x = 1","new":"x = 1"}]}'
    e = Env(tmp_path, runs=[bad(), bad()] * 2, llm=[reply(spec)] * 3)
    r = m.nt_autofix(e.ns, {"path": p, "no_lint": 1, "max_iters": 2})
    # no_lint: runs are compile results only
    assert r["iters"] == 2 and r["max_iters"] == 2
    assert r["applied"] == 2 and r["fixed"] is False and r["already_ok"] is False
    assert r["final_rc"] == 1
    assert [x["phase"] for x in r["evidence"]] == ["check", "patch", "check", "patch"]


def test_edit_cap_and_relative_to_root_and_fmt_error_ignored(tmp_path):
    p = mkfile(tmp_path)
    edits = ",".join('{"path":"a.py","old":"x","new":"x"}' for _ in range(7))
    e = Env(tmp_path, runs=[bad(), {"ok": True, "rc": 0}], llm=[reply('{"edits":[%s]}' % edits)])
    e.ns._fmt_after_write = lambda p: (_ for _ in ()).throw(RuntimeError("fmt"))
    r = m.nt_autofix(e.ns, {"path": p, "no_lint": 1})
    assert r["applied"] == 5 and r["fixed"] is True
    assert len(e.fuzzy_calls) == 5


def test_replace_all_flag_forwarded(tmp_path):
    p = mkfile(tmp_path)
    spec = '{"edits":[{"path":"a.py","old":"x","new":"y","replace_all":true}]}'
    e = Env(tmp_path, runs=[bad(), {"ok": True, "rc": 0}], llm=[reply(spec)])
    m.nt_autofix(e.ns, {"path": p, "no_lint": 1})
    assert e.fuzzy_calls[0][3] is True


def test_wrapper_forwards_harness_module_and_args(monkeypatch):
    seen = []

    def fake(h, a):
        seen.append((h, a))
        return {"ok": True, "sentinel": 1}

    monkeypatch.setattr(g, "_nt_autofix_core", fake)
    a = {"path": "x"}
    assert g._nt_autofix(a) == {"ok": True, "sentinel": 1}
    assert seen[0][0] is sys.modules[g.__name__] and seen[0][1] is a
    assert g._nt_autofix_core is fake


def test_wrapper_real_core_validation():
    assert g._nt_autofix({}) == {"ok": False, "err": "path ili repo je obavezan"}
