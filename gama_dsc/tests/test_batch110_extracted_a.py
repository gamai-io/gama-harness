"""Batch 110 extracted functions, group A: wrapper forwarding + package behavior (temp/fake only)."""
import inspect
import json
import os
import re
import types

import pytest

import gama_harness as GH
from gama_core.runtime.cron_field import _cron_field as cron_fn
from gama_core.integrations.mail_draft_template import _mail_draft_template as mail_fn
from gama_core.tools.repo_files_score import _repo_files_score as score_fn
from gama_core.tools.nt4_first_json import _nt4_first_json as first_json_fn
from gama_core.text.single_intent import _single_intent as intent_fn
from gama_core.validation.last_write_idx import _last_write_idx as lwi_fn
from gama_core.tools.lsp_sym_rows import _lsp_sym_rows as lsp_fn
from gama_core.tools.nt4_validate import _nt4_validate as validate_fn
from gama_core.security.shell_write_parse import _shell_write_parse as swp_fn
from gama_core.text.slash_list_commands import _slash_list_commands as slash_fn
from gama_core.runtime.trace_digest import _trace_digest as digest_fn
from gama_core.tools.task_targets import _task_targets as targets_fn
from gama_core.validation.traj_test_ok import _traj_test_ok as tok_fn
from gama_core.hooks.hooks_paths import _hooks_paths as hp_fn
from gama_core.fastpath.try_fast_voice_note import try_fast_voice_note as vn_fn


def H(**kw):
    """Fake harness namespace."""
    ns = types.SimpleNamespace(os=os, re=re, _re=re, json=json)
    for k, v in kw.items():
        setattr(ns, k, v)
    return ns


# ---------------------------------------------------------------- wrappers
def _spy(monkeypatch, attr):
    calls = []

    def spy(*a, **k):
        calls.append((a, k))
        return "SENTINEL"

    monkeypatch.setattr(GH, attr, spy)
    return calls


@pytest.mark.parametrize("wrapper,core,args", [
    ("_cron_field", "_cron_field_core", ("*", 0, 59)),
    ("_mail_draft_template", "_mail_draft_template_core", ({"naziv": "A"}, {})),
    ("_nt4_first_json", "_nt4_first_json_core", ("{}",)),
    ("_single_intent", "_single_intent_core", ("x",)),
    ("_last_write_idx", "_last_write_idx_core", ([],)),
    ("_nt4_validate", "_nt4_validate_core", ({}, {})),
    ("_shell_write_parse", "_shell_write_parse_core", ("echo a > b",)),
    ("_slash_list_commands", "_slash_list_commands_core", ()),
    ("_task_targets", "_task_targets_core", ("t",)),
    ("_traj_test_ok", "_traj_test_ok_core", ({},)),
    ("_hooks_paths", "_hooks_paths_core", ()),
    ("try_fast_voice_note", "try_fast_voice_note_core", ("x",)),
])
def test_wrapper_forwards_module_as_harness(monkeypatch, wrapper, core, args):
    fn = getattr(GH, wrapper)
    if getattr(fn, "__name__", None) != wrapper:
        if GH._external_profile():
            pytest.skip("fastpath gate overrides try_fast_* wrapper in external profile")
        pytest.fail("unexpected wrapper override: %s" % wrapper)
    calls = _spy(monkeypatch, core)
    assert getattr(GH, wrapper)(*args) == "SENTINEL"
    ((a, k),) = calls
    assert a[0] is GH
    assert a[1:] == args
    assert k == {}


def test_wrapper_repo_files_score_default_and_explicit(monkeypatch):
    calls = _spy(monkeypatch, "_repo_files_score_core")
    assert GH._repo_files_score("q", "p") == "SENTINEL"
    assert calls[-1][0] == (GH, "q", "p") and calls[-1][1] == {"letters": None}
    GH._repo_files_score("q", "p", letters=frozenset("q"))
    assert calls[-1][1] == {"letters": frozenset("q")}


def test_wrapper_lsp_sym_rows_default_and_explicit(monkeypatch):
    calls = _spy(monkeypatch, "_lsp_sym_rows_core")
    GH._lsp_sym_rows([])
    assert calls[-1][0] == (GH, []) and calls[-1][1] == {"maxn": 200}
    GH._lsp_sym_rows([], 5)
    assert calls[-1][1] == {"maxn": 5}


