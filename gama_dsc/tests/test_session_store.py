"""Per-session JSON file store (SESSION_DIR_STORE_V1)."""
import hashlib
import json
import os
import stat
import threading

import pytest

import gama_session_store as ss


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch, tmp_path):
    monkeypatch.delenv("GAMA_SESSION_STORE", raising=False)
    monkeypatch.delenv("GAMA_SESSION_STORE_DIR", raising=False)
    monkeypatch.delenv("GAMA_DATA_DIR", raising=False)
    monkeypatch.delenv("GAMA_SESSION_HIST_MAX", raising=False)
    yield


def test_dir_enabled_default_false_and_values(monkeypatch):
    assert ss.dir_enabled() is False
    for v in ("0", "off", "no", "", "nope", "false"):
        monkeypatch.setenv("GAMA_SESSION_STORE", v)
        assert ss.dir_enabled() is False, v
    for v in ("dir", "directory", "files", "1", "on", "true", "TRUE", " On "):
        monkeypatch.setenv("GAMA_SESSION_STORE", v)
        assert ss.dir_enabled() is True, v


def test_store_dir_defaults_and_override(monkeypatch, tmp_path):
    repo = os.path.dirname(os.path.abspath(ss.__file__))
    assert ss.store_dir() == os.path.join(repo, "sessions")
    data = tmp_path / "data"
    monkeypatch.setenv("GAMA_DATA_DIR", str(data))
    assert ss.store_dir() == os.path.join(str(data), "sessions")
    custom = tmp_path / "custom"
    monkeypatch.setenv("GAMA_SESSION_STORE_DIR", str(custom))
    assert ss.store_dir() == str(custom)
    # explicit base wins over env
    assert ss.store_dir(str(tmp_path / "explicit")) == str(tmp_path / "explicit")


def test_session_path_hash_and_same_file(tmp_path):
    base = str(tmp_path / "sessions")
    p = ss.session_path("abc-123", base=base)
    h = hashlib.sha256(b"abc-123").hexdigest()[:32]
    assert p == os.path.join(base, h + ".json")
    assert ss.session_path("abc-123", base=base) == p
    assert ss.session_path("other", base=base) != p
    with pytest.raises(ValueError):
        ss.session_path("", base=base)


def test_roundtrip_and_perms(tmp_path):
    base = str(tmp_path / "sessions")
    msgs = [
        {"role": "user", "content": "zdravo"},
        {"role": "assistant", "content": "cao", "api_key": "sk-secret-untouched"},
    ]
    p = ss.save_session("s1", msgs, base=base)
    assert p == ss.session_path("s1", base=base)
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600
    assert stat.S_IMODE(os.stat(base).st_mode) == 0o700
    # payload shape
    raw = json.loads(open(p, "r", encoding="utf-8").read())
    assert raw["v"] == 1
    assert raw["sid"] == "s1"
    assert isinstance(raw["ts"], (int, float))
    # no secret change / sanitization
    got = ss.load_session("s1", base=base)
    assert got == msgs
    assert got[1]["api_key"] == "sk-secret-untouched"
    assert ss.load_session("missing", base=base) is None
    assert ss.list_sids(base=base) == ["s1"]


def test_load_all_multiple(tmp_path):
    base = str(tmp_path / "sessions")
    ss.save_session("b", [{"role": "user", "content": "B"}], base=base)
    ss.save_session("a", [{"role": "user", "content": "A"}], base=base)
    all_ = ss.load_all(base=base)
    assert sorted(all_.keys()) == ["a", "b"]
    assert all_["a"] == [{"role": "user", "content": "A"}]
    assert ss.list_sids(base=base) == ["a", "b"]


def test_corrupt_files_tolerated(tmp_path):
    base = str(tmp_path / "sessions")
    p = ss.save_session("ok", [{"role": "user", "content": "x"}], base=base)
    bad = ss.session_path("bad", base=base)
    with open(bad, "w", encoding="utf-8") as fh:
        fh.write("{not json")
    wrong = ss.session_path("wrong", base=base)
    with open(wrong, "w", encoding="utf-8") as fh:
        json.dump({"v": 1, "sid": "wrong", "messages": "notalist"}, fh)
    assert ss.load_session("bad", base=base) is None
    assert ss.load_session("wrong", base=base) is None
    assert ss.load_session("ok", base=base) == [{"role": "user", "content": "x"}]
    # listing skips corrupt without crashing
    assert ss.list_sids(base=base) == ["ok"]
    assert sorted(ss.load_all(base=base).keys()) == ["ok"]


