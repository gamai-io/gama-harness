# -*- coding: utf-8 -*-
"""SHARES_PERM_V1 + FILE_LIST_SFTP_V1 security tests."""
import json
import stat

import gama_harness as g


def test_shares_save_is_0600(tmp_path, monkeypatch):
    sf = tmp_path / "_shares.json"
    monkeypatch.setattr(g, "_SHARES_FILE", str(sf))
    monkeypatch.setattr(g, "_SHARES", {"tok123": {"sid": "s1", "exp": 9999999999}})
    g._shares_save()
    assert sf.exists()
    assert stat.S_IMODE(sf.stat().st_mode) == 0o600
    d = json.loads(sf.read_text(encoding="utf-8"))
    assert d["tok123"]["sid"] == "s1"
    # no temp leftovers
    assert not list(tmp_path.glob("_shares.json.tmp.*"))


def test_file_list_sftp_no_shell(monkeypatch):
    class St:
        def __init__(self, mode, size=0):
            self.st_mode = mode
            self.st_size = size

    class SF:
        def listdir(self, path):
            return ["a.txt", "sub"]
        def stat(self, path):
            if path.endswith("/sub"):
                return St(stat.S_IFDIR, 4096)
            return St(stat.S_IFREG, 12)
        def close(self):
            pass

    class SSHObj:
        @staticmethod
        def exec(*a, **k):
            raise AssertionError("SSH.exec must not be called when SFTP works")

    monkeypatch.setattr(g, "SSH", SSHObj)
    monkeypatch.setattr(g, "_sftp", lambda node: SF())
    out = g.file_list("node1", "/tmp/dir")
    assert out["ok"] is True and out["via"] == "sftp"
    by = {x["name"]: x for x in out["items"]}
    assert by["sub"]["dir"] is True and by["a.txt"]["size"] == 12


def test_file_list_fallback_quotes_path(monkeypatch):
    class SSHObj:
        cmds = []
        @classmethod
        def exec(cls, node, cmd, timeout=60):
            cls.cmds.append(cmd)
            return {"stdout": "a.txt\nsub/\n"}

    monkeypatch.setattr(g, "SSH", SSHObj)
    monkeypatch.setattr(g, "_sftp", lambda node: (_ for _ in ()).throw(RuntimeError("no sftp")))
    evil = "/tmp/x; rm -rf / #"
    out = g.file_list("node1", evil)
    assert out["ok"] is True and out["via"] == "ssh"
    assert len(SSHObj.cmds) == 1
    cmd = SSHObj.cmds[0]
    assert "ls -1p -- " in cmd
    assert "; rm -rf /" not in cmd.replace("'/tmp/x; rm -rf / #'", "")
    assert "'/tmp/x; rm -rf / #'" in cmd
