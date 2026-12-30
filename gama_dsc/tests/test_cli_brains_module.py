"""Offline characterization tests for gama_cli_brains and the gama_harness CLI-brain wrappers."""
import json
import os
import subprocess
import threading
import time
from types import SimpleNamespace

import pytest

import gama_cli_brains as cb
import gama_harness as g


class Run:
    """Recorder replacing subprocess.run; `results` is a list of CompletedProcess-likes or exceptions."""

    def __init__(self, results=None):
        self.results = list(results or [])
        self.calls = []

    def __call__(self, argv, **kw):
        self.calls.append((argv, kw))
        r = self.results.pop(0) if self.results else _cp()
        if isinstance(r, BaseException):
            raise r
        return r


def _cp(out="", err="", rc=0):
    return SimpleNamespace(stdout=out, stderr=err, returncode=rc)


@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path / "home"
    h.mkdir()
    monkeypatch.setenv("HOME", str(h))
    monkeypatch.chdir(tmp_path)
    for k in ("GAMA_CODEX_TMO", "GAMA_CODEX_DIR", "SISTER_DIR", "GAMA_CODEX_HOME", "GAMA_CODEX_MODEL",
              "GAMA_CODEX_SANDBOX", "GAMA_OH_DIR", "GAMA_AGY_MODEL"):
        monkeypatch.delenv(k, raising=False)
    return h


@pytest.fixture
def fh(tmp_path, home):
    data = tmp_path / "data"
    data.mkdir()
    logs, emitted, tools = [], [], []
    return SimpleNamespace(
        DATA_DIR=str(data), os=os, json=json, threading=threading, time=time,
        log=lambda *a, **k: logs.append(a), _re=__import__("re"),
        _cwd_effective=lambda: "/eff/cwd",
        emit_gama=lambda *a, **k: emitted.append(a),
        exec_tool=lambda *a, **k: tools.append(a),
        _logs=logs, _emitted=emitted, _tools=tools,
    )


@pytest.fixture
def run(monkeypatch):
    r = Run()
    monkeypatch.setattr(subprocess, "run", r)
    return r


def _providers(fh, items, enc="utf-8"):
    with open(os.path.join(fh.DATA_DIR, "providers.json"), "w", encoding=enc) as f:
        json.dump(items, f)


# ------------------------------------------------------------------ (1) tool_dsh
def test_dsh_basic(fh, run, home):
    _providers(fh, [{"name": "deepseek", "key": "K1"}])
    run.results = [_cp("  hello \n", "e" * 500)]
    r = cb.tool_dsh(fh, "x" * 7000, timeout=7)
    assert r == {"ok": True, "engine": "dsh", "out": "hello", "err": "e" * 300}
    argv, kw = run.calls[0]
    assert argv[:2] == ["dsh", "headless"] and len(argv[2]) == 6000
    assert kw["cwd"] == str(home) and kw["stdin"] == subprocess.DEVNULL
    assert kw["timeout"] == 7 and kw["env"]["DEEPSEEK_API_KEY"] == "K1"
    assert kw["capture_output"] and kw["text"]


