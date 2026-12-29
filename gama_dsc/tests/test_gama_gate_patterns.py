"""Extracted pure gate regex/tuple constants (gama_gate_patterns)."""
import gama_gate_patterns as gp
import gama_harness as g


NAMES = ("_GATE_CODE_RE", "_GATE_EXT_RE", "_GATE_TEST_CHK_RE", "_GATE_TEST_RE",
         "_GATE_SKIP_RE", "_GATE_PATH_RE", "_GATE_INSPECT_TOOLS", "_GATE_CMD_TOOLS",
         "_GATE_SEND", "_GATE_DESTR", "_CATASTROPHIC_RE", "_GATE_EXPLAIN")


def test_reexports_identity():
    for n in NAMES:
        assert getattr(g, n) is getattr(gp, n), n


def test_gate_patterns_behavior():
    assert gp._GATE_CODE_RE.search("popravi bug u kodu")
    assert gp._GATE_EXT_RE.search("main.py")
    assert gp._GATE_TEST_CHK_RE.search("python3 -m py_compile x.py")
    assert gp._GATE_TEST_RE.search("pytest -q")
    assert gp._GATE_SKIP_RE.search("select * from kupci")
    assert gp._GATE_PATH_RE.search("/tmp/a.py")
    assert "fs_write" in gp._GATE_INSPECT_TOOLS and "shell" in gp._GATE_CMD_TOOLS
    assert gp._GATE_SEND.search("pošalji poruku")
    assert gp._GATE_DESTR.search("rm -rf build")
    assert gp._CATASTROPHIC_RE.search("rm -rf /etc")
    assert not gp._CATASTROPHIC_RE.search("rm -rf /tmp/project")
    assert gp._GATE_EXPLAIN.search("objasni mi kako radi")


def test_cata_floor_policy_matrix(monkeypatch):
    import gama_harness as h
    assert gp._cata_floor_policy(False, "") is False
    assert gp._cata_floor_policy(False, "1") is False
    for allow in ("", "0", "false", "off", "no", "maybe"):
        assert gp._cata_floor_policy(True, allow) is True, allow
    for allow in ("1", "true", "TRUE", " on ", "yes"):
        assert gp._cata_floor_policy(True, allow) is False, allow

    seen = {}
    def _sa_true():
        return True
    monkeypatch.setattr(h, "_superadmin", _sa_true)
    monkeypatch.delenv("GAMA_ALLOW_CATASTROPHIC", raising=False)
    assert h._cata_floor() is True
    monkeypatch.setenv("GAMA_ALLOW_CATASTROPHIC", "1")
    assert h._cata_floor() is False
    monkeypatch.setenv("GAMA_ALLOW_CATASTROPHIC", "0")
    assert h._cata_floor() is True

    def _sa_false():
        return False
    monkeypatch.setattr(h, "_superadmin", _sa_false)
    monkeypatch.setenv("GAMA_ALLOW_CATASTROPHIC", "0")
    assert h._cata_floor() is False

    def _sa_err():
        raise RuntimeError("boom")
    monkeypatch.setattr(h, "_superadmin", _sa_err)
    assert h._cata_floor() is False