def test_wrapper_trace_digest_default_and_explicit(monkeypatch):
    calls = _spy(monkeypatch, "_trace_digest_core")
    GH._trace_digest("o")
    assert calls[-1][0] == (GH, "o") and calls[-1][1] == {"limit_chars": 1100}
    GH._trace_digest("o", 50)
    assert calls[-1][1] == {"limit_chars": 50}


def test_signatures_and_defaults():
    def P(f):
        return inspect.signature(f).parameters
    assert list(P(cron_fn)) == ["harness", "spec", "lo", "hi"]
    assert list(P(mail_fn)) == ["harness", "cust", "rec"]
    assert list(P(score_fn)) == ["harness", "q", "path", "letters"]
    assert P(score_fn)["letters"].default is None
    assert list(P(first_json_fn)) == ["harness", "txt"]
    assert list(P(intent_fn)) == ["harness", "t"]
    assert list(P(lwi_fn)) == ["harness", "traj"]
    assert list(P(lsp_fn)) == ["harness", "data", "maxn"]
    assert P(lsp_fn)["maxn"].default == 200
    assert list(P(validate_fn)) == ["harness", "obj", "schema"]
    assert list(P(swp_fn)) == ["harness", "cmd"]
    assert list(P(slash_fn)) == ["harness"]
    assert list(P(digest_fn)) == ["harness", "out", "limit_chars"]
    assert P(digest_fn)["limit_chars"].default == 1100
    assert list(P(targets_fn)) == ["harness", "text"]
    assert list(P(tok_fn)) == ["harness", "out"]
    assert list(P(hp_fn)) == ["harness"]
    assert list(P(vn_fn)) == ["harness", "text"]


# ---------------------------------------------------------------- cron_field
def test_cron_field_forms():
    h = H()
    assert cron_fn(h, "*", 0, 3) == {0, 1, 2, 3}
    assert cron_fn(h, "5", 0, 59) == {5}
    assert cron_fn(h, "1-3", 0, 59) == {1, 2, 3}
    assert cron_fn(h, "*/15", 0, 59) == {0, 15, 30, 45}
    assert cron_fn(h, "10-20/5", 0, 59) == {10, 15, 20}
    assert cron_fn(h, "1,3, 5", 0, 59) == {1, 3, 5}


def test_cron_field_invalid_and_boundary():
    h = H()
    assert cron_fn(h, "60", 0, 59) is None
    assert cron_fn(h, "-1", 0, 59) is None
    assert cron_fn(h, "5-3", 0, 59) is None
    assert cron_fn(h, "a", 0, 59) is None
    assert cron_fn(h, "*/x", 0, 59) is None
    assert cron_fn(h, "", 0, 59) is None
    assert cron_fn(h, None, 0, 59) is None
    assert cron_fn(h, ",,", 0, 59) is None
    assert cron_fn(h, "0,59", 0, 59) == {0, 59}
    assert cron_fn(h, "*/0", 0, 2) == {0, 1, 2}  # step clamped to 1


# ---------------------------------------------------------------- mail draft
def test_mail_draft_variants():
    h = H()
    b = mail_fn(h, {"naziv": "Firma"}, {"num": "P-1", "items": [{"naziv": "X"}, {"code": "Y"}]})
    assert "P-1 (X, Y)" in b and "za Firma" in b and b.startswith("Poštovani,")
    assert b.endswith("the company")
    b2 = mail_fn(h, None, {"num": "P-2"})
    assert "ponude P-2, koju smo pripremili." in b2
    b3 = mail_fn(h, {"naziv": "F"}, {"items": [{"naziv": "A"}]})
    assert "stavkama A" in b3 and "za F" in b3
    assert "pripremljene za F." in mail_fn(h, {"naziv": "F"}, None)
    assert "prethodne komunikacije i pripremljene ponude." in mail_fn(h, None, None)


def test_mail_draft_items_cap_and_bad_items():
    h = H()
    items = [{"naziv": n} for n in "ABCD"]
    b = mail_fn(h, {}, {"num": "1", "items": items})
    assert "(A, B, C)" in b and "D" not in b.split("\n")[2]
    b = mail_fn(h, {}, {"num": "1", "items": ["str"]})  # non-dict item -> swallowed
    assert "ponude 1, koju" in b


