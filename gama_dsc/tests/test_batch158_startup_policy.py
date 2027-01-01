"""Batch 158: startup_wiring.init_data_dir robustness, policy cache annotation, threat model doc."""
import ast
import importlib.util
import os
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]


def _load_startup():
    p = ROOT / "gama_core" / "runtime" / "startup_wiring.py"
    spec = importlib.util.spec_from_file_location("_b158_startup_wiring", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _h(tmp_path):
    return SimpleNamespace(WORKDIR=str(tmp_path), os=os)


def test_init_data_dir_env_is_regular_file(tmp_path, monkeypatch):
    f = tmp_path / "afile"
    f.write_text("x")
    monkeypatch.setenv("GAMA_DATA_DIR", str(f))
    h = _h(tmp_path)
    _load_startup().init_data_dir(h)
    assert h._gdd_env == str(f)
    assert h.DATA_DIR == str(tmp_path)


def test_init_data_dir_creates_nested(tmp_path, monkeypatch):
    d = tmp_path / "a" / "b" / "c"
    monkeypatch.setenv("GAMA_DATA_DIR", str(d))
    h = _h(tmp_path)
    _load_startup().init_data_dir(h)
    assert d.is_dir()
    assert h._gdd_env == str(d)
    assert h.DATA_DIR == os.path.abspath(str(d))


def test_init_data_dir_blank_env(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_DATA_DIR", "   ")
    h = _h(tmp_path)
    _load_startup().init_data_dir(h)
    assert h.DATA_DIR == str(tmp_path)
    assert h._gdd_env == ""


def test_illicit_cache_annotated():
    src = (ROOT / "gama_core" / "security" / "policy.py").read_text(encoding="utf-8")
    found = False
    for node in ast.parse(src).body:
        if isinstance(node, ast.AnnAssign) and getattr(node.target, "id", None) == "_ILLICIT_CACHE":
            found = True
            assert "dict" in ast.unparse(node.annotation).lower()
        elif isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "_ILLICIT_CACHE" for t in node.targets):
            raise AssertionError("_ILLICIT_CACHE lacks annotation")
    assert found


def test_threat_model_doc():
    p = ROOT / "docs" / "THREAT_MODEL.md"
    assert p.is_file()
    t = p.read_text(encoding="utf-8")
    assert t.strip()
    low = t.lower()
    assert "threat model" in low and "trust boundar" in low
    assert "single-tenant" in low and "owner" in low and "yolo" in low
    for k in ("bwrap", "srt", "windows", "macos"):
        assert k in low, k
    assert "approval" in low and "headless" in low
    assert "secret" in low and ("deny" in low or "denylist" in low)
    assert "report" in low