def test_atomic_overwrite_no_tmp_left(tmp_path):
    base = str(tmp_path / "sessions")
    ss.save_session("s", [{"role": "user", "content": "v1"}], base=base)
    p = ss.save_session("s", [{"role": "user", "content": "v2"}], base=base)
    assert ss.load_session("s", base=base) == [{"role": "user", "content": "v2"}]
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600
    leftovers = [n for n in os.listdir(base) if n.startswith(".tmp.")]
    assert leftovers == []
    # Only session json + lock remain
    assert sorted(n for n in os.listdir(base) if not n.startswith(".")) == sorted([
        os.path.basename(p), os.path.basename(p) + ".lock",
    ])


def test_save_many_and_delete(tmp_path):
    base = str(tmp_path / "sessions")
    ss.save_session("gone", [{"role": "user", "content": "bye"}], base=base)
    res = ss.save_many(
        {"a": [{"role": "user", "content": "A"}], "b": [{"role": "user", "content": "B"}]},
        deleted=["gone", "missing"],
        base=base,
    )
    assert res["saved"] == 2
    assert res["deleted"] == 1
    assert res["failed"] == 0
    assert sorted(ss.list_sids(base=base)) == ["a", "b"]
    assert ss.delete_session("a", base=base) is True
    assert ss.delete_session("a", base=base) is False
    assert ss.load_session("a", base=base) is None
    assert ss.list_sids(base=base) == ["b"]


def test_hist_max_cap(tmp_path, monkeypatch):
    base = str(tmp_path / "sessions")
    msgs = [{"role": "user", "content": str(i)} for i in range(1200)]
    ss.save_session("big", msgs, base=base)
    got = ss.load_session("big", base=base)
    assert len(got) == 1000
    assert got[0]["content"] == "200"
    assert got[-1]["content"] == "1199"
    monkeypatch.setenv("GAMA_SESSION_HIST_MAX", "5")
    ss.save_session("small", msgs[:10], base=base)
    got2 = ss.load_session("small", base=base)
    assert [m["content"] for m in got2] == ["5", "6", "7", "8", "9"]
    # small session under default cap is preserved fully
    ss.save_session("tiny", msgs[:3], base=base, hist_max=1000)
    assert len(ss.load_session("tiny", base=base)) == 3


def test_migrate_from_monolith(tmp_path):
    base = str(tmp_path / "sessions")
    legacy = tmp_path / "_sessions.json"
    data = {
        "a": [{"role": "user", "content": "A"}],
        "b": [{"role": "assistant", "content": "B"}],
        "weird": "not-a-list",
    }
    legacy.write_text(json.dumps(data), encoding="utf-8")
    res = ss.migrate_from_monolith(str(legacy), base=base)
    assert res["saved"] == 2
    assert res["failed"] == 0
    assert res["skipped"] == 1
    assert sorted(ss.list_sids(base=base)) == ["a", "b"]
    assert ss.load_session("a", base=base) == data["a"]
    assert ss.load_session("b", base=base) == data["b"]
    # legacy intact
    assert json.loads(legacy.read_text(encoding="utf-8")) == data
    # corrupt legacy does not crash
    bad = tmp_path / "bad.json"
    bad.write_text("{oops", encoding="utf-8")
    res2 = ss.migrate_from_monolith(str(bad), base=base)
    assert res2["saved"] == 0
    assert res2["errors"]
    res3 = ss.migrate_from_monolith(str(tmp_path / "nope.json"), base=base)
    assert res3["saved"] == 0
    assert res3["errors"]