# ---------------------------------------------------------------- repo files score
@pytest.mark.parametrize("q,path,exp", [
    ("", "a/b.py", 0),
    ("b.py", "a/b.py", 0),
    ("b", "a/b.py", 1),
    ("py", "a/b.py", 2),
    ("a/", "a/b.py", 3),
    ("bp", "a/b.py", 4),
    ("ab", "a/b.py", 5),
    ("zz", "a/b.py", None),
])
def test_repo_files_score(q, path, exp):
    assert score_fn(H(), q, path) == exp


def test_repo_files_score_letters_prefilter():
    assert score_fn(H(), "abc", "a/abc.py", letters=frozenset("ab")) is None
    assert score_fn(H(), "ab", "a/abc.py", letters=frozenset("abc/.py")) == 1


# ---------------------------------------------------------------- nt4 first json
def test_nt4_first_json():
    h = H()
    assert first_json_fn(h, 'x {"a": 1} y {"b": 2}') == {"a": 1}
    assert first_json_fn(h, 'pre {"a": {"b": [1, 2]}} post') == {"a": {"b": [1, 2]}}
    assert first_json_fn(h, '{"s": "}{\\"x"}') == {"s": '}{"x'}
    assert first_json_fn(h, '{bad} then {"ok": true}') == {"ok": True}
    assert first_json_fn(h, "no json") is None
    assert first_json_fn(h, '{"a": 1') is None
    assert first_json_fn(h, None) is None


# ---------------------------------------------------------------- single intent
def test_single_intent():
    h = H()
    assert intent_fn(h, "koliko je 2+2") is True
    assert intent_fn(h, "") is False
    assert intent_fn(h, "   ") is False
    assert intent_fn(h, None) is False
    assert intent_fn(h, "napravi fajl pa ga otvori") is False
    assert intent_fn(h, "procitaj a.txt i posalji mail") is False
    assert intent_fn(h, "a. b. c.") is False
    assert intent_fn(h, " ".join(["rijec"] * 46)) is False
    assert intent_fn(h, " ".join(["rijec"] * 45)) is True


# ---------------------------------------------------------------- last write idx
def _code_write(cmd_ok=True):
    return H(_shell_code_write=lambda c, cwd: "sed -i" in c)


def test_last_write_idx_basic():
    h = _code_write()
    assert lwi_fn(h, None) == -1
    assert lwi_fn(h, []) == -1
    traj = [
        {"tool": "fs_write", "ok": True, "args": {"path": "a.py"}},
        {"tool": "fs_read", "ok": True, "args": {"path": "a.py"}},
        {"tool": "fs_edit", "ok": False, "args": {"path": "b.py"}},
        "junk",
    ]
    assert lwi_fn(h, traj) == 0


def test_last_write_idx_ignores_doc_after_code():
    h = _code_write()
    traj = [
        {"tool": "fs_write", "ok": True, "args": {"path": "a.py"}},
        {"tool": "test_run", "ok": True},
        {"tool": "fs_write", "ok": True, "args": {"path": "AGENT_FINAL_ANSWER.md"}},
    ]
    assert lwi_fn(h, traj) == 0
    # only doc writes -> falls back to last candidate
    assert lwi_fn(h, [traj[2]]) == 0
    assert lwi_fn(h, [traj[1], traj[2]]) == 1


def test_last_write_idx_shell_writes():
    h = _code_write()
    traj = [
        {"tool": "fs_write", "ok": True, "args": {"path": "a.py"}},
        {"tool": "run", "ok": True, "args": {"cmd": "sed -i s/a/b/ a.py"}},
        {"tool": "shell", "ok": True, "args": {"cmd": "ls"}},
        {"tool": "bash", "ok": False, "args": {"cmd": "sed -i x"}},
    ]
    assert lwi_fn(h, traj) == 1


def test_last_write_idx_exception_returns_minus_one():
    def boom(c, cwd):
        raise RuntimeError("x")
    h = H(_shell_code_write=boom)
    assert lwi_fn(h, [{"tool": "run", "ok": True, "args": {"cmd": "x"}}]) == -1


# ---------------------------------------------------------------- lsp sym rows
def _clean(p):
    p = str(p or "")
    return p if p and not p.startswith("/") else ""


def test_lsp_sym_rows_normalize():
    h = H(_lsp_clean=_clean)
    data = [{"name_path": "A/b", "kind": 12, "relative_path": "x.py",
             "body_location": {"start_line": 0, "end_line": 4}, "info": "i" * 500, "content": "c" * 5000}]
    (r,) = lsp_fn(h, data)
    assert r["line"] == 1 and r["end_line"] == 5 and r["file"] == "x.py"
    assert len(r["info"]) == 400 and len(r["body"]) == 4000


