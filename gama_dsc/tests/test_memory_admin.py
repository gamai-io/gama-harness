import os
import stat
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import gama_memory_admin as ma


@pytest.fixture
def memory_home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("GAMA_MEMORY_DIR", raising=False)
    return home


def _gama_dir(home):
    return home / ".agents" / "memory" / "gama"


def _write(path, content, mtime=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = content.encode("utf-8") if isinstance(content, str) else content
    path.write_bytes(data)
    if mtime is not None:
        os.utime(path, (mtime, mtime))
    return path


# ---------- root, validation, paths ----------

def test_memory_root_default_and_env_override(memory_home, tmp_path, monkeypatch):
    assert ma.memory_root() == str(_gama_dir(memory_home))
    custom = tmp_path / "custom-gama"
    monkeypatch.setenv("GAMA_MEMORY_DIR", str(custom))
    assert ma.memory_root() == str(custom)


def test_safe_topic_validation_variants():
    assert ma._safe_topic("topic") == "topic"
    assert ma._safe_topic("topic.md") == "topic"
    assert ma._safe_topic("UPPER_1.md") == "UPPER_1"
    assert ma._safe_topic("a.b:c-d_e") == "a.b:c-d_e"
    assert ma._safe_topic("x" * 81) == "x" * 81

    for bad in (
        None,
        123,
        "",
        ".hidden",
        ".hidden.md",
        "..",
        "../evil",
        "a/b",
        "a\\b",
        "a\x00b",
        "foo..bar",
        "bad name",
        "x" * 82,
        "é",
    ):
        assert ma._safe_topic(bad) is None, bad


def test_safe_paths_rejects_traversal_and_returns_safe_tuple(memory_home):
    assert ma._safe_paths("../x") is None
    assert ma._safe_paths("a/b") is None
    result = ma._safe_paths("topic.md")
    assert result is not None
    root, path = result
    assert root == ma.memory_root()
    assert path == os.path.join(root, "topic.md")


# ---------- list ----------

def test_list_topics_sort_and_skip_hidden_symlink_large(memory_home, tmp_path):
    root = _gama_dir(memory_home)
    root.mkdir(parents=True)
    _write(root / "old.md", "old", mtime=1000)
    _write(root / "new.md", "newest", mtime=3000)
    _write(root / "mid.md", "mid", mtime=2000)
    _write(root / ".hidden.md", "hidden", mtime=4000)
    _write(root / "large.md", "x" * (256 * 1024 + 1), mtime=5000)
    _write(root / "backup.md.bak", "backup", mtime=6000)
    (root / "folder.md").mkdir()

    outside = tmp_path / "outside.md"
    outside.write_text("outside", encoding="utf-8")
    os.symlink(outside, root / "linked.md")

    res = ma.list_topics()
    assert res["ok"] is True
    assert res["count"] == 3
    assert [t["name"] for t in res["topics"]] == ["new", "mid", "old"]
    latest = res["topics"][0]
    assert latest["file"] == str(root / "new.md")
    assert latest["bytes"] == len("newest")
    assert latest["mtime"] == pytest.approx(3000)


def test_list_topics_missing_dir_and_cap(memory_home):
    assert ma.list_topics() == {"ok": True, "topics": [], "count": 0}
    root = _gama_dir(memory_home)
    root.mkdir(parents=True)
    for i in range(305):
        _write(root / ("t%03d.md" % i), "x", mtime=1000 + i)
    res = ma.list_topics()
    assert res["ok"] is True
    assert res["count"] == 300
    assert len(res["topics"]) == 300
    assert res["topics"][0]["name"] == "t304"


# ---------- get ----------

def test_get_topic_ok_missing_invalid_and_limits(memory_home):
    root = _gama_dir(memory_home)
    raw = b"hello\n\xffworld\n"
    _write(root / "sample.md", raw, mtime=1234)
    res = ma.get_topic("sample.md")
    assert res["ok"] is True
    assert res["name"] == "sample"
    assert res["content"] == "hello\n\ufffdworld\n"
    assert res["bytes"] == len(raw)
    assert res["mtime"] == pytest.approx(1234)

    assert ma.get_topic("missing") == {"ok": False, "err": "not found"}
    assert ma.get_topic("../evil") == {"ok": False, "err": "invalid name"}
    _write(root / "large.md", "x" * (256 * 1024 + 1))
    big = ma.get_topic("large")
    assert big["ok"] is False
    assert "large" in big["err"]


# ---------- save ----------

def test_save_create_replace_append_backup_and_modes(memory_home):
    root = _gama_dir(memory_home)

    r1 = ma.save_topic("notes", "one")
    path = root / "notes.md"
    assert r1 == {
        "ok": True,
        "name": "notes",
        "path": str(path),
        "bytes": 3,
        "created": True,
    }
    assert path.read_text(encoding="utf-8") == "one"
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    assert stat.S_IMODE(os.stat(root).st_mode) == 0o700
    assert not (root / "notes.md.bak").exists()
    assert [p.name for p in root.iterdir()] == ["notes.md"]

    r2 = ma.save_topic("notes.md", "two")
    assert r2["ok"] is True and r2["created"] is False and r2["bytes"] == 3
    assert path.read_text(encoding="utf-8") == "two"
    backup = root / "notes.md.bak"
    assert backup.read_text(encoding="utf-8") == "one"
    assert stat.S_IMODE(os.stat(backup).st_mode) == 0o600

    r3 = ma.save_topic("notes", "three", backup=False)
    assert r3["ok"] is True and r3["created"] is False
    assert path.read_text(encoding="utf-8") == "three"
    assert backup.read_text(encoding="utf-8") == "one"

    r4 = ma.save_topic("append-me", "line1")
    assert r4["created"] is True
    r5 = ma.save_topic("append-me", "line2", mode="append")
    assert r5["ok"] is True and r5["created"] is False
    assert r5["bytes"] == len("line1\nline2")
    assert (root / "append-me.md").read_text(encoding="utf-8") == "line1\nline2"
    assert (root / "append-me.md.bak").read_text(encoding="utf-8") == "line1"

    # Missing file append starts with just the supplied content.
    r6 = ma.save_topic("new-append", "first", mode="append")
    assert r6["ok"] is True and r6["created"] is True
    assert (root / "new-append.md").read_text(encoding="utf-8") == "first"

    assert ma.save_topic("notes", 123)["ok"] is False
    assert ma.save_topic("notes", "x", mode="bad")["ok"] is False
    assert ma.save_topic("../bad", "x")["ok"] is False


def test_save_size_cap(memory_home):
    root = _gama_dir(memory_home)
    exact = "x" * (128 * 1024)
    ok = ma.save_topic("exact", exact)
    assert ok["ok"] is True and ok["bytes"] == len(exact)

    too_big = "y" * (128 * 1024 + 1)
    bad = ma.save_topic("exact", too_big)
    assert bad["ok"] is False
    assert "too large" in bad["err"]
    assert (root / "exact.md").read_text(encoding="utf-8") == exact


@pytest.mark.parametrize(
    "payload",
    [
        "key sk-" + "A" * 16,
        "ghp_" + "a" * 20,
        "AKIA" + "0123456789ABCDEF",
        "password: supersecret",
        "token=abcdef",
        "API_KEY: 123456",
    ],
)
def test_save_rejects_secrets(memory_home, payload):
    root = _gama_dir(memory_home)
    res = ma.save_topic("secret-topic", "prefix " + payload)
    assert res["ok"] is False
    assert res["err"].startswith("secret detected:")
    assert not (root / "secret-topic.md").exists()
    assert not (root / "secret-topic.md.bak").exists()


def test_save_atomic_failure_cleans_temp_and_keeps_original(memory_home, monkeypatch):
    root = _gama_dir(memory_home)
    assert ma.save_topic("atomic", "original")["ok"] is True

    def boom(src, dst):
        raise OSError("replace failed")

    monkeypatch.setattr(ma.os, "replace", boom)
    res = ma.save_topic("atomic", "changed", backup=True)
    assert res["ok"] is False
    assert res["err"] == "write failed"
    assert (root / "atomic.md").read_text(encoding="utf-8") == "original"
    leftovers = [n for n in os.listdir(root) if n.endswith(".tmp")]
    assert leftovers == []


# ---------- delete / trash ----------

def test_delete_requires_confirm_moves_to_trash_and_source_gone(memory_home):
    root = _gama_dir(memory_home)
    trash_dir = memory_home / ".agents" / "memory" / ".trash" / "gama"
    assert ma.save_topic("victim", "keep me")["ok"] is True
    src = root / "victim.md"

    no_confirm = ma.delete_topic("victim")
    assert no_confirm == {"ok": False, "err": "confirm required"}
    assert src.exists()
    assert ma.delete_topic("victim", confirm=1) == {
        "ok": False,
        "err": "confirm required",
    }
    assert src.exists()

    t = int(time.time())
    res = ma.delete_topic("victim", confirm=True)
    assert res["ok"] is True
    assert res["name"] == "victim"
    trashed = res["trashed_to"]
    assert os.path.dirname(trashed) == str(trash_dir)
    assert os.path.basename(trashed).startswith("victim-")
    assert os.path.basename(trashed).endswith(".md")
    assert open(trashed, encoding="utf-8").read() == "keep me"
    assert not src.exists()
    assert not os.path.lexists(src)
    # Timestamp is an integer epoch value.
    stem = os.path.basename(trashed)[:-3]
    assert stem in ("victim-%d" % t, "victim-%d" % (t + 1))


def test_delete_invalid_escape_missing_and_fallback_copy(memory_home, monkeypatch):
    root = _gama_dir(memory_home)
    assert ma.save_topic("other", "data")["ok"] is True

    for bad in ("../evil", "a/b", ".hidden", "x" * 82):
        res = ma.delete_topic(bad, confirm=True)
        assert res["ok"] is False
        assert res["err"] == "invalid name"
    assert ma.delete_topic("missing", confirm=True) == {
        "ok": False,
        "err": "not found",
    }

    # Fallback copy+unlink when os.replace fails still removes the source.
    def boom(src, dst):
        raise OSError("cross-device")

    monkeypatch.setattr(ma.os, "replace", boom)
    res = ma.delete_topic("other", confirm=True)
    assert res["ok"] is True
    assert not (root / "other.md").exists()
    assert os.path.isfile(res["trashed_to"])
    assert open(res["trashed_to"], encoding="utf-8").read() == "data"


# ---------- symlink refusals ----------

def test_symlinked_root_refused(memory_home, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "outside-topic.md").write_text("outside secret", encoding="utf-8")
    memory = memory_home / ".agents" / "memory"
    memory.mkdir(parents=True)
    os.symlink(outside, memory / "gama")

    listed = ma.list_topics()
    assert listed == {"ok": True, "topics": [], "count": 0}
    assert ma.get_topic("outside-topic")["ok"] is False
    saved = ma.save_topic("escaped", "bad")
    assert saved["ok"] is False
    assert "symlink" in saved["err"]
    assert not (outside / "escaped.md").exists()
    deleted = ma.delete_topic("outside-topic", confirm=True)
    assert deleted["ok"] is False
    assert (outside / "outside-topic.md").exists()


def test_symlinked_file_refused(memory_home, tmp_path):
    root = _gama_dir(memory_home)
    root.mkdir(parents=True)
    outside = tmp_path / "victim.txt"
    outside.write_text("keep", encoding="utf-8")
    link = root / "linked.md"
    os.symlink(outside, link)

    assert ma.get_topic("linked")["ok"] is False
    saved = ma.save_topic("linked", "overwrite")
    assert saved["ok"] is False
    assert "symlink" in saved["err"]
    assert outside.read_text(encoding="utf-8") == "keep"
    deleted = ma.delete_topic("linked", confirm=True)
    assert deleted["ok"] is False
    assert outside.exists()
    assert os.path.islink(link)


# ---------- search ----------

def test_search_hits_excerpt_limit_and_empty(memory_home, tmp_path):
    root = _gama_dir(memory_home)
    root.mkdir(parents=True)
    _write(root / "alpha.md", "First line\nSecond NEEDLE line\n")
    _write(root / "needle-name.md", "unrelated content\n")
    _write(root / "long.md", "x" * 260 + " needle tail\n")
    _write(root / "large.md", "needle\n" + "x" * (256 * 1024))
    _write(root / ".hidden.md", "needle\n")
    outside = tmp_path / "outside-search.md"
    outside.write_text("needle\n", encoding="utf-8")
    os.symlink(outside, root / "linked.md")

    res = ma.search_topics("NeEdLe")
    assert res["ok"] is True
    assert res["count"] == len(res["hits"])
    hits = res["hits"]
    names = [h["name"] for h in hits]
    assert names == ["alpha", "long", "needle-name"]
    assert hits[0]["line"] == 2
    assert hits[0]["excerpt"] == "Second NEEDLE line"
    assert "needle" in hits[1]["excerpt"].lower()
    assert len(hits[1]["excerpt"]) <= 200
    assert hits[2]["line"] == 0

    one = ma.search_topics("needle", limit=1)
    assert one["ok"] is True and one["count"] == 1 and len(one["hits"]) == 1
    assert ma.search_topics("") == {"ok": True, "hits": [], "count": 0}
    assert ma.search_topics("   ") == {"ok": True, "hits": [], "count": 0}
    assert ma.search_topics("needle", limit=0) == {
        "ok": True,
        "hits": [],
        "count": 0,
    }


def test_search_hits_capped_at_twenty(memory_home):
    root = _gama_dir(memory_home)
    _write(root / "many.md", "\n".join(["many %d" % i for i in range(30)]))
    res = ma.search_topics("many", limit=100)
    assert res["ok"] is True
    assert res["count"] == 20
    assert len(res["hits"]) == 20


def test_secret_scan_covers_append_and_backup(memory_home):
    root = _gama_dir(memory_home)
    root.mkdir(parents=True)
    # pre-existing file with a secret (e.g. legacy) must not be re-exposed via append
    (root / "legacy.md").write_text("old sk-1234567890abcdefghij", encoding="utf-8")
    r = ma.save_topic("legacy", "harmless", mode="append")
    assert r["ok"] is False and "secret" in r["err"]
    # replace that cleans the secret must not copy old secret into backup
    r2 = ma.save_topic("legacy", "clean content", mode="replace", backup=True)
    assert r2["ok"] is True
    assert not (root / "legacy.md.bak").exists()
    assert (root / "legacy.md").read_text(encoding="utf-8") == "clean content"


def test_trash_root_follows_env_override(tmp_path, monkeypatch):
    base = tmp_path / "custom-mem"
    base.mkdir()
    monkeypatch.setenv("GAMA_MEMORY_DIR", str(base))
    (base / "topic.md").write_text("data", encoding="utf-8")
    r = ma.delete_topic("topic", confirm=True)
    assert r["ok"] is True
    trash = tmp_path / ".trash" / "gama"
    assert os.path.dirname(r["trashed_to"]) == str(trash)
    assert os.path.isfile(r["trashed_to"])
