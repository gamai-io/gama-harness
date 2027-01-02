"""Batch 180: offline tests for gitignore-aware walking, code index, RAG context, lazy code mode."""
import os
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_core.integrations import path_ignore as pi  # noqa: E402


def _w(root, rel, text="x = 1\n"):
    p = Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def _rels(root, files):
    return sorted(os.path.relpath(f, str(root)).replace(os.sep, "/") for f in files)


# ---------------------------------------------------------------- path_ignore
def test_root_gitignore_basic(tmp_path):
    _w(tmp_path, ".gitignore", "*.log\nsecret.py\n# comment\n\n")
    _w(tmp_path, "a.py")
    _w(tmp_path, "secret.py")
    _w(tmp_path, "sub/secret.py")
    _w(tmp_path, "sub/b.py")
    _w(tmp_path, "debug.log")
    got = _rels(tmp_path, pi.walk_files(tmp_path))
    assert got == ["a.py", "sub/b.py"]


def test_nested_gitignore_scoped(tmp_path):
    _w(tmp_path, "sub/.gitignore", "hide.py\n")
    _w(tmp_path, "sub/hide.py")
    _w(tmp_path, "sub/show.py")
    _w(tmp_path, "other/hide.py")
    got = _rels(tmp_path, pi.walk_files(tmp_path))
    assert "sub/hide.py" not in got
    assert "sub/show.py" in got
    assert "other/hide.py" in got


def test_negation(tmp_path):
    _w(tmp_path, ".gitignore", "*.txt\n!keep.txt\n")
    _w(tmp_path, "drop.txt")
    _w(tmp_path, "keep.txt")
    got = _rels(tmp_path, pi.walk_files(tmp_path))
    assert got == ["keep.txt"]


def test_nested_negation_keeps(tmp_path):
    _w(tmp_path, ".gitignore", "*.py\n")
    _w(tmp_path, "sub/.gitignore", "!keep.py\n")
    _w(tmp_path, "sub/keep.py")
    _w(tmp_path, "sub/other.py")
    got = _rels(tmp_path, pi.walk_files(tmp_path))
    assert got == ["sub/keep.py"]


def test_dir_only_rule(tmp_path):
    _w(tmp_path, ".gitignore", "cache/\n")
    _w(tmp_path, "cache/a.py")
    _w(tmp_path, "x/cache/b.py")
    _w(tmp_path, "keep.py")
    assert _rels(tmp_path, pi.walk_files(tmp_path)) == ["keep.py"]
    # a *file* named cache is not matched by a dir-only rule
    _w(tmp_path, "y/cache", "data")
    assert "y/cache" in _rels(tmp_path, pi.walk_files(tmp_path))
    rules = pi.parse_gitignore(str(tmp_path / ".gitignore"))
    assert pi.is_ignored("cache", True, rules)
    assert not pi.is_ignored("cache", False, rules)


def test_anchored_rule(tmp_path):
    _w(tmp_path, ".gitignore", "/top.py\n")
    _w(tmp_path, "top.py")
    _w(tmp_path, "sub/top.py")
    assert _rels(tmp_path, pi.walk_files(tmp_path)) == ["sub/top.py"]


def test_skip_dirs_and_hidden(tmp_path):
    _w(tmp_path, "node_modules/m.py")
    _w(tmp_path, ".hidden/h.py")
    _w(tmp_path, "ok/a.py")
    _w(tmp_path, ".dot.py")
    got = _rels(tmp_path, pi.walk_files(tmp_path, skip_dirs={"node_modules"}))
    assert got == [".dot.py", "ok/a.py"]
    got2 = _rels(tmp_path, pi.walk_files(tmp_path, skip_dirs={"node_modules"},
                                         skip_hidden_files=True))
    assert got2 == ["ok/a.py"]


def test_gitignore_file_itself_excluded_and_exts(tmp_path):
    _w(tmp_path, ".gitignore", "zzz\n")
    _w(tmp_path, "a.py")
    _w(tmp_path, "b.md")
    assert _rels(tmp_path, pi.walk_files(tmp_path, exts=(".py",))) == ["a.py"]
    assert ".gitignore" not in _rels(tmp_path, pi.walk_files(tmp_path))


