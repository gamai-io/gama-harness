# -*- coding: utf-8 -*-
"""FILE_PUT_GUARD_V1: file_put must not overwrite secrets or write through symlinks."""
import os
import pathlib

import gama_harness as g


def test_file_put_local_normal_ok(tmp_path):
    p = tmp_path / "ok.txt"
    r = g.file_put("local", str(p), content="hello")
    assert r["ok"] is True and p.read_text(encoding="utf-8") == "hello"


def test_file_put_blocks_secret_names_and_paths(tmp_path, monkeypatch):
    for name in (".env", ".env.local", "providers.json", "id_rsa", "token.json", "secret.txt", "foo.pem"):
        p = tmp_path / name
        r = g.file_put("local", str(p), content="x")
        assert r["ok"] is False, name
        assert not p.exists(), name
    ssh = tmp_path / ".ssh" / "authorized_keys"
    r = g.file_put("local", str(ssh), content="x")
    assert r["ok"] is False and not ssh.exists()
    r2 = g.file_put("remote-node", "~/.ssh/authorized_keys", content="x")
    assert r2["ok"] is False
    r3 = g.file_put("remote-node", "/etc/gama-harness.env", content="x")
    assert r3["ok"] is False


def test_file_put_rejects_symlink_target_and_parent(tmp_path):
    victim = tmp_path / "victim.txt"
    victim.write_text("orig", encoding="utf-8")
    link = tmp_path / "link.txt"
    os.symlink(str(victim), str(link))
    r = g.file_put("local", str(link), content="pwn")
    assert r["ok"] is False
    assert victim.read_text(encoding="utf-8") == "orig"
    # parent symlink to a separate directory
    realdir = tmp_path / "real"
    realdir.mkdir()
    dlink = tmp_path / "dlink"
    os.symlink(str(realdir), str(dlink))
    r2 = g.file_put("local", str(dlink / "x.txt"), content="pwn")
    assert r2["ok"] is False
    assert not (realdir / "x.txt").exists()
