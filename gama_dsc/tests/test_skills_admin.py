import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

import gama_skills_admin as sa


def _mk(root, name, content=None):
    d = root / name
    d.mkdir(parents=True, exist_ok=True)
    if content is not None:
        (d / "SKILL.md").write_text(content, encoding="utf-8")
    return d


def test_skill_dirs_order_and_dedupe(tmp_path, monkeypatch):
    home = tmp_path / "home"
    proj = tmp_path / "proj"
    env1 = tmp_path / "env1"
    home.mkdir()
    proj.mkdir()
    env1.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("GAMA_SKILLS_DIRS", os.pathsep.join([str(env1), str(env1), "/nonexistent/xyz"]))
    monkeypatch.setattr(os.path, "expanduser", lambda p: p.replace("~", str(home), 1) if p.startswith("~") else p)

    # create roots
    (proj / ".gama" / "skills").mkdir(parents=True)
    (proj / ".claude" / "skills").mkdir(parents=True)
    (home / ".gamacode" / "skills").mkdir(parents=True)
    (home / ".claude" / "skills").mkdir(parents=True)
    (home / ".agents" / "skills").mkdir(parents=True)

    dirs = sa.skill_dirs(cwd=str(proj))
    assert [s for s, _ in dirs] == ["project", "project", "user", "user", "user", "env"]
    assert [os.path.basename(os.path.dirname(p)) if os.path.basename(p) == "skills" else p for _, p in dirs][0] == ".gama"
    # nonexistent skipped
    assert all(os.path.isdir(p) for _, p in dirs)


def test_parse_frontmatter_ok():
    raw = "---\nname: demo-skill\ndescription: Does things\nmodel: gpt\nallowed-tools: [Read, Bash]\n---\n\n# Body\nDo it.\n"
    p = sa.parse_skill_md(raw)
    assert p["name"] == "demo-skill"
    assert p["description"] == "Does things"
    assert p["model"] == "gpt"
    assert p["tools"] == ["Read", "Bash"]
    assert "Do it." in p["body"]


def test_parse_name_hint_and_tools_key():
    raw = "---\ndescription: x\ntools: Read, Grep\n---\nbody\n"
    p = sa.parse_skill_md(raw, name_hint="foldername")
    assert p["name"] == "foldername"
    assert p["tools"] == ["Read", "Grep"]


def test_parse_missing_frontmatter_and_invalid():
    assert sa.parse_skill_md("# just markdown\nhello") is None
    assert sa.parse_skill_md("---\nname: bad/name\n---\nbody") is None
    assert sa.parse_skill_md("---\nname: ok\n---\n") is None  # empty body and description
    assert sa.parse_skill_md(None) is None


def test_list_priority_hidden_symlink_large(tmp_path, monkeypatch):
    home = tmp_path / "home"
    proj = tmp_path / "proj"
    home.mkdir()
    proj.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("GAMA_SKILLS_DIRS", raising=False)
    monkeypatch.setattr(os.path, "expanduser", lambda p: p.replace("~", str(home), 1) if p.startswith("~") else p)

    proot = proj / ".gama" / "skills"
    uroot = home / ".gamacode" / "skills"
    _mk(proot, "shared", "---\nname: shared\ndescription: project version\n---\nP")
    _mk(uroot, "shared", "---\nname: shared\ndescription: user version\n---\nU")
    _mk(uroot, "other", "---\nname: Other\ndescription: user other\n---\nO")
    _mk(uroot, ".hidden", "---\nname: hidden\ndescription: no\n---\nx")
    # symlink escape outside roots
    outside = tmp_path / "outside"
    _mk(outside, "escaped", "---\nname: escaped\ndescription: bad\n---\nx")
    os.symlink(str(outside / "escaped"), str(uroot / "escaped"))
    # large file
    _mk(uroot, "large", "---\nname: large\ndescription: big\n---\n" + "x" * (70 * 1024))
    # folder without SKILL.md
    (uroot / "empty").mkdir(parents=True)

    skills = sa.list_skills(cwd=str(proj))
    names = [s["name"] for s in skills]
    assert names == sorted(names, key=str.lower)
    by = {s["name"]: s for s in skills}
    assert "shared" in by and by["shared"]["description"] == "project version"
    assert by["shared"]["source"] == "project"
    assert by["Other"]["source"] == "user"
    assert "hidden" not in by and "escaped" not in by and "large" not in by
    assert all(s["enabled"] is True for s in skills)
    assert by["shared"]["bytes"] > 0


def test_get_case_insensitive(tmp_path, monkeypatch):
    home = tmp_path / "home"
    proj = tmp_path / "proj"
    home.mkdir()
    proj.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("GAMA_SKILLS_DIRS", raising=False)
    monkeypatch.setattr(os.path, "expanduser", lambda p: p.replace("~", str(home), 1) if p.startswith("~") else p)
    _mk(proj / ".gama" / "skills", "MySkill", "---\nname: MySkill\ndescription: d\nallowed-tools: Read\n---\nBody text")

    r = sa.get_skill("myskill", cwd=str(proj))
    assert r["ok"] is True
    assert r["name"] == "MySkill"
    assert r["body"] == "Body text"
    assert r["tools"] == ["Read"]
    assert sa.get_skill("nope", cwd=str(proj)) == {"ok": False, "err": "not found", "name": "nope"}


