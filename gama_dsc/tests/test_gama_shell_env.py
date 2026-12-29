"""Extracted child-process environment builders (gama_shell_env)."""
import os

import gama_harness as g
import gama_shell_env as se


def test_harness_reexports_shell_env_helpers():
    assert g._shell_env_scrub is se._shell_env_scrub
    assert g._noninteractive_shell_env is se._noninteractive_shell_env
    assert g._add_noninteractive_defaults is se._add_noninteractive_defaults
    assert g._NONINTERACTIVE_SHELL_ENV is se._NONINTERACTIVE_SHELL_ENV


def test_scrub_excludes_secrets_and_keeps_safe_defaults():
    src = {"HOME": "/tmp/h", "PATH": "/custom/bin", "GAMA_TOKEN": "secret",
           "OPENAI_API_KEY": "sk-secret", "TERM": "xterm", "TMPDIR": "/custom/tmp"}
    snap = dict(src)
    env = se._shell_env_scrub(noninteractive=True, base_env=src)
    assert src == snap  # input mapping is not mutated
    assert "GAMA_TOKEN" not in env and "OPENAI_API_KEY" not in env
    assert env["HOME"] == "/tmp/h"
    assert env["PATH"].startswith("/usr/local/sbin:/usr/local/bin")
    assert env["LANG"] == "C.UTF-8" and env["LC_ALL"] == "C.UTF-8"
    assert env["TMPDIR"] == "/custom/tmp"
    assert env["TERM"] == "xterm"  # existing value wins over default dumb
    assert env["GIT_TERMINAL_PROMPT"] == "0"


def test_noninteractive_false_and_override_precedence():
    env = se._shell_env_scrub(noninteractive=False, base_env={"HOME": "/tmp/h"})
    assert env["TERM"] == "xterm"
    base = {"TERM": "screen", "CUSTOM": "v"}
    e = se._add_noninteractive_defaults({"TERM": "dumb"}, base_env=base)
    assert e["TERM"] == "dumb"
    assert e["DEBIAN_FRONTEND"] == "noninteractive"
    e2 = se._noninteractive_shell_env(base={"TERM": "screen", "X": "1"})
    assert e2["TERM"] == "screen" and e2["X"] == "1"


def test_windows_safe_env_passthrough(monkeypatch):
    monkeypatch.setattr(se.os, "name", "nt", raising=False)
    src = {"PATH": "C:\\Windows\\System32", "USERPROFILE": "C:\\Users\\u",
           "SystemRoot": "C:\\Windows", "COMSPEC": "cmd.exe", "GAMA_TOKEN": "secret"}
    env = se._shell_env_scrub(noninteractive=True, base_env=src)
    assert env["PATH"] == "C:\\Windows\\System32"
    assert env["USERPROFILE"] == "C:\\Users\\u"
    assert env["SystemRoot"] == "C:\\Windows" and env["COMSPEC"] == "cmd.exe"
    assert "GAMA_TOKEN" not in env
