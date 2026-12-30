import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import gama_agent_defs as gad


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


# ---------- agent_dirs ----------

def test_agent_dirs_priority_dedupe_home_cwd_env(tmp_path, monkeypatch):
    home = tmp_path / "home"
    cwd = tmp_path / "proj"
    envdir = tmp_path / "envagents"
    for p in (home / ".gamacode" / "agents", home / ".claude" / "agents",
              cwd / ".gama" / "agents", cwd / ".claude" / "agents", envdir):
        p.mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    # env dir duplicated via symlink + same real path as user dir -> dedupe
    dup = tmp_path / "dup_agents"
    os.symlink(str(envdir), str(dup))
    monkeypatch.setenv("GAMA_AGENTS_DIRS", os.pathsep.join([str(envdir), str(dup), str(tmp_path / "missing")]))

    dirs = gad.agent_dirs(str(cwd))
    sources = [s for s, _ in dirs]
    paths = [os.path.realpath(p) for _, p in dirs]
    assert sources == ["project", "project", "user", "user", "env"], dirs
    assert paths == [os.path.realpath(str(cwd / ".gama" / "agents")),
                     os.path.realpath(str(cwd / ".claude" / "agents")),
                     os.path.realpath(str(home / ".gamacode" / "agents")),
                     os.path.realpath(str(home / ".claude" / "agents")),
                     os.path.realpath(str(envdir))]