def test_create_roundtrip_overwrite_and_traversal(tmp_path, monkeypatch):
    home = tmp_path / "home"
    proj = tmp_path / "proj"
    home.mkdir()
    proj.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("GAMA_SKILLS_DIRS", raising=False)
    monkeypatch.setattr(os.path, "expanduser", lambda p: p.replace("~", str(home), 1) if p.startswith("~") else p)

    r = sa.create_skill("new-skill", "Do the thing", description="desc here", scope="user")
    assert r["ok"] is True
    assert r["scope"] == "user"
    assert os.path.isfile(r["path"])
    assert r["path"].startswith(str(home / ".gamacode" / "skills" / "new-skill"))
    g = sa.get_skill("NEW-SKILL")
    assert g["ok"] and g["body"] == "Do the thing" and g["description"] == "desc here"

    # refusal on existing without overwrite
    r2 = sa.create_skill("new-skill", "changed", description="d2", scope="user")
    assert r2["ok"] is False and "err" in r2
    # overwrite succeeds
    r3 = sa.create_skill("new-skill", "changed", description="d2", scope="user", overwrite=True)
    assert r3["ok"] is True
    assert sa.get_skill("new-skill")["body"] == "changed"

    # project scope
    rp = sa.create_skill("proj-skill", "project body", scope="project", cwd=str(proj))
    assert rp["ok"] and rp["path"].startswith(str(proj / ".gama" / "skills" / "proj-skill"))
    assert sa.get_skill("proj-skill", cwd=str(proj))["ok"]

    # traversal / invalid names
    for bad in ["../evil", "a/b", "..", ".", "", "x" * 65]:
        rr = sa.create_skill(bad, "b", scope="user")
        assert rr["ok"] is False


def test_delete_valid_and_refusals(tmp_path, monkeypatch):
    home = tmp_path / "home"
    proj = tmp_path / "proj"
    home.mkdir()
    proj.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("GAMA_SKILLS_DIRS", raising=False)
    monkeypatch.setattr(os.path, "expanduser", lambda p: p.replace("~", str(home), 1) if p.startswith("~") else p)

    r = sa.create_skill("delsk", "body", scope="user")
    assert r["ok"]
    d = sa.delete_skill("delsk", scope="user")
    assert d["ok"] is True
    assert not os.path.exists(r["path"])

    # project + default scope search
    rp = sa.create_skill("delsk2", "body", scope="project", cwd=str(proj))
    assert rp["ok"]
    dp = sa.delete_skill("delsk2", cwd=str(proj))
    assert dp["ok"] is True

    # not found
    assert sa.delete_skill("missing", cwd=str(proj))["ok"] is False
    # traversal
    assert sa.delete_skill("../x", scope="user")["ok"] is False
    # folder without SKILL.md refused
    _mk(home / ".gamacode" / "skills", "noskill")
    dn = sa.delete_skill("noskill", scope="user")
    assert dn["ok"] is False
    assert (home / ".gamacode" / "skills" / "noskill").exists()
    # symlink inside folder refused
    ext = tmp_path / "external.txt"
    ext.write_text("keep", encoding="utf-8")
    sd = _mk(home / ".gamacode" / "skills", "linked", "---\nname: linked\ndescription: d\n---\nx")
    os.symlink(str(ext), str(sd / "link.txt"))
    dl = sa.delete_skill("linked", scope="user")
    assert dl["ok"] is False
    assert ext.exists() and (sd / "SKILL.md").exists()
    # symlinked skill dir refused and target survives
    outside = _mk(tmp_path / "outside", "victim", "---\nname: victim\ndescription: d\n---\nx")
    os.symlink(str(outside), str(home / ".gamacode" / "skills" / "victim"))
    dv = sa.delete_skill("victim", scope="user")
    assert dv["ok"] is False
    assert (outside / "SKILL.md").exists()


def test_name_leading_dot_empty_and_symlink_root_refused(tmp_path, monkeypatch):
    import os
    home = tmp_path / "home"
    home.mkdir()
    proj = tmp_path / "proj"
    proj.mkdir()
    monkeypatch.setenv("HOME", str(home))
    # leading-dot names are invalid (would be skipped by list)
    r = sa.create_skill(".hidden", "body", description="d", scope="project", cwd=str(proj))
    assert r["ok"] is False
    # empty body + description rejected (would be invisible on parse)
    r2 = sa.create_skill("empty-skill", "   ", description="", scope="project", cwd=str(proj))
    assert r2["ok"] is False
    # symlinked .gama component must not be followed when writing
    outside = tmp_path / "outside"
    outside.mkdir()
    os.symlink(outside, proj / ".gama")
    r3 = sa.create_skill("esc-skill", "body", description="d", scope="project", cwd=str(proj))
    assert r3["ok"] is False and "symlink" in (r3.get("err") or "")
    assert not (outside / "skills" / "esc-skill").exists()
    # symlinked user .gamacode component refused for delete too
    real = tmp_path / "realskills"
    (real / "victim").mkdir(parents=True)
    (real / "victim" / "SKILL.md").write_text("---\nname: victim\ndescription: d\n---\nbody\n", encoding="utf-8")
    os.symlink(real, home / ".gamacode")
    r4 = sa.delete_skill("victim", scope="user")
    assert r4["ok"] is False
    assert (real / "victim" / "SKILL.md").exists()