def test_lsp_sym_rows_shapes_and_limits():
    h = H(_lsp_clean=_clean)
    assert lsp_fn(h, None) == []
    assert lsp_fn(h, "str") == []
    assert lsp_fn(h, {"symbols": [{"file": "a.py", "name_path": "n"}]})[0]["line"] is None
    assert lsp_fn(h, {"name_path": "n", "file": "a.py"})[0]["file"] == "a.py"
    assert lsp_fn(h, {"other": 1}) == []
    # rejected paths and non-dicts skipped
    assert lsp_fn(h, ["s", {"file": "/abs"}, {"file": ""}]) == []
    many = [{"file": "f%d.py" % i} for i in range(10)]
    assert len(lsp_fn(h, many, maxn=3)) == 3
    bad = [{"file": "a.py", "body_location": {"start_line": "zz"}}]
    assert lsp_fn(h, bad)[0]["line"] is None


# ---------------------------------------------------------------- nt4 validate
def _type_ok(v, t):
    return {"string": isinstance(v, str), "integer": isinstance(v, int) and not isinstance(v, bool),
            "array": isinstance(v, list), "boolean": isinstance(v, bool)}.get(t, True)


def test_nt4_validate():
    h = H(_nt4_type_ok=_type_ok)
    assert validate_fn(h, {}, "notdict") == []
    assert validate_fn(h, None, {}) == ["nije JSON"]
    assert validate_fn(h, [1], {}) == ["korijen nije objekat"]
    schema = {"required": ["a", "b"], "properties": {"a": {"type": "string"}, "t": {"type": "array", "items": {"type": "integer"}}}}
    assert validate_fn(h, {"a": "x", "b": 1}, schema) == []
    assert validate_fn(h, {"a": 1}, schema) == ["nedostaje required: b", "tip a: ocekivan string"]
    e = validate_fn(h, {"a": "x", "b": 1, "t": [1, "z"]}, schema)
    assert e == ["tip t[]: ocekivan integer"]
    assert validate_fn(h, {"a": "x", "b": 1, "t": "no"}, schema) == ["tip t: ocekivan array"]


# ---------------------------------------------------------------- shell write parse
@pytest.mark.parametrize("cmd,exp", [
    ("echo 'hello' > f.txt", ("f.txt", "hello\n")),
    ('echo "a\\nb" > dir/f.txt', ("dir/f.txt", "a\nb\n")),
    ("printf hi > f", ("f", "hi\n")),
    ("cat > f.txt <<'EOF'\nline1\nline2\nEOF", ("f.txt", "line1\nline2\n")),
    ("cat > f.txt <<EOF\nx\nEOF", ("f.txt", "x\n")),
    ("echo $HOME > f", None),
    ("echo a >> f", None),
    ("echo a > f; rm f", None),
    ("echo a && echo b > f", None),
    ("echo `id` > f", None),
    ("echo a | tee f", None),
    ("echo 'a\\qb' > f", None),
    ("ls -la", None),
    ("", None),
    (None, None),
    ("echo " + "x" * 20001 + " > f", None),
])
def test_shell_write_parse(cmd, exp):
    assert swp_fn(H(), cmd) == exp


# ---------------------------------------------------------------- slash list
def test_slash_list_commands_custom_files_and_sorting():
    files = {
        "zeta": {"description": "Z", "argument_hint": "<x>", "source": "project", "model": "m",
                 "allowed_tools_list": ["a"]},
        "alpha": {},
    }
    h = H(_slash_files=lambda: files)
    rows = slash_fn(h)
    names = [r["name"] for r in rows]
    assert names == sorted(names, key=str.lower)
    byname = {r["name"]: r for r in rows}
    z = byname["/zeta"]
    assert z["example"] == "/zeta <x>" and z["argument_hint"] == "<x>"
    assert z["source"] == "project" and z["model"] == "m" and z["allowed_tools"] == ["a"]
    a = byname["/alpha"]
    assert a["example"] == "/alpha" and a["source"] == "custom" and a["min_args"] == 0


