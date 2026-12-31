# -*- coding: utf-8 -*-
"""Slice 3 compat tests: gama_core.security.* implementations vs root gama_*.py shims."""
import importlib
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
NAMES = ["http_security", "brain_auth", "shell_env", "hc_guard", "sql_guard",
         "self_restart_guard", "gate_patterns"]


def _pair(name):
    pkg = importlib.import_module("gama_core.security." + name)
    root = importlib.import_module("gama_" + name)
    return pkg, root


@pytest.fixture(autouse=True)
def _syspath(monkeypatch):
    if ROOT not in sys.path:
        monkeypatch.syspath_prepend(ROOT)


@pytest.mark.parametrize("name", NAMES)
def test_shim_preserves_symbol_identity(name):
    pkg, root = _pair(name)
    syms = [k for k in vars(pkg) if not (k.startswith("__") and k.endswith("__"))]
    assert syms
    for k in syms:
        assert hasattr(root, k), "%s missing on root shim" % k
        assert getattr(root, k) is getattr(pkg, k), "%s identity differs" % k


@pytest.mark.parametrize("name", NAMES)
def test_package_import_does_not_import_harness(name):
    code = ("import sys; import gama_core.security.%s; "
            "sys.exit(1 if 'gama_harness' in sys.modules else 0)" % name)
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


# ---------------- http_security
def test_security_headers():
    pkg, root = _pair("http_security")
    h = root.security_headers()
    assert h["X-Content-Type-Options"] == "nosniff"
    assert h["X-Frame-Options"] == "DENY"
    assert h["Referrer-Policy"] == "no-referrer"
    assert "frame-ancestors 'none'" in h["Content-Security-Policy"]
    assert "default-src 'self'" in h["Content-Security-Policy"]
    assert h == pkg.security_headers()
    h["X"] = 1
    assert "X" not in root.security_headers()  # fresh dict each call


def test_device_auth_allowed(monkeypatch):
    _, m = _pair("http_security")
    monkeypatch.delenv("GAMA_DEVICE_AUTH_ALLOW_PRIVATE", raising=False)
    monkeypatch.delenv("GAMA_DEVICE_AUTH_TRUSTED_PROXIES", raising=False)
    assert m.device_auth_allowed("127.0.0.1", True) == (True, "loopback")
    assert m.device_auth_allowed("::1", True) == (True, "loopback")
    assert m.device_auth_allowed("127.0.0.1", False)[0] is False
    ok, why = m.device_auth_allowed("192.168.1.5", True)
    assert not ok and "loopback" in why
    assert not m.device_auth_allowed("127.0.0.1", True, proxied=True)[0]
    monkeypatch.setenv("GAMA_DEVICE_AUTH_ALLOW_PRIVATE", "1")
    assert m.device_auth_allowed("192.168.1.5", True) == (True, "private-opt-in")
    assert m.device_auth_allowed("100.64.0.1", True) == (True, "private-opt-in")
    assert not m.device_auth_allowed("8.8.8.8", True)[0]
    assert not m.device_auth_allowed("192.168.1.5", True, external=True)[0]
    assert m.device_auth_allowed("127.0.0.1", True, proxied=True) == (True, "private-opt-in-proxy")
    ok, why = m.device_auth_allowed("10.0.0.2", True, proxied=True)
    assert not ok and "untrusted" in why
    monkeypatch.setenv("GAMA_DEVICE_AUTH_TRUSTED_PROXIES", "10.0.0.2, 10.0.0.3")
    assert m.device_auth_allowed("10.0.0.3", True, proxied=True)[0]
    assert m.device_auth_allowed("not-an-ip", True) == (False, "device auth policy error")


# ---------------- brain_auth
def test_brain_token_env_wins(monkeypatch):
    pkg, m = _pair("brain_auth")
    monkeypatch.setenv("GAMA_BRAIN_TOKEN", "  envtok  ")
    monkeypatch.setattr(pkg, "_TOKEN_FILES", ("/nonexistent/x",))
    monkeypatch.setattr(pkg, "_ENV_FILES", ("/nonexistent/y",))
    assert m.brain_token() == "envtok"
    assert m.brain_headers({"A": "b"}) == {
        "A": "b", "Authorization": "Bearer envtok", "X-GAMA-Brain-Token": "envtok"}


def test_brain_token_files(monkeypatch, tmp_path):
    pkg, m = _pair("brain_auth")
    monkeypatch.delenv("GAMA_BRAIN_TOKEN", raising=False)
    tf = tmp_path / "tok"
    ef = tmp_path / "env"
    empty = tmp_path / "empty"
    empty.write_text("  \n")
    monkeypatch.setattr(pkg, "_TOKEN_FILES", (str(tmp_path / "missing"), str(empty), str(tf)))
    monkeypatch.setattr(pkg, "_ENV_FILES", (str(ef),))
    assert m.brain_token() == ""
    assert m.brain_headers() == {}
    assert m.brain_headers({"k": "v"}) == {"k": "v"}
    ef.write_text("FOO=1\nexport GAMA_BRAIN_TOKEN=\"quoted\"\n")
    assert m.brain_token() == "quoted"
    ef.write_text("GAMA_BRAIN_TOKEN='sq'\n")
    assert m.brain_token() == "sq"
    ef.write_text("GAMA_BRAIN_TOKEN=\n")
    assert m.brain_token() == ""
    tf.write_text("filetok\n")
    ef.write_text("GAMA_BRAIN_TOKEN=envfile\n")
    assert m.brain_token() == "filetok"  # token file precedes env file
    h = m.brain_headers()
    assert h["Authorization"] == "Bearer filetok" and h["X-GAMA-Brain-Token"] == "filetok"


