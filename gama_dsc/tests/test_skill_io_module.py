"""Offline characterization tests for gama_skill_io and the gama_harness _nt8_skill_load wrapper."""
import os
import sys
from types import SimpleNamespace

import pytest

import gama_skill_io as si
import gama_skillmem as sm
import gama_harness as g

H = SimpleNamespace(os=os)


@pytest.fixture
def skills(tmp_path, monkeypatch):
    root = tmp_path / "skills"
    root.mkdir()
    monkeypatch.setattr(sm, "SKILLS_DIR", str(root))
    monkeypatch.setattr(sm, "_skill_dirs", lambda: [str(root)])
    monkeypatch.setattr(sm, "skill_best", lambda q, k=5: [])
    return root


def mk(root, name, body="# Skill\nhello", extra=None):
    d = root / name
    d.mkdir()
    (d / "SKILL.md").write_text(body, encoding="utf-8")
    for rel, txt in (extra or {}).items():
        p = d / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(txt)
    return d


def test_load_by_name(skills):
    mk(skills, "alpha", "ALPHA BODY", {"assets/a.txt": "xx"})
    r = si.nt8_skill_load(H, {"name": "alpha"})
    assert r["ok"] and r["name"] == "alpha"
    assert r["content"] == "ALPHA BODY" and r["chars"] == 10 and not r["truncated"]
    assert r["path"] == os.path.realpath(str(skills / "alpha" / "SKILL.md"))
    rels = {f["path"]: f["size"] for f in r["files"]}
    assert rels["SKILL.md"] == 10 and rels[os.path.join("assets", "a.txt")] == 2
    assert r["file_count"] == 2


@pytest.mark.parametrize("bad", ["../x", "a/b", "a\\b", "..", "a\x00b", "x" * 129, "/etc/passwd"])
def test_bad_names_rejected(skills, bad):
    r = si.nt8_skill_load(H, {"name": bad})
    assert r["ok"] is False and r["err"] == "neispravan naziv skilla"


def test_traversal_does_not_read_outside(skills, tmp_path):
    outside = tmp_path / "evil"
    outside.mkdir()
    (outside / "SKILL.md").write_text("SECRET")
    r = si.nt8_skill_load(H, {"name": "../evil"})
    assert r["ok"] is False and "SECRET" not in str(r)


@pytest.mark.parametrize("args", [None, [], "x", 5, {}, {"name": ""}, {"name": "  "}, {"query": None}])
def test_missing_empty_or_nondict_args(skills, args):
    r = si.nt8_skill_load(H, args)
    assert r == {"ok": False, "err": "name ili query je obavezan"}


def test_not_found(skills):
    r = si.nt8_skill_load(H, {"name": "nope"})
    assert r["ok"] is False and r["err"] == "skill not found"
    assert r["query"] == "nope" and r["matches"] == []


def test_symlink_escape_rejected(skills, tmp_path):
    outside = tmp_path / "out"
    outside.mkdir()
    (outside / "SKILL.md").write_text("SECRET")
    try:
        os.symlink(str(outside), str(skills / "link"))
    except OSError:
        pytest.skip("no symlinks")
    r = si.nt8_skill_load(H, {"name": "link"})
    assert r["ok"] is False and "SECRET" not in str(r)


def test_max_chars_cap_and_clamp(skills):
    mk(skills, "big", "a" * 20000)
    r = si.nt8_skill_load(H, {"name": "big"})
    assert r["truncated"] and len(r["content"]) == 12000 and r["chars"] == 20000
    r = si.nt8_skill_load(H, {"name": "big", "max_chars": 5})
    assert len(r["content"]) == 1000
    r = si.nt8_skill_load(H, {"name": "big", "max_chars": 10**9})
    assert len(r["content"]) == 20000 and not r["truncated"]
    r = si.nt8_skill_load(H, {"name": "big", "max_chars": "junk"})
    assert len(r["content"]) == 12000
    r = si.nt8_skill_load(H, {"name": "big", "max_chars": 2000})
    assert len(r["content"]) == 2000


