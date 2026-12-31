"""Offline characterization tests for gama_update_write_script.update_write_script and harness wrapper g._update_write_script."""
import os
import types

import pytest

import gama_update_write_script as m
import gama_harness as g

SKIP = "config.env providers.json harness.json hosts.json _sessions.json _sessions_meta.json _session_owners.json _session.db harness.log"
SKIP_ITEMS = SKIP.split()


def _ns(os_mod=os):
    return types.SimpleNamespace(
        _update_ps_quote=lambda s: "PSQ<%s>" % s,
        _update_sh_quote=lambda s: "SHQ<%s>" % s,
        os=os_mod,
    )


def _read(path, enc="utf-8"):
    with open(path, "rb") as f:
        return f.read().decode(enc)


def test_windows_script_path_and_encoding(tmp_path):
    p = m.update_write_script(_ns(), str(tmp_path), "B", "I", "windows")
    assert p == os.path.join(str(tmp_path), "gamacode_update.ps1")
    raw = open(p, "rb").read()
    assert raw.startswith(b"\xef\xbb\xbf")  # utf-8-sig BOM
    text = raw.decode("utf-8-sig")
    assert text.endswith("\r\n")
    assert "\n" not in text.replace("\r\n", "")


def test_windows_content_quoting_and_pid(tmp_path):
    p = m.update_write_script(_ns(), str(tmp_path), "BUNDLE", "INST", "windows")
    lines = _read(p, "utf-8-sig").split("\r\n")
    assert lines[0] == "$ErrorActionPreference = 'SilentlyContinue'"
    assert "$procId = %d" % os.getpid() in lines
    assert "$src = PSQ<BUNDLE>" in lines
    assert "$dst = PSQ<INST>" in lines
    assert "Remove-Item -LiteralPath PSQ<%s> -Recurse -Force" % tmp_path in lines
    robo = [l for l in lines if "robocopy.exe" in l][0]
    assert "PSQ<%s> -split ' '" % SKIP in robo
    assert lines[-1] == ""


def test_windows_preserved_skip_list_in_fallback(tmp_path):
    p = m.update_write_script(_ns(), str(tmp_path), "B", "I", "windows")
    text = _read(p, "utf-8-sig")
    for item in SKIP_ITEMS:
        assert "'%s'" % item in text
    assert "gamacode.exe" in text and "GAMACODE-App.exe" in text


def test_windows_does_not_chmod_or_write_sh(tmp_path):
    calls = []
    fake_os = types.SimpleNamespace(
        path=os.path, getpid=os.getpid, chmod=lambda *a: calls.append(a)
    )
    m.update_write_script(_ns(fake_os), str(tmp_path), "B", "I", "windows")
    assert calls == []
    assert not (tmp_path / "gamacode_update.sh").exists()


def test_linux_script_path_lf_and_mode(tmp_path):
    p = m.update_write_script(_ns(), str(tmp_path), "B", "I", "linux")
    assert p == os.path.join(str(tmp_path), "gamacode_update.sh")
    raw = open(p, "rb").read()
    assert b"\r" not in raw and not raw.startswith(b"\xef\xbb\xbf")
    assert raw.endswith(b"\n")
    assert os.stat(p).st_mode & 0o777 == 0o755


def test_linux_content_quoting_and_pid(tmp_path):
    p = m.update_write_script(_ns(), str(tmp_path), "BUN", "INS", "linux")
    lines = _read(p).split("\n")
    assert lines[0] == "#!/bin/sh"
    assert "PID=%d" % os.getpid() in lines
    assert "SRC=SHQ<BUN>" in lines
    assert "DST=SHQ<INS>" in lines
    assert "rm -rf SHQ<%s> 2>/dev/null" % tmp_path in lines
    assert lines[-1] == ""
    case = [l for l in lines if l.strip().startswith("case ")][0]
    for item in SKIP_ITEMS:
        assert item in case


def test_non_standard_platform_falls_to_sh(tmp_path):
    for plat in ("darwin", "", None, "WINDOWS"):
        d = tmp_path / ("p_%s" % plat)
        d.mkdir()
        p = m.update_write_script(_ns(), str(d), "B", "I", plat)
        assert p.endswith("gamacode_update.sh")


def test_chmod_error_swallowed(tmp_path):
    def boom(*a):
        raise OSError("nope")

    fake_os = types.SimpleNamespace(path=os.path, getpid=os.getpid, chmod=boom)
    p = m.update_write_script(_ns(fake_os), str(tmp_path), "B", "I", "linux")
    assert os.path.exists(p)
    assert _read(p).startswith("#!/bin/sh")


def test_chmod_called_with_0755(tmp_path):
    calls = []
    fake_os = types.SimpleNamespace(
        path=os.path, getpid=os.getpid, chmod=lambda p, mode: calls.append((p, mode))
    )
    p = m.update_write_script(_ns(fake_os), str(tmp_path), "B", "I", "linux")
    assert calls == [(p, 0o755)]


@pytest.mark.parametrize("plat", ["windows", "linux"])
def test_write_error_propagates(tmp_path, plat):
    missing = str(tmp_path / "does" / "not" / "exist")
    with pytest.raises(OSError):
        m.update_write_script(_ns(), missing, "B", "I", plat)


def test_fake_pid_used(tmp_path):
    fake_os = types.SimpleNamespace(
        path=os.path, getpid=lambda: 424242, chmod=os.chmod
    )
    pw = m.update_write_script(_ns(fake_os), str(tmp_path), "B", "I", "windows")
    assert "$procId = 424242" in _read(pw, "utf-8-sig")
    ps = m.update_write_script(_ns(fake_os), str(tmp_path), "B", "I", "linux")
    assert "PID=424242" in _read(ps)


def test_overwrites_existing(tmp_path):
    (tmp_path / "gamacode_update.sh").write_text("old")
    p = m.update_write_script(_ns(), str(tmp_path), "B", "I", "linux")
    assert "old" not in _read(p)


def test_wrapper_forwards(monkeypatch):
    seen = {}

    def fake(h, t, b, i, p):
        seen["a"] = (h, t, b, i, p)
        return "RET"

    monkeypatch.setattr(g, "_update_write_script_core", fake)
    assert g._update_write_script("t", "b", "i", "linux") == "RET"
    assert seen["a"][0] is g
    assert seen["a"][1:] == ("t", "b", "i", "linux")


def test_wrapper_real_harness_linux(tmp_path):
    p = g._update_write_script(str(tmp_path), "/b dir", "/i dir", "linux")
    text = _read(p)
    assert "SRC=" in text and "/b dir" in text and "/i dir" in text


def test_wrapper_real_harness_windows(tmp_path):
    p = g._update_write_script(str(tmp_path), "C:\\b", "C:\\i", "windows")
    text = _read(p, "utf-8-sig")
    assert "$src = " in text and "C:\\b" in text and "C:\\i" in text