def test_dsh_no_providers_file(fh, run, monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    run.results = [_cp("ok")]
    assert cb.tool_dsh(fh, "p")["ok"] is True
    assert "DEEPSEEK_API_KEY" not in run.calls[0][1]["env"]


def test_dsh_out_tail_and_empty(fh, run):
    run.results = [_cp("a" * 9000 + "END")]
    r = cb.tool_dsh(fh, "p")
    assert len(r["out"]) == 8000 and r["out"].endswith("END")
    run.results = [_cp("   \n", "boom")]
    r = cb.tool_dsh(fh, "p")
    assert r["ok"] is False and r["out"] == "" and r["err"] == "boom"


def test_dsh_exception(fh, run):
    run.results = [RuntimeError("x" * 500)]
    r = cb.tool_dsh(fh, "p")
    assert r == {"ok": False, "err": "dsh: " + "x" * 200}


# ------------------------------------------------------------------ (2) cli_sister
def test_sister_unknown(fh, run):
    assert cb.cli_sister(fh, "nope", "p") == {"ok": False, "err": "unknown cli brain: nope"}
    assert run.calls == []


def test_sister_kilo_timeout_capped(fh, run):
    run.results = [_cp("o")]
    cb.cli_sister(fh, "kilo", "p", timeout=900)
    assert run.calls[0][1]["timeout"] == 60
    assert run.calls[0][0] == ["kilo", "run", "--model", "deepseek/deepseek-flash", "p"]
    run.results = [_cp("o")]
    cb.cli_sister(fh, "kilo", "p", timeout=10)
    assert run.calls[1][1]["timeout"] == 10


def test_sister_crush_clean_env(fh, run, monkeypatch):
    monkeypatch.setenv("SECRET_X", "1")
    monkeypatch.setenv("LANG", "C")
    run.results = [_cp("o")]
    cb.cli_sister(fh, "crush", "p")
    env = run.calls[0][1]["env"]
    assert set(env) <= {"HOME", "PATH", "LANG", "TERM"} and "SECRET_X" not in env
    assert run.calls[0][0] == ["crush", "run", "--quiet", "p"]


@pytest.mark.parametrize("name", ["qwen", "kilo", "goose", "pi"])
def test_sister_deepseek_injection(fh, run, name):
    _providers(fh, [{"name": "deepseek", "key": "DK"}], enc="utf-8-sig")
    run.results = [_cp("o")]
    cb.cli_sister(fh, name, "p")
    env = run.calls[0][1]["env"]
    assert env["OPENAI_API_KEY"] == "DK" and env["DEEPSEEK_API_KEY"] == "DK"
    assert env["OPENAI_BASE_URL"] == "https://api.deepseek.com/v1"
    if name == "goose":
        assert env["GOOSE_PROVIDER"] == "openai" and env["GOOSE_MODEL"] == "deepseek-flash"
        assert env["OPENAI_HOST"] == "https://api.deepseek.com"
    else:
        assert "GOOSE_PROVIDER" not in env or env["GOOSE_PROVIDER"] != "openai" or name == "goose"


def test_sister_no_injection_without_key(fh, run, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    _providers(fh, [{"name": "deepseek"}])
    run.results = [_cp("o")]
    cb.cli_sister(fh, "qwen", "p")
    assert "OPENAI_API_KEY" not in run.calls[0][1]["env"]


def test_sister_gemini(fh, run):
    _providers(fh, [{"name": "gemini", "key": "GK"}])
    run.results = [_cp("o")]
    cb.cli_sister(fh, "gemini", "p")
    argv, kw = run.calls[0]
    assert argv == ["gemini", "-m", "gemini-3.8-flash", "-p", "p"]
    assert kw["env"]["GEMINI_API_KEY"] == "GK" and kw["env"]["GEMINI_CLI_TRUST_WORKSPACE"] == "true"


def test_sister_antigravity(fh, run, monkeypatch):
    monkeypatch.setenv("GAMA_AGY_MODEL", "mdl")
    run.results = [_cp(" r \n", "e")]
    r = cb.cli_sister(fh, "antigravity", "p", timeout=30)
    assert r == {"ok": True, "engine": "antigravity", "out": "r", "err": "e"}
    argv, kw = run.calls[0]
    assert argv == ["agy", "-p", "p", "--mode", "plan", "--no-server", "--disable-slash-commands",
                    "--print-timeout", "25s", "--model", "mdl"]
    assert kw["cwd"] == "/tmp" and kw["timeout"] == 30 and kw["stdin"] == subprocess.DEVNULL
    run.results = [RuntimeError("bad")]
    assert cb.cli_sister(fh, "antigravity", "p") == {"ok": False, "engine": "antigravity", "err": "antigravity: bad"}


def test_sister_antigravity_timeout_bounds(fh, run):
    run.results = [_cp("o")]
    cb.cli_sister(fh, "antigravity", "p", timeout=5)
    argv, kw = run.calls[0]
    assert "10s" in argv and kw["timeout"] == 15
    assert argv[argv.index("--model") + 1] == "gemini-4-hydrogen-low"


@pytest.mark.parametrize("name", ["vertex-gen", "gemini-vertex"])
def test_sister_vertex_alias(fh, run, name):
    run.results = [_cp("o")]
    cb.cli_sister(fh, name, "p")
    assert run.calls[0][0] == ["vertex-gen", "p"]


def test_sister_pi_stdin(fh, run):
    run.results = [_cp("o")]
    cb.cli_sister(fh, "pi", "z" * 7000)
    argv, kw = run.calls[0]
    assert argv == ["pi", "-p", "--no-context-files", "--no-skills", "--no-prompt-templates"]
    assert kw["input"] == "z" * 6000 and kw["stdin"] is None


def test_sister_non_stdin_devnull_and_cwd(fh, run):
    run.results = [_cp("o")]
    cb.cli_sister(fh, "qwen", "p")
    kw = run.calls[0][1]
    assert kw["input"] is None and kw["stdin"] == subprocess.DEVNULL and kw["cwd"] == "/eff/cwd"


def test_sister_cwd_failure_falls_back_home(fh, run, home):
    def boom():
        raise RuntimeError
    fh._cwd_effective = boom
    run.results = [_cp("o")]
    cb.cli_sister(fh, "qwen", "p")
    assert run.calls[0][1]["cwd"] == str(home)
    fh._cwd_effective = lambda: ""
    run.results = [_cp("o")]
    cb.cli_sister(fh, "qwen", "p")
    assert run.calls[1][1]["cwd"] == str(home)


def test_sister_prompt_truncation(fh, run):
    run.results = [_cp("o")]
    cb.cli_sister(fh, "crush", "q" * 9000)
    assert len(run.calls[0][0][-1]) == 6000


def test_sister_rc_nonzero(fh, run):
    run.results = [_cp("out", "er", rc=3)]
    r = cb.cli_sister(fh, "crush", "p")
    assert r == {"ok": False, "rc": 3, "engine": "crush", "out": "out", "err": "er"}
    run.results = [_cp("out", "", rc=0)]
    assert cb.cli_sister(fh, "crush", "p")["ok"] is True


def test_sister_grok_json(fh, run):
    run.results = [_cp(json.dumps({"text": " hi "}))]
    assert cb.cli_sister(fh, "grok", "p")["out"] == "hi"
    run.results = [_cp(json.dumps({"other": 1}))]
    assert cb.cli_sister(fh, "grok", "p")["out"] == '{"other": 1}'
    run.results = [_cp("not json")]
    assert cb.cli_sister(fh, "grok", "p")["out"] == "not json"
    assert run.calls[0][0][:4] == ["grok", "--output-format", "json", "--yolo"]


def test_sister_exception_and_tail(fh, run):
    run.results = [subprocess.TimeoutExpired("x", 1)]
    r = cb.cli_sister(fh, "crush", "p")
    assert r["ok"] is False and r["err"].startswith("crush: ")
    run.results = [_cp("a" * 9000 + "END")]
    r = cb.cli_sister(fh, "crush", "p")
    assert len(r["out"]) == 8000 and r["out"].endswith("END")


# ------------------------------------------------------------------ (3) tool_codex
def _jl(*objs):
    return "\n".join(json.dumps(o) for o in objs)


def test_codex_empty_prompt(fh, run):
    assert cb.tool_codex(fh, "  ") == {"ok": False, "err": "empty prompt"}
    assert cb.tool_codex(fh, None)["err"] == "empty prompt"
    assert run.calls == []


def test_codex_timeout_clamp(fh, run, monkeypatch):
    run.results = [_cp("x")] * 5
    cb.tool_codex(fh, "p", timeout=1)
    assert run.calls[-1][1]["timeout"] == 5
    cb.tool_codex(fh, "p", timeout=1000)
    assert run.calls[-1][1]["timeout"] == 150
    monkeypatch.setenv("GAMA_CODEX_TMO", "40")
    cb.tool_codex(fh, "p", timeout=1000)
    assert run.calls[-1][1]["timeout"] == 40
    cb.tool_codex(fh, "p", timeout=None)
    assert run.calls[-1][1]["timeout"] == 40
    monkeypatch.setenv("GAMA_CODEX_TMO", "abc")
    cb.tool_codex(fh, "p", timeout=100)
    assert run.calls[-1][1]["timeout"] == 55


def test_codex_dir_env_fallback(fh, run, monkeypatch, tmp_path):
    run.results = [_cp("x")] * 4
    cb.tool_codex(fh, "p")
    assert run.calls[-1][1]["cwd"] == "workspace/codex_work"
    assert os.path.isdir(tmp_path / "workspace" / "codex_work")
    monkeypatch.setenv("SISTER_DIR", str(tmp_path / "sd"))
    cb.tool_codex(fh, "p")
    assert run.calls[-1][1]["cwd"] == str(tmp_path / "sd")
    monkeypatch.setenv("GAMA_CODEX_DIR", str(tmp_path / "cd"))
    cb.tool_codex(fh, "p")
    assert run.calls[-1][1]["cwd"] == str(tmp_path / "cd")
    cb.tool_codex(fh, "p", dir=str(tmp_path / "arg"))
    assert run.calls[-1][1]["cwd"] == str(tmp_path / "arg")


def test_codex_makedirs_failure_uses_tilde(fh, run, monkeypatch):
    real = os.makedirs

    def mk(path, *a, **k):
        if "badwd" in str(path):
            raise OSError("no")
        return real(path, *a, **k)
    monkeypatch.setattr(os, "makedirs", mk)
    run.results = [_cp("x")]
    cb.tool_codex(fh, "p", dir="/badwd")
    argv, kw = run.calls[0]
    assert kw["cwd"] == "~" and argv[argv.index("-C") + 1] == "~"


def test_codex_argv_and_env(fh, run, monkeypatch, tmp_path):
    monkeypatch.setenv("GAMA_CODEX_HOME", str(tmp_path / "chome"))
    monkeypatch.setenv("GAMA_CODEX_MODEL", "mm")
    monkeypatch.setenv("GAMA_CODEX_SANDBOX", "read-only")
    run.results = [_cp("x")]
    cb.tool_codex(fh, "prompt", dir=str(tmp_path / "w"))
    argv, kw = run.calls[0]
    assert argv == ["codex", "exec", "--json", "--skip-git-repo-check", "--ephemeral",
                    "--ignore-user-config", "--ignore-rules", "-C", str(tmp_path / "w"), "-s", "read-only",
                    "-m", "mm", "-c", 'model_provider="openai"', "-"]
    assert kw["input"] == "prompt" and kw["stdin"] is None
    assert kw["env"]["CODEX_HOME"] == str(tmp_path / "chome")
    assert os.path.isdir(tmp_path / "chome")


def test_codex_default_model_sandbox(fh, run):
    run.results = [_cp("x")]
    cb.tool_codex(fh, "p")
    argv = run.calls[0][0]
    assert argv[argv.index("-m") + 1] == "gpt-5.6-luna"
    assert argv[argv.index("-s") + 1] == "danger-full-access"


def test_codex_auth_copy_0600(fh, run, home, monkeypatch, tmp_path):
    (home / ".codex").mkdir()
    (home / ".codex" / "auth.json").write_bytes(b'{"t":1}')
    ch = tmp_path / "chome"
    monkeypatch.setenv("GAMA_CODEX_HOME", str(ch))
    run.results = [_cp("x")]
    cb.tool_codex(fh, "p")
    dst = ch / "auth.json"
    assert dst.read_bytes() == b'{"t":1}'
    assert (dst.stat().st_mode & 0o777) == 0o600


def test_codex_auth_refresh_synced_back(fh, run, home, monkeypatch, tmp_path):
    (home / ".codex").mkdir()
    main = home / ".codex" / "auth.json"
    main.write_bytes(b"old")
    ch = tmp_path / "chome"
    monkeypatch.setenv("GAMA_CODEX_HOME", str(ch))

    def runner(argv, **kw):
        (ch / "auth.json").write_bytes(b"new")
        return _cp("x")
    monkeypatch.setattr(subprocess, "run", runner)
    cb.tool_codex(fh, "p")
    assert main.read_bytes() == b"new"
    assert (home / ".codex" / "auth.json.bak_sister_sync").read_bytes() == b"old"
    assert (main.stat().st_mode & 0o777) == 0o600


def test_codex_no_auth_file(fh, run, monkeypatch, tmp_path):
    ch = tmp_path / "chome"
    monkeypatch.setenv("GAMA_CODEX_HOME", str(ch))
    run.results = [_cp("x")]
    r = cb.tool_codex(fh, "p")
    assert r["ok"] is True and not (ch / "auth.json").exists()


def test_codex_json_last_message(fh, run):
    out = _jl({"item": {"text": "first"}}, "junk", {"msg": {"text": "second"}},
              {"text": "third"}, {"message": {"content": "fourth"}}, {"type": "empty"}, [1])
    run.results = [_cp("not json line\n" + out, "se")]
    r = cb.tool_codex(fh, "p")
    assert r == {"ok": True, "rc": 0, "engine": "codex", "out": "fourth", "via": "codex-exec-json", "err": "se"}


def test_codex_json_msg_overrides_item(fh, run):
    run.results = [_cp(_jl({"item": {"text": "i"}, "msg": {"text": "m"}}))]
    assert cb.tool_codex(fh, "p")["out"] == "m"


def test_codex_plain_fallback_ansi_strip(fh, run):
    run.results = [_cp("\x1b[31mred\x1b[0m text\n")]
    r = cb.tool_codex(fh, "p")
    assert r["out"] == "red text" and r["via"] == "codex-exec" and r["ok"] is True
    run.results = [_cp("")]
    assert cb.tool_codex(fh, "p")["ok"] is False


@pytest.mark.parametrize("txt", ["HTTP 429", "Too Many Requests", "rate limit hit"])
def test_codex_rate_limited(fh, run, txt):
    run.results = [_cp("", txt)]
    r = cb.tool_codex(fh, "p")
    assert r["ok"] is False and r["err"] == "codex_rate_limited: " + txt and r["out"] == ""


@pytest.mark.parametrize("txt", ["Code mode is unavailable", "401 Unauthorized", "missing bearer", "not logged in",
                                 "remote end closed connection", "stream disconnected", "connection reset",
                                 "error sending request", "connection closed"])
def test_codex_unavailable(fh, run, txt):
    run.results = [_cp(txt, "")]
    r = cb.tool_codex(fh, "p")
    assert r["err"].startswith("codex_unavailable: ") and r["ok"] is False


def test_codex_nonzero_rc(fh, run):
    run.results = [_cp("o", "bad thing", rc=2)]
    r = cb.tool_codex(fh, "p")
    assert r == {"ok": False, "rc": 2, "engine": "codex", "out": "", "err": "codex_exit_2: bad thing"}
    run.results = [_cp("o", "", rc=2)]
    assert cb.tool_codex(fh, "p")["err"] == "codex_exit_2: o"


def test_codex_timeout_expired(fh, run):
    run.results = [subprocess.TimeoutExpired("codex", 5)]
    r = cb.tool_codex(fh, "p", timeout=20)
    assert r == {"ok": False, "engine": "codex", "out": "", "err": "codex_timeout_20s"}
    assert len(run.calls) == 1


def test_codex_exception_with_timeout_text(fh, run):
    run.results = [RuntimeError("read Timed out")]
    r = cb.tool_codex(fh, "p", timeout=20)
    assert r["err"] == "codex_timeout_20s" and len(run.calls) == 1


def test_codex_generic_exception_fallback(fh, run):
    run.results = [OSError("nope"), _cp(" fb \n", "se")]
    r = cb.tool_codex(fh, "pp", timeout=100)
    assert r == {"ok": True, "rc": 0, "engine": "codex", "out": "fb", "via": "codex-fallback", "err": "se"}
    argv, kw = run.calls[1]
    assert argv[-1] == "pp" and argv[-2] != "-" and "-" not in argv[-3:]
    assert kw["timeout"] == 30 and kw["stdin"] == subprocess.DEVNULL
    run.results = [OSError("nope"), _cp("", "", rc=1)]
    r = cb.tool_codex(fh, "pp")
    assert r["ok"] is False and r["rc"] == 1 and r["err"] == "codex_unavailable: nope"
    run.results = [OSError("nope"), _cp("", "stderr!", rc=1)]
    assert cb.tool_codex(fh, "pp")["err"] == "codex_unavailable: stderr!"


def test_codex_double_failure(fh, run):
    run.results = [OSError("a" * 200), OSError("b" * 200)]
    r = cb.tool_codex(fh, "p")
    assert r == {"ok": False, "err": "codex: " + "a" * 100 + " / " + "b" * 100}


def test_codex_fallback_empty_out(fh, run):
    run.results = [OSError("x"), _cp("")]
    r = cb.tool_codex(fh, "p")
    assert r["ok"] is False and r["via"] == "codex-fallback"


# ------------------------------------------------------------------ (4) tool_openhands
def test_oh_empty_prompt(fh, run):
    assert cb.tool_openhands(fh, "  ") == {"ok": False, "err": "no prompt"}
    assert cb.tool_openhands(fh, None)["err"] == "no prompt"


def test_oh_foreground(fh, run, tmp_path, monkeypatch):
    monkeypatch.delenv("LLM_MODEL", raising=False)
    _providers(fh, [{"name": "deepseek", "key": "K", "model": "dm", "base": "http://b"}])
    stdout = "\x1b[1mhello\x1b[0m\nRich detected foo\nTTY_X\n\nGoodbye!\nConversation ID: 1\nto resume run\nworld\n"
    run.results = [_cp(stdout, "e" * 300)]
    wd = tmp_path / "ohw"
    r = cb.tool_openhands(fh, "do it", timeout=9, dir=str(wd))
    assert r == {"ok": True, "engine": "openhands", "out": "hello\nworld", "err": "e" * 200}
    argv, kw = run.calls[0]
    assert argv == ["openhands", "-t", "do it", "--headless", "--always-approve", "--override-with-envs"]
    assert kw["cwd"] == str(wd) and os.path.isdir(wd) and kw["timeout"] == 9
    assert kw["stdin"] == subprocess.DEVNULL
    env = kw["env"]
    assert env["OPENHANDS_SUPPRESS_BANNER"] == "1" and env["TTY_INTERACTIVE"] == "1"
    assert env["LLM_API_KEY"] == "K" and env["LLM_BASE_URL"] == "http://b" and env["LLM_MODEL"] == "dm"


def test_oh_defaults_and_llm_model_setdefault(fh, run, monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "preset")
    _providers(fh, [{"name": "deepseek", "key": "K"}])
    run.results = [_cp("x")]
    cb.tool_openhands(fh, "p")
    env = run.calls[0][1]["env"]
    assert env["LLM_MODEL"] == "preset" and env["LLM_BASE_URL"] == "https://api.deepseek.com/v1"
    assert run.calls[0][1]["cwd"] == "workspace/oh_work"


def test_oh_dir_env_and_makedirs_failure(fh, run, monkeypatch, tmp_path):
    monkeypatch.setenv("GAMA_OH_DIR", str(tmp_path / "envdir"))
    run.results = [_cp("x")]
    cb.tool_openhands(fh, "p")
    assert run.calls[0][1]["cwd"] == str(tmp_path / "envdir")
    real = os.makedirs
    monkeypatch.setattr(os, "makedirs", lambda p, *a, **k: (_ for _ in ()).throw(OSError()) if "bad" in str(p) else real(p, *a, **k))
    run.results = [_cp("x")]
    cb.tool_openhands(fh, "p", dir="/bad")
    assert run.calls[1][1]["cwd"] == "~"


def test_oh_output_tail_and_empty(fh, run):
    run.results = [_cp("l\n" * 3000 + "END")]
    r = cb.tool_openhands(fh, "p")
    assert len(r["out"]) == 4000 and r["out"].endswith("END")
    run.results = [_cp("Goodbye\n", "")]
    assert cb.tool_openhands(fh, "p")["ok"] is False


@pytest.mark.parametrize("blob", ["requires existing settings", "Missing required environment variable X"])
def test_oh_config_error(fh, run, blob):
    run.results = [_cp("out", blob)]
    r = cb.tool_openhands(fh, "p")
    assert r["ok"] is False and r["err"] == "openhands config: out" + blob


def test_oh_exception(fh, run):
    run.results = [subprocess.TimeoutExpired("oh", 1)]
    r = cb.tool_openhands(fh, "p")
    assert r["ok"] is False and r["err"].startswith("openhands: ")


def test_oh_background(fh, run, monkeypatch):
    started = []
    real_thread = threading.Thread

    class T:
        def __init__(self, target=None, daemon=None):
            self.t, self.daemon = target, daemon

        def start(self):
            started.append(self)

    fh.threading = SimpleNamespace(Thread=T)
    monkeypatch.setattr(fh, "time", SimpleNamespace(time=lambda: 12345.9))
    run.results = [_cp("\x1b[0mresult\nGoodbye\n")]
    r = cb.tool_openhands(fh, "task", background=True, timeout=3)
    assert r["ok"] is True and r["background"] is True and r["engine"] == "openhands"
    assert "say" in r and run.calls == [] and len(started) == 1 and started[0].daemon is True
    started[0].t()
    argv, kw = run.calls[0]
    assert argv[:3] == ["openhands", "-t", "task"] and kw["timeout"] == 3
    fp = os.path.join(fh.DATA_DIR, "out", "openhands_12345.md")
    assert open(fp, encoding="utf-8").read() == "# OpenHands: task\n\nresult\n"
    assert fh._tools[0][0] == "notify" and "result" in fh._tools[0][1]["text"]
    assert fh._emitted == [("✅ openhands gotov: task",)]
    assert any("OPENHANDS_BG done" in a[0] for a in fh._logs)
    assert real_thread is threading.Thread


def test_oh_background_empty_output_and_notify_failure(fh, run):
    started = []
    fh.threading = SimpleNamespace(Thread=lambda target=None, daemon=None: SimpleNamespace(
        start=lambda: started.append(target)))

    def bad(*a, **k):
        raise RuntimeError
    fh.exec_tool = bad
    fh.emit_gama = bad
    run.results = [_cp("")]
    cb.tool_openhands(fh, "t", background=True)
    started[0]()
    outs = os.listdir(os.path.join(fh.DATA_DIR, "out"))
    assert len(outs) == 1
    assert "(prazno)" in open(os.path.join(fh.DATA_DIR, "out", outs[0]), encoding="utf-8").read()
    assert any("OPENHANDS_BG done" in a[0] for a in fh._logs)


def test_oh_background_error_logged(fh, run):
    started = []
    fh.threading = SimpleNamespace(Thread=lambda target=None, daemon=None: SimpleNamespace(
        start=lambda: started.append(target)))
    run.results = [RuntimeError("kaput")]
    cb.tool_openhands(fh, "t", background=True)
    started[0]()
    assert fh._logs[-1][0].startswith("openhands bg greska: kaput") and fh._logs[-1][1] == "error"


# ------------------------------------------------------------------ (5) harness wrappers
def test_wrapper_dsh(monkeypatch):
    seen = {}
    monkeypatch.setattr(g, "_tool_dsh_core", lambda h, p, timeout=0: seen.update(h=h, p=p, t=timeout) or "R")
    assert g.tool_dsh("pp", timeout=7) == "R"
    import sys
    assert seen == {"h": sys.modules[g.__name__], "p": "pp", "t": 7}
    g.tool_dsh("q")
    assert seen["t"] == 180


def test_wrapper_cli_sister(monkeypatch):
    seen = {}
    monkeypatch.setattr(g, "_cli_sister_core", lambda h, n, p, timeout=0: seen.update(n=n, p=p, t=timeout) or "R")
    assert g._cli_sister("kilo", "pp", timeout=5) == "R"
    assert seen == {"n": "kilo", "p": "pp", "t": 5}
    g._cli_sister("kilo", "pp")
    assert seen["t"] == 900


def test_wrapper_codex(monkeypatch):
    seen = {}
    monkeypatch.setattr(g, "_tool_codex_core", lambda h, p, timeout=0, dir=None: seen.update(p=p, t=timeout, d=dir) or "R")
    assert g.tool_codex("pp", timeout=9, dir="/d") == "R"
    assert seen == {"p": "pp", "t": 9, "d": "/d"}
    g.tool_codex("pp")
    assert seen == {"p": "pp", "t": 180, "d": None}


def test_wrapper_openhands(monkeypatch):
    seen = {}
    monkeypatch.setattr(g, "_tool_openhands_core",
                        lambda h, p, timeout=0, dir=None, background=False: seen.update(p=p, t=timeout, d=dir, b=background) or "R")
    assert g.tool_openhands("pp", timeout=9, dir="/d", background=True) == "R"
    assert seen == {"p": "pp", "t": 9, "d": "/d", "b": True}
    g.tool_openhands("pp")
    assert seen == {"p": "pp", "t": 300, "d": None, "b": False}


def test_live_harness_has_required_attrs():
    for a in ("DATA_DIR", "os", "json", "threading", "time", "log", "_re", "_cwd_effective", "emit_gama", "exec_tool"):
        assert hasattr(g, a), a
