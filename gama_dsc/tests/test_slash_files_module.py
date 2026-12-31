"""Offline characterization tests for gama_slash_files.slash_files and harness wrapper g._slash_files."""
import os
import re
import types

import pytest

import gama_slash_files as sf
import gama_harness as g


def _parse(raw):
    """Stub md parser: first line 'desc: X', optional 'k=v' header lines before '---'."""
    meta = {}
    body = raw
    desc = ""
    if raw.startswith("---\n") and "\n---\n" in raw[4:]:
        head, body = raw[4:].split("\n---\n", 1)
        for line in head.splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
        desc = meta.get("description", "")
    return desc, body.strip(), meta


def _ns(dirs, max_bytes=1000, max_files=100, parse=_parse, **kw):
    calls = []

    def search():
        calls.append(1)
        return dirs() if callable(dirs) else dirs

    ns = types.SimpleNamespace(
        _SLASH_MAX_BYTES=max_bytes,
        _SLASH_MAX_FILES=max_files,
        _slash_parse_md=parse,
        _slash_search_dirs=search,
        os=os,
        re=re,
    )
    for k, v in kw.items():
        setattr(ns, k, v)
    ns.calls = calls
    return ns


def _w(p, text="hello", mode="w"):
    p.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(text, bytes):
        p.write_bytes(text)
    else:
        p.write_text(text, encoding="utf-8")
    return p


def test_basic_shape(tmp_path):
    p = _w(tmp_path / "a.md", "---\ndescription: Do A\n---\nbody here\n")
    out = sf.slash_files(_ns([("user", str(tmp_path))]))
    assert out == {"a": {"name": "a", "description": "Do A", "body": "body here",
                         "source": "user", "path": str(p)}}


def test_no_dirs_returns_empty_dict(tmp_path):
    assert sf.slash_files(_ns([])) == {}


def test_missing_none_and_file_bases_skipped(tmp_path):
    f = _w(tmp_path / "notdir", "x")
    out = sf.slash_files(_ns([("a", None), ("b", ""), ("c", str(tmp_path / "nope")), ("d", str(f))]))
    assert out == {}


def test_non_md_hidden_and_dirs_ignored(tmp_path):
    _w(tmp_path / "a.txt", "x")
    _w(tmp_path / ".hid.md", "x")
    _w(tmp_path / ".hiddir" / "b.md", "x")
    _w(tmp_path / "node_modules" / "c.md", "x")
    _w(tmp_path / "__pycache__" / "d.md", "x")
    _w(tmp_path / "ok.md", "x")
    out = sf.slash_files(_ns([("p", str(tmp_path))]))
    assert list(out) == ["ok"]


def test_namespacing_and_depth_limit(tmp_path):
    _w(tmp_path / "sub" / "x.md", "x")
    _w(tmp_path / "sub" / "deep" / "y.md", "y")
    _w(tmp_path / "sub" / "deep" / "deeper" / "z.md", "z")
    _w(tmp_path / "sub" / "deep" / "deeper" / "more" / "w.md", "w")
    out = sf.slash_files(_ns([("p", str(tmp_path))]))
    # depth >= 2 stops descending but files at depth 2 are still included
    assert set(out) == {"sub:x", "sub:deep:y", "sub:deep:deeper:z"}


def test_invalid_names_skipped(tmp_path):
    _w(tmp_path / "bad name.md", "x")
    _w(tmp_path / "bad@.md", "x")
    _w(tmp_path / ("a" * 81 + ".md"), "x")
    _w(tmp_path / ("b" * 80 + ".md"), "x")
    _w(tmp_path / "good-1_2.x.md", "x")
    out = sf.slash_files(_ns([("p", str(tmp_path))]))
    assert set(out) == {"b" * 80, "good-1_2.x"}


def test_first_source_wins_on_duplicates(tmp_path):
    a, b = tmp_path / "A", tmp_path / "B"
    _w(a / "c.md", "---\ndescription: from A\n---\nA")
    _w(b / "c.md", "---\ndescription: from B\n---\nB")
    _w(b / "d.md", "D")
    out = sf.slash_files(_ns([("install", str(a)), ("user", str(b))]))
    assert out["c"]["source"] == "install" and out["c"]["description"] == "from A"
    assert out["d"]["source"] == "user"