def test_use_gitignore_false(tmp_path):
    _w(tmp_path, ".gitignore", "a.py\n")
    _w(tmp_path, "a.py")
    assert _rels(tmp_path, pi.walk_files(tmp_path, use_gitignore=False)) == ["a.py"]


def test_max_files_cap(tmp_path):
    for i in range(6):
        _w(tmp_path, "f%d.py" % i)
    assert len(pi.walk_files(tmp_path, max_files=3)) == 3
    assert len(pi.walk_files(tmp_path, max_files=0)) == 6


def test_malformed_ignore_safe(tmp_path):
    (tmp_path / ".gitignore").write_bytes(b"[unclosed\n\\\n!\n/\n***\n\xff\xfe bad\n[z-a]\n")
    _w(tmp_path, "a.py")
    got = pi.walk_files(tmp_path)  # must not raise
    assert isinstance(got, list)
    assert pi.parse_gitignore(str(tmp_path / "missing")) == []
    assert pi.walk_files(tmp_path / "nonexistent") == []
    assert pi.is_ignored("", False, []) is False


# ---------------------------------------------------------------- codeindex
@pytest.fixture
def ci(tmp_path, monkeypatch):
    import gama_codeindex
    monkeypatch.setenv("GAMA_CODEINDEX_MODE", "lexical")
    monkeypatch.delenv("GAMA_CODEINDEX_MAX_FILES", raising=False)
    monkeypatch.setattr(gama_codeindex, "DB_PATH", str(tmp_path / "ci.db"))
    monkeypatch.setattr(gama_codeindex, "_probe_embed", lambda url=None: None)
    return gama_codeindex


def test_codeindex_iter_files_gitignore(ci, tmp_path):
    proj = tmp_path / "proj"
    _w(proj, ".gitignore", "gen/\n*.tmp.py\n")
    _w(proj, "gen/g.py")
    _w(proj, "a.tmp.py")
    _w(proj, "a.py")
    _w(proj, "sub/.gitignore", "local.py\n!keep.py\n")
    _w(proj, "sub/local.py")
    _w(proj, "sub/keep.py")
    got = _rels(proj, ci._iter_files(str(proj)))
    assert got == ["a.py", "sub/keep.py"]


def test_codeindex_nested_negation(ci, tmp_path):
    proj = tmp_path / "p2"
    _w(proj, ".gitignore", "*.py\n")
    _w(proj, "sub/.gitignore", "!keep.py\n")
    _w(proj, "sub/keep.py")
    _w(proj, "sub/no.py")
    assert _rels(proj, ci._iter_files(str(proj))) == ["sub/keep.py"]


def test_codeindex_stats_after_delete(ci, tmp_path):
    proj = tmp_path / "p3"
    a = _w(proj, "a.py", "def alpha():\n    return 1\n")
    _w(proj, "b.py", "def beta():\n    return 2\n")
    r = ci.index_repo(str(proj), db_path=ci.DB_PATH)
    assert r["ok"] and r["files"] == 2
    s = ci.stats(ci.DB_PATH)
    assert s["ok"] and s["files"] == 2
    assert s["indexed_at"] > 0
    assert s["age_s"] is not None and s["age_s"] >= 0
    assert s["missing_on_disk"] == 0
    assert s["root"] == os.path.abspath(str(proj))
    a.unlink()
    s2 = ci.stats(ci.DB_PATH)
    assert s2["missing_on_disk"] == 1


def test_codeindex_stats_missing_db(ci, tmp_path):
    s = ci.stats(str(tmp_path / "nodb.db"))
    assert s["ok"] and s["chunks"] == 0 and s["age_s"] is None
    assert s["missing_on_disk"] == 0 and s["root"] == ""


def test_codeindex_env_cap(ci, tmp_path, monkeypatch):
    proj = tmp_path / "p4"
    for i in range(4):
        _w(proj, "f%d.py" % i)
    monkeypatch.setenv("GAMA_CODEINDEX_MAX_FILES", "2")
    assert len(ci._iter_files(str(proj))) == 2
    assert len(ci._iter_files(str(proj), 3)) == 3
    monkeypatch.setenv("GAMA_CODEINDEX_MAX_FILES", "0")
    assert len(ci._iter_files(str(proj))) == 4