def test_agent_dirs_cwd_none_uses_getcwd_and_skips_files(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    proj = tmp_path / "cwd"
    (proj / ".gama" / "agents").mkdir(parents=True)
    afile = tmp_path / "afile"
    afile.write_text("x", encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("GAMA_AGENTS_DIRS", os.pathsep.join([str(afile), ""]))
    monkeypatch.chdir(proj)
    dirs = gad.agent_dirs()
    assert dirs == [("project", str(proj / ".gama" / "agents"))]


# ---------- parse_agent_md ----------

def test_parse_frontmatter_basic_and_aliases():
    raw = (
        "---\n"
        "name: reviewer\n"
        "description: Review code changes carefully\n"
        "tools: Read, Grep Bash\n"
        "model: claude-sonnet-4\n"
        "---\n"
        "# Reviewer\n\n"
        "You review code.\n"
    )
    a = gad.parse_agent_md(raw)
    assert a["type"] == "reviewer"
    assert a["name"] == "reviewer"
    assert a["description"] == "Review code changes carefully"
    assert a["tools"] == ["Read", "Grep", "Bash"]
    assert a["model"] == "claude-sonnet-4"
    assert a["prompt"] == "# Reviewer\n\nYou review code."

    for alias in ("use", "when-to-use", "when_to_use"):
        a2 = gad.parse_agent_md("---\nname: x\n%s: Do things\n---\nBody\n" % alias)
        assert a2["description"] == "Do things"


def test_parse_tools_json_list_and_default():
    a = gad.parse_agent_md(
        '---\nname: t1\nallowed-tools: ["Read", "Bash"]\n---\nPrompt body\n'
    )
    assert a["tools"] == ["Read", "Bash"]
    a = gad.parse_agent_md("---\nname: t2\ntools: '*'\n---\nPrompt body\n")
    assert a["tools"] == ["*"]
    a = gad.parse_agent_md('---\nname: t3\ntools: "*"\n---\nPrompt body\n')
    assert a["tools"] == ["*"]
    a = gad.parse_agent_md("---\nname: t4\n---\nPrompt body\n")
    assert a["tools"] == gad.READONLY_DEFAULT_TOOLS
    a = gad.parse_agent_md("---\nname: t5\ntools: [Read, Grep]\n---\nBody\n")
    assert a["tools"] == ["Read", "Grep"]


def test_parse_missing_frontmatter_derives_description_and_name():
    raw = "\n# Title heading\n\n  This agent does the thing.  \nMore text\n"
    a = gad.parse_agent_md(raw, name_hint="helper")
    assert a["type"] == "helper"
    assert a["name"] == "helper"
    assert a["description"] == "This agent does the thing."
    assert a["prompt"].startswith("# Title heading")
    assert "model" not in a

    long_desc = "A" * 250
    a = gad.parse_agent_md(long_desc + "\n", name_hint="longone")
    assert len(a["description"]) <= 160
    assert a["description"] == "A" * 160

    # prompt from frontmatter when body empty
    a = gad.parse_agent_md("---\nname: p1\nprompt: Use this prompt\n---\n", name_hint="")
    assert a["prompt"] == "Use this prompt"
    assert a["type"] == "p1"


def test_parse_invalid_name_and_empty_prompt():
    assert gad.parse_agent_md("---\nname: bad name!\n---\nBody\n") is None
    assert gad.parse_agent_md("---\nname: %s\n---\nBody\n" % ("a" * 61)) is None
    assert gad.parse_agent_md("---\nname: ok\n---\n") is None
    assert gad.parse_agent_md("", name_hint="hint") is None
    assert gad.parse_agent_md("only body", name_hint="") is None
    # dots/colons/dashes valid
    a = gad.parse_agent_md("---\nname: ns:file-1_x.y\n---\nBody\n")
    assert a["type"] == "ns:file-1_x.y"


# ---------- load_agents ----------

def test_load_agents_recursive_namespace_and_frontmatter_name(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("GAMA_AGENTS_DIRS", raising=False)
    proj = tmp_path / "proj"
    base = proj / ".gama" / "agents"
    _write(base / "flat.md", "---\ndescription: flat agent\n---\nFlat prompt\n")
    _write(base / "team" / "sub.md", "---\ndescription: sub agent\n---\nSub prompt\n")
    _write(base / "team" / "deep" / "x.md", "---\ndescription: deep agent\n---\nDeep prompt\n")
    _write(base / "team" / "named.md", "---\nname: custom-name\ndescription: named\n---\nNamed prompt\n")
    _write(base / "team" / "deep" / "too" / "deep.md", "---\ndescription: too deep\n---\nNope\n")
    _write(base / "notmd.txt", "---\nname: txt\n---\nBody\n")

    agents = gad.load_agents(str(proj))
    names = sorted(a["name"] for a in agents)
    assert names == ["custom-name", "flat", "team:deep:x", "team:sub"]
    by = {a["name"]: a for a in agents}
    assert by["flat"]["type"] == "flat"
    assert by["flat"]["source"] == "project"
    assert by["flat"]["custom"] is True
    assert os.path.isfile(by["flat"]["path"])
    assert by["team:sub"]["prompt"] == "Sub prompt"
    assert by["custom-name"]["description"] == "named"
    # sorted by name
    assert [a["name"] for a in agents] == names


def test_load_agents_invalid_frontmatter_name_falls_back_to_filename(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("GAMA_AGENTS_DIRS", raising=False)
    proj = tmp_path / "proj"
    base = proj / ".claude" / "agents"
    _write(base / "goodfile.md", "---\nname: bad name!\ndescription: d\n---\nBody\n")
    agents = gad.load_agents(str(proj))
    assert [a["name"] for a in agents] == ["goodfile"]


def test_project_overrides_user_overrides_env(tmp_path, monkeypatch):
    home = tmp_path / "home"
    envdir = tmp_path / "envdir"
    cwd = tmp_path / "proj"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("GAMA_AGENTS_DIRS", str(envdir))
    _write(envdir / "shared.md", "---\ndescription: env version\n---\nEnv prompt\n")
    _write(envdir / "onlyenv.md", "---\ndescription: env only\n---\nEnv only\n")
    _write(home / ".claude" / "agents" / "shared.md", "---\ndescription: user version\n---\nUser prompt\n")
    _write(cwd / ".gama" / "agents" / "shared.md", "---\ndescription: project version\n---\nProject prompt\n")
    agents = gad.load_agents(str(cwd))
    by = {a["name"]: a for a in agents}
    assert by["shared"]["description"] == "project version"
    assert by["shared"]["prompt"] == "Project prompt"
    assert by["shared"]["source"] == "project"
    assert by["onlyenv"]["source"] == "env"
    assert len([a for a in agents if a["name"] == "shared"]) == 1


def test_load_agents_skips_hidden_large_symlink_escape(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("GAMA_AGENTS_DIRS", raising=False)
    proj = tmp_path / "proj"
    base = proj / ".gama" / "agents"
    base.mkdir(parents=True)
    _write(base / ".hidden.md", "---\ndescription: hidden\n---\nBody\n")
    _write(base / ".hiddendir" / "x.md", "---\ndescription: hiddendir\n---\nBody\n")
    _write(base / "__pycache__" / "x.md", "---\ndescription: cache\n---\nBody\n")
    _write(base / ".git" / "x.md", "---\ndescription: git\n---\nBody\n")
    _write(base / "node_modules" / "x.md", "---\ndescription: nm\n---\nBody\n")
    _write(base / "big.md", "---\ndescription: big\n---\n" + ("x" * (64 * 1024 + 10)))
    _write(base / "ok.md", "---\ndescription: ok\n---\nOK body\n")

    outside = tmp_path / "outside"
    _write(outside / "esc.md", "---\ndescription: escape file\n---\nEsc\n")
    _write(outside / "sub" / "esc2.md", "---\ndescription: escape dir\n---\nEsc2\n")
    os.symlink(str(outside / "esc.md"), str(base / "link-escape.md"))
    os.symlink(str(outside / "sub"), str(base / "linkdir-escape"))

    agents = gad.load_agents(str(proj))
    assert [a["name"] for a in agents] == ["ok"]


def test_load_agents_malformed_fail_open_and_file_cap(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("GAMA_AGENTS_DIRS", raising=False)
    proj = tmp_path / "proj"
    base = proj / ".gama" / "agents"
    _write(base / "badbinary.md", "---\nname: x\n---\n\x00\x01body\n")
    for i in range(120):
        _write(base / ("a%03d.md" % i), "---\ndescription: n%d\n---\nPrompt %d\n" % (i, i))
    agents = gad.load_agents(str(proj))
    assert len(agents) == 100
    assert isinstance(agents, list)


# ---------- lookup ----------

def test_lookup_case_insensitive(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("GAMA_AGENTS_DIRS", raising=False)
    proj = tmp_path / "proj"
    _write(proj / ".gama" / "agents" / "Reviewer.md", "---\ndescription: r\n---\nReview.\n")
    a = gad.lookup("REVIEWER", str(proj))
    assert a is not None and a["name"] == "Reviewer"
    assert gad.lookup("missing", str(proj)) is None
    assert gad.lookup("", str(proj)) is None


# ---------- as_agent_types ----------

def test_as_agent_types_shape_and_prompt_truncation(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("GAMA_AGENTS_DIRS", raising=False)
    proj = tmp_path / "proj"
    base = proj / ".gama" / "agents"
    _write(base / "one.md", "---\ndescription: first\ntools: Read, Grep\nmodel: m1\n---\n" + ("p" * 9000))
    _write(base / "two.md", "---\ndescription: second\n---\nShort prompt\n")

    types = gad.as_agent_types(str(proj))
    assert isinstance(types, list)
    by = {t["type"]: t for t in types}
    assert set(by) == {"one", "two"}
    one = by["one"]
    assert one["tools"] == ["Read", "Grep"]
    assert one["use"] == "first"
    assert one["model"] == "m1"
    assert len(one["prompt"]) == 8000
    assert one["source"] == "project"
    assert one["custom"] is True
    two = by["two"]
    assert "model" not in two
    assert two["tools"] == gad.READONLY_DEFAULT_TOOLS
    assert two["use"] == "second"
    assert two["prompt"] == "Short prompt"