def test_max_files_limit(tmp_path):
    for n in "abcde":
        _w(tmp_path / f"{n}.md", n)
    out = sf.slash_files(_ns([("p", str(tmp_path))], max_files=3))
    assert list(out) == ["a", "b", "c"]


def test_max_files_zero(tmp_path):
    _w(tmp_path / "a.md", "a")
    assert sf.slash_files(_ns([("p", str(tmp_path))], max_files=0)) == {}


def test_max_files_global_across_sources(tmp_path):
    a, b = tmp_path / "A", tmp_path / "B"
    _w(a / "a1.md", "x")
    _w(a / "a2.md", "x")
    _w(b / "b1.md", "x")
    out = sf.slash_files(_ns([("i", str(a)), ("u", str(b))], max_files=2))
    assert set(out) == {"a1", "a2"}


def test_max_bytes_limit(tmp_path):
    _w(tmp_path / "exact.md", "x" * 10)
    _w(tmp_path / "over.md", "x" * 11)
    out = sf.slash_files(_ns([("p", str(tmp_path))], max_bytes=10))
    assert list(out) == ["exact"]


def test_oversize_after_read_skipped(tmp_path, monkeypatch):
    """getsize lies (small) but content exceeds limit -> skipped by post-read check."""
    _w(tmp_path / "a.md", "x" * 50)
    fake_os = types.SimpleNamespace(**{k: getattr(os, k) for k in
                                       ("path", "walk", "sep")})
    fake_path = types.SimpleNamespace(**{k: getattr(os.path, k) for k in dir(os.path) if not k.startswith("__")})
    fake_path.getsize = lambda p: 1
    fake_os.path = fake_path
    out = sf.slash_files(_ns([("p", str(tmp_path))], max_bytes=10, os=fake_os))
    assert out == {}


def test_binary_file_replaced_not_crash(tmp_path):
    _w(tmp_path / "bin.md", b"\xff\xfe\x00abc\x80")
    out = sf.slash_files(_ns([("p", str(tmp_path))], parse=lambda raw: ("", raw, {})))
    assert "�" in out["bin"]["body"]


def test_unicode_content_and_name(tmp_path):
    _w(tmp_path / "ok.md", "---\ndescription: café ☕\n---\nñandú 日本")
    _w(tmp_path / "café.md", "x")
    out = sf.slash_files(_ns([("p", str(tmp_path))]))
    assert out["ok"]["description"] == "café ☕"
    assert out["ok"]["body"] == "ñandú 日本"
    assert "café" not in out  # fails ASCII name regex


def test_empty_file(tmp_path):
    _w(tmp_path / "e.md", "")
    out = sf.slash_files(_ns([("p", str(tmp_path))]))
    assert out["e"]["body"] == "" and out["e"]["description"] == ""


def test_directory_named_md_skipped(tmp_path):
    (tmp_path / "dir.md").mkdir()
    _w(tmp_path / "real.md", "x")
    out = sf.slash_files(_ns([("p", str(tmp_path))]))
    assert list(out) == ["real"]


def test_unreadable_file_skipped(tmp_path):
    p = _w(tmp_path / "a.md", "x")
    _w(tmp_path / "b.md", "x")
    real_open = open

    def bad_open(path, *a, **k):
        if str(path) == str(p):
            raise PermissionError("denied")
        return real_open(path, *a, **k)

    fake_os = types.SimpleNamespace(path=os.path, walk=os.walk, sep=os.sep)
    ns = _ns([("p", str(tmp_path))], os=fake_os)
    import builtins
    orig = builtins.open
    builtins.open = bad_open
    try:
        out = sf.slash_files(ns)
    finally:
        builtins.open = orig
    assert list(out) == ["b"]