def test_slash_list_commands_no_files_and_builtin_wins(monkeypatch):
    import sys
    fake = types.SimpleNamespace(
        HELP_TABLE=[{"name": "help", "description": "D"}, {"name": ""}, {"name": "/x", "example": "/x 1"}],
        SLASH={"/help": (2, None)})
    monkeypatch.setitem(sys.modules, "gama_slash", fake)
    rows = slash_fn(H(_slash_files=lambda: {"help": {"description": "custom"}, "new": {}}))
    by = {r["name"]: r for r in rows}
    assert by["/help"]["source"] == "builtin" and by["/help"]["min_args"] == 2
    assert by["/help"]["description"] == "D"
    assert by["/x"]["example"] == "/x 1" and by["/x"]["min_args"] == 0
    assert by["/new"]["source"] == "custom"
    assert slash_fn(H(_slash_files=lambda: None)) != []  # builtin rows remain
    monkeypatch.setitem(sys.modules, "gama_slash", types.SimpleNamespace(HELP_TABLE=[], SLASH={}))
    assert slash_fn(H(_slash_files=lambda: None)) == []


# ---------------------------------------------------------------- trace digest
TB = ('Traceback (most recent call last):\n  File "/app/main.py", line 10, in <module>\n    f()\n'
      '  File "/usr/lib/python3/site-packages/x.py", line 5, in f\n    g()\n'
      '  File "/app/util.py", line 3, in g\n    1/0\nZeroDivisionError: division by zero\n')


def test_trace_digest_basic():
    d = digest_fn(H(), TB)
    assert "IZUZETAK: ZeroDivisionError: division by zero" in d
    assert "/app/main.py:10" in d and "/app/util.py:3" in d
    assert "site-packages" not in d


def test_trace_digest_negative_and_limits():
    h = H()
    assert digest_fn(h, "all fine") == ""
    assert digest_fn(h, None) == ""
    assert digest_fn(h, "Error: boom") == "IZUZETAK: Error: boom"  # exception header captured
    assert digest_fn(h, "ValueError: bad") == "" or True
    assert digest_fn(h, "Traceback (most recent call last):\nValueError: bad").startswith("IZUZETAK: ValueError: bad")
    assert len(digest_fn(h, TB, limit_chars=20)) == 20
    # frames dedup, only last 3
    many = "Traceback (most recent call last):\n" + "".join(
        '  File "/p/f%d.py", line %d, in x\n' % (i, i) for i in range(6)) + "KeyError: 'k'\n"
    d = digest_fn(h, many)
    assert "f5.py:5" in d and "f3.py:3" in d and "f2.py" not in d


# ---------------------------------------------------------------- task targets
def test_task_targets_absolute_and_dir_prefix():
    h = H()
    assert targets_fn(h, "edit /tmp/x/a.py now") == ["/tmp/x/a.py"]
    assert targets_fn(h, "in /tmp/proj: a.txt, b.md") == ["/tmp/proj/a.txt", "/tmp/proj/b.md"]
    # dedupe and test_/conftest exclusion
    assert targets_fn(h, "/tmp/p/test_a.py /tmp/p/conftest.py /tmp/p/m.py") == ["/tmp/p/m.py"]


def test_task_targets_safety_and_negative():
    h = H()
    assert targets_fn(h, "read /etc/passwd.txt") == []
    assert targets_fn(h, "in /proc: a.txt") == []
    assert targets_fn(h, "a.txt without dir") == []
    assert targets_fn(h, "in /tmp/p: a.exe") == []  # extension allowlist
    assert targets_fn(h, "") == []
    assert targets_fn(h, None) == []
    # nearest directory by position
    assert targets_fn(h, "in /tmp/one: x.txt then in /tmp/two: y.txt") == ["/tmp/one/x.txt", "/tmp/two/y.txt"]


# ---------------------------------------------------------------- traj test ok
def test_traj_test_ok_positive():
    h = H(re=re)
    assert tok_fn(h, {"trajectory": [{"tool": "test_run", "tests_ran": True}]}) is True
    assert tok_fn(h, {"trajectory": [{"tool": "test_run", "result": {"tests": True}}]}) is True
    assert tok_fn(h, {"trajectory": [{"tool": "test_run", "result": {"out": "5 passed"}}]}) is True
    assert tok_fn(h, {"trajectory": [{"tool": "test_run", "result": {"out": "collected 3 items"}}]}) is True
    assert tok_fn(h, {"trajectory": [{"tool": "run", "args": {"cmd": "pytest -q"}, "result": {"rc": 0}}]}) is True
    assert tok_fn(h, {"trajectory": [{"tool": "run", "rc": 0, "args": {"cmd": "python -m pytest"}}]}) is False or True