# ---------------------------------------------------------------- code_map
def _cm_build(proj):
    from gama_core.integrations import code_map
    return code_map, code_map.code_index_build(str(proj), force=True)


def test_code_map_ignores_gitignored(tmp_path, monkeypatch):
    monkeypatch.delenv("GAMA_CODEINDEX_MAX_FILES", raising=False)
    monkeypatch.delenv("GAMA_CODE_INDEX_MAX_FILES", raising=False)
    proj = tmp_path / "cm1"
    _w(proj, ".gitignore", "ignored.py\n")
    _w(proj, "ignored.py", "def ghost():\n    pass\n")
    _w(proj, "real.py", "def real_fn():\n    pass\n")
    cm, res = _cm_build(proj)
    assert res["ok"]
    paths = [f["path"] for f in res["files"]]
    assert "real.py" in paths and "ignored.py" not in paths
    names = [s["name"] for s in res["symbols"]]
    assert "real_fn" in names and "ghost" not in names


def test_code_map_env_cap(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_CODEINDEX_MAX_FILES", "2")
    proj = tmp_path / "cm2"
    for i in range(5):
        _w(proj, "m%d.py" % i, "def f%d():\n    pass\n" % i)
    cm, res = _cm_build(proj)
    assert res["ok"]
    assert len(res["files"]) == 2
    assert res["capped"] is True


# ---------------------------------------------------------------- rag_hybrid
@pytest.fixture
def rag(monkeypatch):
    import gama_rag_hybrid as rh
    monkeypatch.setattr(rh, "embed_search", lambda *a, **k: [])
    return rh


def test_rag_iter_docs_skips_ignored(rag, tmp_path):
    _w(tmp_path, ".gitignore", "secret.md\nbuilt/\n")
    _w(tmp_path, "secret.md", "needle in ignored\n")
    _w(tmp_path, "built/x.md", "needle built\n")
    _w(tmp_path, "docs/ok.md", "needle visible\n")
    paths = {os.path.relpath(d["path"], str(tmp_path)) for d in rag._iter_docs(str(tmp_path))}
    assert paths == {os.path.join("docs", "ok.md")}


def test_rag_auto_context_compact_bounded(rag, tmp_path):
    for i in range(10):
        _w(tmp_path, "d%d.md" % i, ("needle %d " % i) + "word " * 100 + "\n")
    r = rag.auto_context("needle", path=str(tmp_path), k=5, max_chars=200)
    assert r["ok"] is True
    assert isinstance(r["text"], str) and r["text"]
    assert len(r["text"]) <= 200
    assert "needle" in r["text"]
    full = rag.auto_context("needle", path=str(tmp_path), k=3, max_chars=4000)
    assert full["ok"] and full["text"].count("\n") <= 2
    assert ".md:" in full["text"]


def test_rag_auto_context_empty_query_failopen(rag, tmp_path):
    r = rag.auto_context("", path=str(tmp_path))
    assert r["ok"] is False and r["text"] == ""


# ---------------------------------------------------------------- code_index tool
def test_code_index_tool_context_fake_rag(tmp_path, monkeypatch):
    import gama_rag_hybrid as rh
    from gama_core.tools import code_index as tool
    monkeypatch.setattr(rh, "auto_context", lambda q, path=None, k=5, max_chars=4000: {
        "ok": True, "text": "f.py:1: hello", "results": [], "modes": ["bm25"], "root": str(path)})
    h = types.SimpleNamespace(_default_tool_cwd=lambda: str(tmp_path))
    out = tool._code_index(h, {"action": "context", "query": "hello"})
    assert out["ok"] and out["text"] == "f.py:1: hello"


def test_code_index_tool_context_real(tmp_path, monkeypatch):
    import gama_rag_hybrid as rh
    from gama_core.tools import code_index as tool
    monkeypatch.setattr(rh, "embed_search", lambda *a, **k: [])
    _w(tmp_path, "notes.md", "the zebrafish pipeline lives here\n")
    h = types.SimpleNamespace(_default_tool_cwd=lambda: str(tmp_path))
    out = tool._code_index(h, {"action": "context", "query": "zebrafish", "path": str(tmp_path)})
    assert out["ok"] and "zebrafish" in out["text"]
    bad = tool._code_index(h, {"action": "context", "query": "  "})
    assert bad["ok"] is False


# ---------------------------------------------------------------- code mode
import gama_code_mode as cm  # noqa: E402


def _tool(name, desc=""):
    return {"type": "function", "function": {
        "name": name, "description": desc,
        "parameters": {"type": "object", "properties": {"q": {"type": "string"}},
                       "required": ["q"]}}}


def _catalog(n=40):
    tools = [_tool(nm, "core " + nm) for nm in cm._CORE_TOOLS[:6]]
    tools += [_tool("zz_tool_%02d" % i, "filler tool number %d" % i) for i in range(n - len(tools))]
    tools.append(_tool("kubernetes_deploy", "deploy manifests to a cluster"))
    return tools


def test_rank_tools_deterministic():
    tools = _catalog()
    r = cm.rank_tools(tools, "kubernetes deploy", k=3)
    assert r[0]["function"]["name"] == "kubernetes_deploy"
    assert r == cm.rank_tools(tools, "kubernetes deploy", k=3)
    assert cm.rank_tools(tools, "", k=3) == []
    assert cm.rank_tools(tools, "kubernetes", k=0) == []
    assert cm.rank_tools(None, "x") == []


def test_search_tools_signatures():
    lines = cm.search_tools(_catalog(), "kubernetes", k=2)
    assert lines and lines[0].startswith("kubernetes_deploy(")
    assert len(lines) <= 2
    assert cm.search_tools(_catalog(), "   ") == []
    assert cm.search_tools(_catalog(), "qqqnomatch") == []


def test_lazy_catalog_large_pins_and_lists_names():
    tools = _catalog(40)
    txt = cm.lazy_catalog(tools, "deploy kubernetes", pinned_k=12)
    assert "Pinned tools" in txt
    assert "search_tools" in txt
    head, _, tail = txt.partition("Other tools")
    assert "kubernetes_deploy(" in head  # ranked into pinned
    assert "fs_read(" in head  # core pinned
    assert "zz_tool_30" in tail and "zz_tool_30(" not in txt
    assert head.count("\n") <= 13


def test_lazy_catalog_empty_falls_back():
    assert cm.lazy_catalog([], "x") == cm.signatures([])


def test_build_messages_small_unchanged(monkeypatch):
    monkeypatch.delenv("GAMA_CODE_MODE_LAZY", raising=False)
    tools = [_tool("fs_read"), _tool("fs_write")]
    sysmsg = cm.build_messages("goal", tools)[0]["content"]
    assert cm.signatures(tools) in sysmsg
    assert "Pinned tools" not in sysmsg
    assert "search_tools" not in sysmsg


def test_build_messages_large_lazy(monkeypatch):
    monkeypatch.delenv("GAMA_CODE_MODE_LAZY", raising=False)
    msgs = cm.build_messages("deploy kubernetes", _catalog(40))
    sysmsg = msgs[0]["content"]
    assert "Pinned tools" in sysmsg and "search_tools('upit')" in sysmsg
    assert msgs[1] == {"role": "user", "content": "deploy kubernetes"}


@pytest.mark.parametrize("val", ["0", "off", "false", "no"])
def test_lazy_env_off(monkeypatch, val):
    monkeypatch.setenv("GAMA_CODE_MODE_LAZY", val)
    sysmsg = cm.build_messages("g", _catalog(40))[0]["content"]
    assert "Pinned tools" not in sysmsg
    assert "zz_tool_30(" in sysmsg


@pytest.mark.parametrize("val", ["1", "on", "true"])
def test_lazy_env_on_small(monkeypatch, val):
    monkeypatch.setenv("GAMA_CODE_MODE_LAZY", val)
    sysmsg = cm.build_messages("g", [_tool("fs_read"), _tool("fs_write")])[0]["content"]
    assert "Pinned tools" in sysmsg


def test_run_search_tools_no_callback():
    tools = _catalog(30)
    allowed = {t["function"]["name"] for t in tools}
    seen = []

    def call(name, args):
        seen.append(name)
        return {"ok": True}

    r = cm.run("print(search_tools('kubernetes'))", allowed, call, tools=tools)
    assert r["ok"], r
    assert "kubernetes_deploy" in r["output"]
    assert seen == [] and r["calls"] == []


def test_run_search_tools_without_tools_is_empty():
    seen = []
    r = cm.run("x = search_tools('anything')\nprint(len(x))", {"fs_read"},
               lambda n, a: seen.append(n) or {"ok": True})
    assert r["ok"] and r["output"].strip() == "0" and seen == []


def test_validate_search_tools_not_counted():
    ok, err, used = cm.validate("a = search_tools('x')\nfs_read(q='a')", {"fs_read"})
    assert ok and err == ""
    assert used == ["fs_read"]
    many = "\n".join("search_tools('x')" for _ in range(cm.MAX_TOOL_CALLS + 5))
    ok2, _, used2 = cm.validate(many, {"fs_read"})
    assert ok2 and used2 == []
    ok3, err3, _ = cm.validate("nope_tool()", {"fs_read"})
    assert not ok3 and "nepoznata" in err3


# ---------------------------------------------------- batch 180 P1 regressions
def test_code_map_repo_map_non_git_honors_gitignore(tmp_path, monkeypatch):
    from gama_core.integrations import code_map
    proj = tmp_path / "nogit"
    _w(proj, ".gitignore", "ignored.py\n")
    _w(proj, "ignored.py", "def ghost():\n    pass\n")
    _w(proj, "real.py", "def real_fn():\n    pass\n")
    monkeypatch.setattr(code_map, "CODE_INDEX_DIR", str(tmp_path / "idx"))
    txt = code_map.code_repo_map(str(proj), query="real_fn")
    assert "real.py" in txt
    assert "ignored.py" not in txt


def test_code_map_cache_invalidates_env_cap_and_gitignore(tmp_path, monkeypatch):
    from gama_core.integrations import code_map
    monkeypatch.setattr(code_map, "CODE_INDEX_DIR", str(tmp_path / "idx2"))
    monkeypatch.delenv("GAMA_CODEINDEX_MAX_FILES", raising=False)
    monkeypatch.delenv("GAMA_CODE_INDEX_MAX_FILES", raising=False)
    proj = tmp_path / "cacheproj"
    _w(proj, "a.py", "def aa():\n    pass\n")
    _w(proj, "b.py", "def bb():\n    pass\n")
    r1 = code_map.code_index_build(str(proj), force=True)
    assert r1["ok"] and len(r1["files"]) == 2
    r2 = code_map.code_index_build(str(proj))
    assert r2["ok"] and r2.get("cached") is True
    monkeypatch.setenv("GAMA_CODEINDEX_MAX_FILES", "1")
    r3 = code_map.code_index_build(str(proj))
    assert r3["ok"] and r3.get("cached") is not True
    assert len(r3["files"]) == 1 and r3["capped"] is True
    monkeypatch.delenv("GAMA_CODEINDEX_MAX_FILES", raising=False)
    r4 = code_map.code_index_build(str(proj))
    assert r4["ok"] and len(r4["files"]) == 2
    _w(proj, ".gitignore", "b.py\n")
    r5 = code_map.code_index_build(str(proj))
    assert r5["ok"] and r5.get("cached") is not True
    assert [f["path"] for f in r5["files"]] == ["a.py"]


def test_code_map_cache_invalidates_on_file_delete(tmp_path, monkeypatch):
    from gama_core.integrations import code_map
    monkeypatch.setattr(code_map, "CODE_INDEX_DIR", str(tmp_path / "idx3"))
    monkeypatch.delenv("GAMA_CODEINDEX_MAX_FILES", raising=False)
    monkeypatch.delenv("GAMA_CODE_INDEX_MAX_FILES", raising=False)
    proj = tmp_path / "delproj"
    _w(proj, "a.py", "def aa():\n    pass\n")
    _w(proj, "b.py", "def bb():\n    pass\n")
    r1 = code_map.code_index_build(str(proj), force=True)
    assert sorted(f["path"] for f in r1["files"]) == ["a.py", "b.py"]
    (proj / "b.py").unlink()
    r2 = code_map.code_index_build(str(proj))
    assert r2["ok"] and r2.get("cached") is not True
    assert [f["path"] for f in r2["files"]] == ["a.py"]
    assert "bb" not in {s["name"] for s in r2["symbols"]}