def test_cleanup_session_artifacts_path_confinement(tmp_path):
    root = tmp_path / "data"
    sid = "sess/../../evil"
    safe_sid = "safe-sid"
    h_safe = hashlib.sha256(safe_sid.encode()).hexdigest()[:32]
    h_evil = hashlib.sha256(sid.encode()).hexdigest()[:32]

    for d in ("_rewind", "_compact_archive", "uploads"):
        (root / d).mkdir(parents=True, exist_ok=True)
    # artifacts for safe sid
    rew = root / "_rewind" / (h_safe + ".jsonl")
    rew.write_text("{}\n", encoding="utf-8")
    comp = root / "_compact_archive" / (h_safe + ".jsonl")
    comp.write_text("{}\n", encoding="utf-8")
    up = root / "uploads" / safe_sid
    up.mkdir()
    (up / "file.txt").write_text("x", encoding="utf-8")
    # unrelated files must stay
    keep = root / "_rewind" / "other.jsonl"
    keep.write_text("{}\n", encoding="utf-8")

    # traversal sid must never touch outside root
    outside = tmp_path / "outside.jsonl"
    outside.write_text("keep\n", encoding="utf-8")
    (root / "_rewind" / (h_evil + ".jsonl")).write_text("{}\n", encoding="utf-8")

    removed = ss.cleanup_session_artifacts(safe_sid, data_root=str(root))
    assert str(rew) in removed
    assert str(comp) in removed
    assert str(up) in removed
    assert not rew.exists() and not comp.exists() and not up.exists()
    assert keep.exists()
    assert outside.exists()

    # unsafe sid: only hash-named files inside root can be removed, uploads traversal ignored
    removed_evil = ss.cleanup_session_artifacts(sid, data_root=str(root))
    assert (root / "_rewind" / (h_evil + ".jsonl")) in [
        type(root / "_rewind" / (h_evil + ".jsonl"))(p) for p in removed_evil
    ]
    assert outside.exists()
    assert (root / "uploads").exists()

    # symlinked upload dir is never followed/removed
    link_target = tmp_path / "target_dir"
    link_target.mkdir()
    (link_target / "keep.txt").write_text("k", encoding="utf-8")
    sym = root / "uploads" / "symsid"
    os.symlink(str(link_target), str(sym))
    removed_sym = ss.cleanup_session_artifacts("symsid", data_root=str(root))
    assert removed_sym == []
    assert sym.is_symlink()
    assert (link_target / "keep.txt").exists()


def test_no_symlink_writes(tmp_path):
    base = tmp_path / "sessions"
    base.mkdir()
    sid = "sym"
    p = ss.session_path(sid, base=str(base))
    from pathlib import Path
    p = Path(p)
    target = tmp_path / "victim.json"
    target.write_text(json.dumps({"v": 1, "sid": sid, "messages": ["old"]}), encoding="utf-8")
    os.symlink(str(target), p)
    with pytest.raises(ValueError):
        ss.save_session(sid, [{"role": "user", "content": "new"}], base=str(base))
    assert json.loads(target.read_text(encoding="utf-8"))["messages"] == ["old"]
    assert ss.load_session(sid, base=str(base)) is None
    assert ss.delete_session(sid, base=str(base)) is False
    assert p.is_symlink()

    # symlinked store dir rejected
    link_dir = tmp_path / "linkdir"
    os.symlink(str(tmp_path), str(link_dir))
    with pytest.raises(ValueError):
        ss.save_session("x", [], base=str(link_dir))
    with pytest.raises(ValueError):
        ss.session_path("x", base=str(link_dir))

    # symlinked lock file rejected
    base2 = tmp_path / "sessions2"
    base2.mkdir()
    p2 = ss.session_path("lockz", base=str(base2))
    lock_target = tmp_path / "lock_victim"
    lock_target.write_text("", encoding="utf-8")
    os.symlink(str(lock_target), p2 + ".lock")
    with pytest.raises(ValueError):
        ss.save_session("lockz", [], base=str(base2))
    assert not os.path.exists(p2)


def test_concurrency_threads_same_sid_no_corrupt(tmp_path):
    base = str(tmp_path / "sessions")
    n_threads = 8
    n_iters = 25
    errors = []
    barrier = threading.Barrier(n_threads)

    def worker(tid):
        try:
            barrier.wait(timeout=10)
            for i in range(n_iters):
                msgs = [{"role": "user", "content": "t%d-%d" % (tid, i)}]
                ss.save_session("shared", msgs, base=base)
                got = ss.load_session("shared", base=base)
                if got is not None and (not isinstance(got, list) or len(got) != 1):
                    errors.append("bad read %r" % (got,))
        except Exception as e:
            errors.append("%s: %s" % (type(e).__name__, e))

    ts = [threading.Thread(target=worker, args=(i,)) for i in range(n_threads)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(timeout=60)
    assert errors == []
    p = ss.session_path("shared", base=base)
    raw = json.loads(open(p, "r", encoding="utf-8").read())
    assert raw["v"] == 1 and raw["sid"] == "shared"
    assert isinstance(raw["messages"], list) and len(raw["messages"]) == 1
    assert raw["messages"][0]["content"].startswith("t")
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600
    assert [n for n in os.listdir(base) if n.startswith(".tmp.")] == []
    assert ss.load_all(base=base)["shared"] == raw["messages"]