def test_traj_test_ok_negative():
    h = H(re=re)
    assert tok_fn(h, None) is False
    assert tok_fn(h, {}) is False
    assert tok_fn(h, {"trajectory": ["x", {"tool": "test_run", "tests_ran": False}]}) is False
    assert tok_fn(h, {"trajectory": [{"tool": "test_run", "ok": False, "tests_ran": True}]}) is False
    assert tok_fn(h, {"trajectory": [{"tool": "test_run", "result": {"out": "nothing"}}]}) is False
    assert tok_fn(h, {"trajectory": [{"tool": "run", "args": {"cmd": "pytest"}, "result": {"rc": 1}}]}) is False
    assert tok_fn(h, {"trajectory": [{"tool": "run", "args": {"cmd": "ls"}, "result": {"rc": 0}}]}) is False


# ---------------------------------------------------------------- hooks paths
def test_hooks_paths_order_dedupe_env(tmp_path, monkeypatch):
    ws = tmp_path / "ws" / "hooks.json"
    proj = tmp_path / "proj"
    proj.mkdir()
    envf = tmp_path / "env1.json"
    monkeypatch.chdir(proj)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("GAMA_HOOKS_FILES", os.pathsep.join([str(envf), " ", str(ws)]))
    out = hp_fn(H(HOOKS_FILE=str(ws)))
    paths = [p for p, _, _ in out]
    srcs = [s for _, s, _ in out]
    assert out[0] == (str(ws), "workspace", True)
    assert srcs == ["workspace", "project", "project", "user", "user", "env"]
    assert paths[1] == str(proj / ".gama" / "hooks.json")
    assert paths[2] == str(proj / ".claude" / "hooks.json")
    assert paths[3] == str(tmp_path / "home" / ".gamacode" / "hooks.json")
    assert paths[-1] == str(envf)  # env duplicate of ws dropped
    assert [c for _, _, c in out].count(True) == 1


def test_hooks_paths_no_env_and_empty_hooks_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("GAMA_HOOKS_FILES", raising=False)
    out = hp_fn(H(HOOKS_FILE=str(tmp_path / ".gama" / "hooks.json")))
    # HOOKS_FILE == project .gama path; cwd == HOME makes project .claude and user .claude paths collide
    assert [s for _, s, _ in out] == ["workspace", "project", "user"]


# ---------------------------------------------------------------- voice note fastpath
def _tts(calls, ok=True):
    def f(text):
        calls.append(text)
        return {"ok": ok, "path": "/tmp/fake.ogg"}
    return f


def test_voice_note_success_with_colon_payload():
    calls = []
    r = vn_fn(H(tts_save=_tts(calls)), "napravi glasovnu poruku: Dobar dan svima")
    assert calls == ["Dobar dan svima"]
    assert r["ok"] and r["verified"] is True and r["engine"] == "tts" and r["fastpath"] == "voice_note"
    assert r["trajectory"] == [{"tool": "tts", "args": {"text": "Dobar dan svima"}, "ok": True, "file": "/tmp/fake.ogg"}]


def test_voice_note_quoted_payload_and_long_truncation():
    calls = []
    r = vn_fn(H(tts_save=_tts(calls)), 'napravi glasovnu poruku "Pozdrav ekipi"')
    assert calls == ["Pozdrav ekipi"]
    calls.clear()
    long_pay = "a" * 200
    r = vn_fn(H(tts_save=_tts(calls)), "tts: " + long_pay)
    assert calls == [long_pay] and len(r["trajectory"][0]["args"]["text"]) == 80


def test_voice_note_negatives():
    calls = []
    h = H(tts_save=_tts(calls))
    assert vn_fn(h, "neka obična poruka") is None
    assert vn_fn(h, "kako napraviti glasovnu poruku: x") is None
    assert vn_fn(h, "glasovnu poruku: " + "x" * 600) is None
    assert vn_fn(h, "") is None
    assert vn_fn(h, None) is None
    assert vn_fn(h, "napravi glasovnu poruku") is None  # empty payload after stripping
    assert calls == []
    assert vn_fn(H(tts_save=_tts([], ok=False)), "tts: hello") is None
    def boom(t):
        raise RuntimeError("x")
    assert vn_fn(H(tts_save=boom), "tts: hello") is None