def test_file_list_skips_dirs_and_caps(skills):
    extra = {".git/x": "1", "node_modules/y": "1", "__pycache__/z": "1"}
    extra.update({"f/%03d.txt" % i: "" for i in range(210)})
    mk(skills, "many", "b", extra)
    r = si.nt8_skill_load(H, {"name": "many"})
    assert r["file_count"] == 200
    assert not any(f["path"].startswith((".git", "node_modules", "__pycache__")) for f in r["files"])


def test_query_via_skill_best(skills, monkeypatch):
    d = mk(skills, "beta", "BETA")
    monkeypatch.setattr(sm, "skill_best", lambda q, k=5: [
        {"name": "beta", "path": str(d / "SKILL.md")}])
    r = si.nt8_skill_load(H, {"query": "something"})
    assert r["ok"] and r["name"] == "beta" and r["matches"] == ["beta"]
    r = si.nt8_skill_load(H, {"q": "something"})
    assert r["ok"] and r["content"] == "BETA"


def test_query_match_outside_roots_rejected(skills, tmp_path, monkeypatch):
    out = tmp_path / "o"
    out.mkdir()
    (out / "SKILL.md").write_text("SECRET")
    monkeypatch.setattr(sm, "skill_best", lambda q, k=5: [
        {"name": "o", "path": str(out / "SKILL.md")}])
    r = si.nt8_skill_load(H, {"query": "o"})
    assert r["ok"] is False and r["matches"] == ["o"] and "SECRET" not in str(r)


def test_name_fallback_to_matching_name(skills, monkeypatch):
    d = mk(skills, "Gamma", "G")
    monkeypatch.setattr(sm, "skill_best", lambda q, k=5: [
        {"name": "other", "path": str(d / "SKILL.md")},
        {"name": "gamma", "path": str(d / "SKILL.md")}])
    r = si.nt8_skill_load(H, {"name": "gamma"})
    assert r["ok"] and r["name"] == "gamma"


def test_skill_best_exception_is_not_found(skills, monkeypatch):
    def boom(q, k=5):
        raise RuntimeError("x")
    monkeypatch.setattr(sm, "skill_best", boom)
    assert si.nt8_skill_load(H, {"query": "q"})["err"] == "skill not found"


def test_skillmem_import_error(skills, monkeypatch):
    monkeypatch.setitem(sys.modules, "gama_skillmem", None)
    r = si.nt8_skill_load(H, {"name": "a"})
    assert r["ok"] is False and r["err"].startswith("skillmem:")


def test_read_error(skills, monkeypatch):
    mk(skills, "rd", "x")
    import builtins
    real = builtins.open

    def fake(p, *a, **k):
        if str(p).endswith("SKILL.md"):
            raise OSError("denied")
        return real(p, *a, **k)
    monkeypatch.setattr(builtins, "open", fake)
    r = si.nt8_skill_load(H, {"name": "rd"})
    assert r["ok"] is False and r["err"].startswith("read: ")


def test_wrapper_delegates_with_live_harness(monkeypatch):
    seen = {}

    def fake(h, a):
        seen["h"], seen["a"] = h, a
        return {"ok": True, "sentinel": 1}
    monkeypatch.setattr(g, "_nt8_skill_load_core", fake)
    assert g._nt8_skill_load({"name": "z"}) == {"ok": True, "sentinel": 1}
    assert seen["h"] is sys.modules[g.__name__] and seen["a"] == {"name": "z"}


def test_wrapper_end_to_end(skills):
    mk(skills, "e2e", "E2E")
    r = g._nt8_skill_load({"name": "e2e"})
    assert r["ok"] and r["content"] == "E2E"
    assert g._nt8_skill_load(None)["ok"] is False
