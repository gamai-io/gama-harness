"""Slice 4 package-move contract: root gama_*.py shims alias gama_core.* modules."""
import importlib
import json
import pathlib
import re
import subprocess
import sys
import tomllib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
MARK = "Compatibility shim; implementation lives in gama_core"
SLICE4_PKGS = ("storage", "text", "runtime", "media", "validation", "integrations")


def _shims():
    out = {}
    for f in sorted(ROOT.glob("gama_*.py")):
        try:
            src = f.read_text(encoding="utf-8")
        except OSError:
            continue
        if MARK not in src:
            continue
        m = re.search(r"implementation lives in (gama_core(?:\.\w+)+)", src)
        assert m, "unparsable shim %s" % f.name
        out[f.stem] = m.group(1)
    return out


SHIMS = _shims()
SLICE4 = {k: v for k, v in SHIMS.items() if v.split(".")[1] in SLICE4_PKGS}


def test_shim_discovery():
    assert len(SLICE4) >= 82, len(SLICE4)  # slice 6 added more modules to these packages
    for pkg in SLICE4_PKGS:
        assert any(v.split(".")[1] == pkg for v in SLICE4.values()), pkg


@pytest.mark.parametrize("root_name", sorted(SHIMS))
def test_root_is_package_module(root_name):
    impl = importlib.import_module(SHIMS[root_name])
    root = importlib.import_module(root_name)
    assert root is impl
    assert sys.modules[root_name] is impl


@pytest.mark.parametrize("root_name", sorted(SHIMS))
def test_public_names_identity(root_name):
    impl = importlib.import_module(SHIMS[root_name])
    root = importlib.import_module(root_name)
    for n in dir(impl):
        if n.startswith("__") and n.endswith("__"):
            continue
        assert hasattr(root, n), n
        assert getattr(root, n) is getattr(impl, n), n


def test_no_gama_harness_import_per_package():
    for pkg in SLICE4_PKGS:
        roots = sorted(k for k, v in SLICE4.items() if v.split(".")[1] == pkg)
        code = (
            "import sys, importlib, json\n"
            "bad = []\n"
            "for n in %r:\n"
            "    try:\n"
            "        importlib.import_module(n)\n"
            "    except Exception as e:\n"
            "        bad.append((n, repr(e)))\n"
            "print(json.dumps(dict(bad=bad, harness='gama_harness' in sys.modules)))\n"
        ) % (roots,)
        r = subprocess.run([sys.executable, "-c", code], cwd=str(ROOT), capture_output=True,
                           text=True, timeout=60)
        assert r.returncode == 0, r.stderr[-800:]
        d = json.loads(r.stdout.strip().splitlines()[-1])
        assert d["bad"] == [], (pkg, d["bad"])
        assert d["harness"] is False, pkg


# ---- behaviour smoke checks ----
def test_storage_nt3_store_roundtrip(tmp_path):
    import gama_nt3_store as s
    p = str(tmp_path / "a.json")
    s.save(p, {"x": [1, "č"]})
    assert s.load(p) == {"x": [1, "č"]}
    assert s.load(str(tmp_path / "missing.json"), {"d": 1}) == {"d": 1}
    (tmp_path / "bad.json").write_text("{not json")
    assert s.load(str(tmp_path / "bad.json")) == {}
    assert any(".corrupt." in f.name for f in tmp_path.iterdir())


def test_text_helpers():
    import gama_text as t
    assert t._f2(1) == "1.00" and t._f2("x") == "x"
    assert t._safe_filename("../../etc/pa ss.txt") == "pa_ss.txt"
    assert t._safe_filename("..") == ""
    assert t._safe_sid("../x") == "x" and t._safe_sid("") == "anon"
    assert t._fmt_bytes(2048) == "2.0 KB" and t._fmt_bytes(5) == "5 B"
    assert t._plan_id_ok("a-1") and not t._plan_id_ok("a..b")


def test_runtime_p0(monkeypatch):
    import gama_p0 as p
    monkeypatch.setenv("GAMA_P0", "0")
    assert p.enabled() is False and p.write_allowed("create a file") is None
    monkeypatch.setenv("GAMA_P0", "1")
    assert p.enabled() is True
    assert p.write_allowed("") is False
    assert p.write_allowed("please create a file x.txt") is True
    assert p.write_allowed("napravio sam fajl") is False


def test_validation_no_mask_and_claim_verify():
    import gama_no_mask as nm
    import gama_claim_verify as cv
    f = nm.check_added_lines("src/a.py", ["+    @pytest.mark.skip"])
    assert any(x["kind"] in ("pytest_skip", "mark_skip") for x in f)
    assert nm.check_added_lines("src/a.py", ["+x = 1"]) == []
    assert any(x["kind"] == "test_file_touched"
               for x in nm.check_added_lines("tests/test_a.py", ["+x = 1"]))
    assert cv.verify_claim([], ok=True, say="fixed") is not None


def test_integrations_code_map(tmp_path):
    import gama_code_map as cm
    assert cm.code_repo_map(str(tmp_path / "nope")) == ""
    p = cm.code_index_path(str(tmp_path))
    assert p.endswith(".json") and p == cm.code_index_path(str(tmp_path))


def test_media_multimedia_surface():
    import gama_multimedia as mm
    assert callable(mm.transcribe) and callable(mm.analyze_image)


# ---- packaging ----
def test_pyproject_lists_all_subpackages():
    cfg = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    pk = set(cfg["tool"]["setuptools"]["packages"])
    on_disk = {"gama_core." + d.name for d in (ROOT / "gama_core").iterdir()
               if d.is_dir() and (d / "__init__.py").exists()}
    assert on_disk and "gama_core" in pk
    assert on_disk <= pk, on_disk - pk