def test_brain_headers_does_not_mutate_extra(monkeypatch):
    _, m = _pair("brain_auth")
    monkeypatch.setenv("GAMA_BRAIN_TOKEN", "t")
    extra = {"a": "1"}
    m.brain_headers(extra)
    assert extra == {"a": "1"}


# ---------------- shell_env
def test_noninteractive_env():
    _, m = _pair("shell_env")
    e = m._noninteractive_shell_env({"PATH": "/p", "TERM": "xterm", "NO_COLOR": "0"})
    assert e["TERM"] == "xterm" and e["NO_COLOR"] == "0"  # existing wins
    assert e["PATH"] == "/p"
    assert e["GIT_TERMINAL_PROMPT"] == "0"
    assert e["DEBIAN_FRONTEND"] == "noninteractive"
    assert e["COLORTERM"] == ""
    for k, _v in m._NONINTERACTIVE_SHELL_ENV:
        assert k in e


def test_add_noninteractive_defaults_base_env():
    _, m = _pair("shell_env")
    env = {"TERM": "keep"}
    out = m._add_noninteractive_defaults(env, {"PIP_NO_INPUT": "9", "TERM": "other"})
    assert out is env
    assert env["TERM"] == "keep" and env["PIP_NO_INPUT"] == "9"
    assert env["CARGO_TERM_QUIET"] == "true"


def test_noninteractive_env_default_uses_os_environ(monkeypatch):
    _, m = _pair("shell_env")
    monkeypatch.setenv("TERM", "vt100")
    monkeypatch.delenv("NO_COLOR", raising=False)
    e = m._noninteractive_shell_env()
    assert e["TERM"] == "vt100" and e["NO_COLOR"] == "1"


def test_shell_env_scrub_posix():
    _, m = _pair("shell_env")
    src = {"PATH": "/evil", "HOME": "/h", "GAMA_SECRET": "s", "OPENAI_API_KEY": "k",
           "LANG": "en_US.UTF-8", "TMPDIR": "/t"}
    e = m._shell_env_scrub(base_env=src)
    if os.name != "nt":
        assert e["PATH"] == "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
    assert e["HOME"] == "/h" and e["LANG"] == "en_US.UTF-8" and e["TMPDIR"] == "/t"
    assert e["LC_ALL"] == "C.UTF-8"
    assert "GAMA_SECRET" not in e and "OPENAI_API_KEY" not in e
    assert e["TERM"] == "dumb" and e["NO_COLOR"] == "1"
    e2 = m._shell_env_scrub(noninteractive=False, base_env={})
    assert e2["TERM"] == "xterm" and e2["HOME"] == "~" and e2["TMPDIR"] == "/tmp"
    assert "NO_COLOR" not in e2
    e3 = m._shell_env_scrub(base_env={"TERM": "screen"})
    assert e3["TERM"] == "screen"


# ---------------- hc_guard
def test_hc_guard_prog():
    _, m = _pair("hc_guard")
    assert m._hc_guard_prog("  notepad.exe /x ") == ("notepad.exe /x", None)
    assert m._hc_guard_prog("C:\\Windows\\a.exe") == ("C:\\Windows\\a.exe", None)
    for bad in ("", None, "   "):
        assert m._hc_guard_prog(bad) == (None, {"ok": False, "err": "no program"})
    for bad in ("a;b", "a && b", "a|b", "$(x)", "`x`", "a>b", "a\nb", "%PATH%", "a!b", "a" * 201, "é"):
        p, err = m._hc_guard_prog(bad)
        assert p is None and err == {"ok": False, "err": "nedozvoljen znak"}, bad


def test_hc_guard_text():
    _, m = _pair("hc_guard")
    assert m._hc_guard_text("Čćžšđ hello") == ("Čćžšđ hello", None)
    assert m._hc_guard_text(None) == ("", None)
    assert m._hc_guard_text(123) == ("123", None)
    for ch in "`$;&|<>":
        t, err = m._hc_guard_text("a" + ch)
        assert t is None and err["err"] == "nedozvoljen znak"
    t, err = m._hc_guard_text("x" * 11, maxlen=10)
    assert t is None and err == {"ok": False, "err": "tekst predugacak (max 10)"}
    assert m._hc_guard_text("x" * 10, maxlen=10)[1] is None
    assert m._hc_guard_text("x" * 20000)[1] is None
    assert m._hc_guard_text("x" * 20001)[0] is None