def test_symlink_escape_skipped(tmp_path):
    base = tmp_path / "base"
    base.mkdir()
    outside = _w(tmp_path / "outside.md", "secret")
    _w(base / "in.md", "ok")
    try:
        os.symlink(outside, base / "link.md")
    except OSError:
        pytest.skip("no symlinks")
    out = sf.slash_files(_ns([("p", str(base))]))
    assert list(out) == ["in"]


def test_symlink_inside_base_allowed(tmp_path):
    _w(tmp_path / "real.md", "ok")
    try:
        os.symlink(tmp_path / "real.md", tmp_path / "alias.md")
    except OSError:
        pytest.skip("no symlinks")
    out = sf.slash_files(_ns([("p", str(tmp_path))]))
    assert set(out) == {"real", "alias"}


def test_dir_children_capped_at_20(tmp_path):
    for i in range(25):
        _w(tmp_path / f"d{i:02d}" / "x.md", "x")
    out = sf.slash_files(_ns([("p", str(tmp_path))]))
    assert len(out) == 20
    assert "d19:x" in out and "d20:x" not in out


def test_parse_error_skips_source_not_others(tmp_path):
    a, b = tmp_path / "A", tmp_path / "B"
    _w(a / "x.md", "x")
    _w(b / "y.md", "y")

    def parse(raw):
        if raw == "x":
            raise ValueError("boom")
        return "", raw, {}

    out = sf.slash_files(_ns([("i", str(a)), ("u", str(b))], parse=parse))
    assert list(out) == ["y"]


def test_meta_extras(tmp_path):
    _w(tmp_path / "m.md", "x")
    meta = {"model": "opus", "argument_hint": "<file>", "allowed-tools": "Read, Bash  Edit,,"}
    out = sf.slash_files(_ns([("p", str(tmp_path))], parse=lambda raw: ("d", "b", meta)))
    c = out["m"]
    assert c["model"] == "opus"
    assert c["argument_hint"] == "<file>"
    assert c["allowed_tools"] == "Read, Bash  Edit,,"
    assert c["allowed_tools_list"] == ["Read", "Bash", "Edit"]


def test_allowed_tools_list_capped_40(tmp_path):
    _w(tmp_path / "m.md", "x")
    meta = {"allowed-tools": ",".join(f"t{i}" for i in range(60))}
    out = sf.slash_files(_ns([("p", str(tmp_path))], parse=lambda raw: ("", "", meta)))
    assert len(out["m"]["allowed_tools_list"]) == 40


def test_empty_meta_values_omitted(tmp_path):
    _w(tmp_path / "m.md", "x")
    meta = {"model": "", "argument_hint": None, "allowed-tools": ""}
    out = sf.slash_files(_ns([("p", str(tmp_path))], parse=lambda raw: ("", "", meta)))
    assert set(out["m"]) == {"name", "description", "body", "source", "path"}


def test_search_dirs_error_propagates(tmp_path):
    def boom():
        raise RuntimeError("x")

    with pytest.raises(RuntimeError):
        sf.slash_files(_ns(boom))


def test_search_dirs_called_once(tmp_path):
    ns = _ns([("p", str(tmp_path))])
    sf.slash_files(ns)
    assert len(ns.calls) == 1


def test_returns_new_dict_each_call(tmp_path):
    _w(tmp_path / "a.md", "x")
    ns = _ns([("p", str(tmp_path))])
    r1, r2 = sf.slash_files(ns), sf.slash_files(ns)
    assert r1 == r2 and r1 is not r2


def test_wrapper_forwarding(tmp_path, monkeypatch):
    seen = []

    def fake(h):
        seen.append(h)
        return {"sentinel": 1}

    monkeypatch.setattr(g, "_slash_files_core", fake)
    assert g._slash_files() == {"sentinel": 1}
    assert seen == [g]


def test_wrapper_live_context(tmp_path, monkeypatch):
    p = _w(tmp_path / "w.md", "---\ndescription: W\n---\nbody")
    monkeypatch.setattr(g, "_slash_search_dirs", lambda: [("project", str(tmp_path))])
    out = g._slash_files()
    assert out["w"]["description"] == "W"
    assert out["w"]["source"] == "project"
    assert out["w"]["path"] == str(p)