# ---------------- sql_guard
def test_sql_guard_allowed():
    _, m = _pair("sql_guard")
    assert m._sql_guard("SELECT 1") == (True, "")
    assert m._sql_guard("  select * from t;  ") == (True, "")
    assert m._sql_guard("WITH a AS (SELECT 1) SELECT * FROM a") == (True, "")
    assert m._sql_guard("select updated_at from t") == (True, "")  # word boundary


def test_sql_guard_blocked():
    _, m = _pair("sql_guard")
    assert m._sql_guard("") == (False, "no query")
    assert m._sql_guard(None) == (False, "no query")
    assert m._sql_guard("select 1; select 2")[0] is False
    assert m._sql_guard("select 1 -- x")[0] is False
    assert m._sql_guard("select /* x */ 1")[0] is False
    assert m._sql_guard("delete from t") == (False, "dozvoljen je samo SELECT/WITH")
    for q, tok in (("select * from openrowset(x)", "openrowset"),
                   ("select 1 into outfile 'x'", "into outfile"),
                   ("select 1 waitfor delay '1'", "waitfor"),
                   ("select * from t where bulk=1", "bulk"),
                   ("select 1 where xp_cmdshell", "xp_/sp_"),
                   ("select * into t2 from t", "into"),
                   ("select 1 union select drop", "drop"),
                   ("with a as (select 1) delete from t", "delete"),
                   ("select exec", "exec")):
        ok, msg = m._sql_guard(q)
        assert ok is False and msg == "forbidden token in query: %s" % tok, (q, msg)


# ---------------- self_restart_guard
def test_self_restart_block():
    _, m = _pair("self_restart_guard")
    blocked = "zabranjeno: restart sopstvenog servisa"
    for c in ("systemctl restart gama-harness", "sudo systemctl stop gama_harness.service",
              "service gama-harness restart",
              "supervisorctl stop gama-harness", "docker restart gama-harness",
              "pkill -f gama_harness.py", "killall gama-harness", "kill -9 $(pgrep gama-harness)",
              "SYSTEMCTL RESTART GAMA-HARNESS"):
        assert m._self_restart_block(c) == blocked, c
    for c in ("", None, "   ", "systemctl restart nginx", "ls gama-harness",
              "cat gama_harness.py", "python3 -m py_compile gama_harness.py",
              "systemctl status gama-harness", "echo gama-harness; systemctl restart nginx"):
        assert m._self_restart_block(c) == "", c


# ---------------- gate_patterns
def test_gate_regexes():
    _, m = _pair("gate_patterns")
    assert m._GATE_CODE_RE.search("napiši funkciju")
    assert m._GATE_CODE_RE.search("write python code")
    assert not m._GATE_CODE_RE.search("zdravo")
    assert m._GATE_EXT_RE.search("a.py") and not m._GATE_EXT_RE.search("a.pyc")
    assert m._GATE_TEST_CHK_RE.search("python -m py_compile x.py")
    assert m._GATE_TEST_RE.search("pytest -q") and m._GATE_TEST_RE.search("node a.js")
    assert not m._GATE_TEST_RE.search("ls -la")
    assert m._GATE_SKIP_RE.search("select * from t") and not m._GATE_SKIP_RE.search("refactor")
    assert m._GATE_PATH_RE.search("edit /opt/x/a.py now").group(1) == "/opt/x/a.py"
    assert m._GATE_SEND.search("pošalji mail")
    assert m._GATE_DESTR.search("rm -rf x") and m._GATE_DESTR.search("systemctl restart a")
    assert not m._GATE_DESTR.search("ls")
    assert m._GATE_EXPLAIN.search("explain this") and not m._GATE_EXPLAIN.search("run it")
    assert "shell" in m._GATE_CMD_TOOLS and "fs_write" in m._GATE_INSPECT_TOOLS
    assert isinstance(m._GATE_CMD_TOOLS, tuple) and isinstance(m._GATE_INSPECT_TOOLS, tuple)


def test_catastrophic_re():
    _, m = _pair("gate_patterns")
    fork = ":()" + " " + "{" + " :|:& " + "}" + ";:"
    for c in ("rm -rf /", "rm -rf /etc/passwd", "rm -rf /home/x", "rm -rf ~", "rm -rf /*",
              "rm -rf --no-preserve-root x", "mkfs.ext4 /dev/sda", "dd if=/dev/zero of=/dev/sda",
              "shutdown now", "reboot", fork, "DROP DATABASE x", "truncate table t",
              "rm -rf /opt/other", "echo x > /dev/sda"):
        assert m._CATASTROPHIC_RE.search(c), c
    for c in ("ls -la", "rm -rf /opt/gama-harness/tmp", "rm file.txt", "echo hi", "rm -rf ./build"):
        assert not m._CATASTROPHIC_RE.search(c), c


def test_cata_floor_policy():
    _, m = _pair("gate_patterns")
    assert m._cata_floor_policy(False) is False
    assert m._cata_floor_policy(False, "1") is False
    assert m._cata_floor_policy(True) is True
    assert m._cata_floor_policy(True, "") is True
    assert m._cata_floor_policy(True, "0") is True
    for v in ("1", "true", "ON", " yes "):
        assert m._cata_floor_policy(True, v) is False
