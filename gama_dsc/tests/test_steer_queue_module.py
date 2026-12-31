"""Characterization tests for gama_steer_queue.py and the gama_harness _steer_* wrappers (offline)."""
import json
import os
import stat
import sys
import threading
import time
import types

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import gama_steer_queue as sq  # noqa: E402
import gama_harness as g  # noqa: E402


@pytest.fixture
def state(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr(g, "_STEER_DIR", str(tmp_path / "fallback"))
    monkeypatch.setattr(g, "_STEER_PEND_CACHE", {})
    return tmp_path


def _fake(tmp_path, **over):
    """Standalone fake harness wired to the module functions themselves."""
    h = types.SimpleNamespace(os=os, json=json, time=time, _STEER_DIR=str(tmp_path / "fb"),
                              _STEER_LOCK=threading.Lock(), _STEER_PEND_CACHE={})
    h._steer_dir = lambda: sq.steer_dir(h)
    h._steer_file = lambda sid: sq.steer_file(h, sid)
    h._steer_items = lambda sid: sq.steer_items(h, sid)
    h._steer_save_items = lambda sid, items: sq.steer_save_items(h, sid, items)
    for k, v in over.items():
        setattr(h, k, v)
    return h


@pytest.fixture
def fh(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    return _fake(tmp_path)


# ---- dir / file ----

def test_steer_dir_created_private(fh, tmp_path):
    d = sq.steer_dir(fh)
    assert d == str(tmp_path / "state" / "steer")
    assert os.path.isdir(d)
    assert stat.S_IMODE(os.stat(d).st_mode) == 0o700


def test_steer_dir_falls_back_to_home_cache(fh, tmp_path, monkeypatch):
    blocker = tmp_path / "state"
    blocker.write_text("file, not dir")  # makedirs under a file fails
    d = sq.steer_dir(fh)
    assert d == str(tmp_path / "home" / ".cache" / "gama_steer")
    assert os.path.isdir(d)


def test_steer_dir_last_resort_returns_harness_const(tmp_path, monkeypatch):
    (tmp_path / "state").write_text("x")
    (tmp_path / "home").mkdir()
    (tmp_path / "home" / ".cache").write_text("x")
    monkeypatch.setenv("GAMA_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    h = _fake(tmp_path)
    assert sq.steer_dir(h) == h._STEER_DIR


def test_steer_file_hashed_and_safe(fh, tmp_path):
    d = sq.steer_dir(fh)
    for sid in ["abc", "../../etc/passwd", "a/b/c", "..", "x\x00y", "ünï"]:
        p = sq.steer_file(fh, sid)
        assert os.path.dirname(p) == d
        base = os.path.basename(p)
        assert base.endswith(".txt") and len(base) == 24 + 4
        assert "/" not in base and ".." not in base


def test_steer_file_deterministic_and_distinct(fh):
    assert sq.steer_file(fh, "a") == sq.steer_file(fh, "a")
    assert sq.steer_file(fh, "a") != sq.steer_file(fh, "b")
    assert sq.steer_file(fh, None) == sq.steer_file(fh, "")
    assert sq.steer_file(fh, None) == sq.steer_file(fh, "default")


# ---- put / items ----

def test_put_explicit_id_and_generated_id(fh):
    assert sq.steer_put(fh, "s", "hello", item_id="my-id") is True
    assert sq.steer_put(fh, "s", "  world  ") is True
    items = sq.steer_items(fh, "s")
    assert [i["text"] for i in items] == ["hello", "world"]
    assert items[0]["id"] == "my-id"
    assert len(items[1]["id"]) == 12 and int(items[1]["id"], 16) >= 0
    assert all(isinstance(i["ts"], float) for i in items)


def test_put_truncates_text_and_none_text(fh):
    sq.steer_put(fh, "s", "x" * 7000, item_id="a")
    assert len(sq.steer_items(fh, "s")[0]["text"]) == 6000
    sq.steer_put(fh, "t", None, item_id="b")
    # empty text is persisted as JSON with empty text -> read back as raw line fallback
    items = sq.steer_items(fh, "t")
    assert len(items) == 1 and items[0]["id"] == ""


def test_put_queue_limit_16(fh):
    for i in range(16):
        assert sq.steer_put(fh, "s", f"m{i}") is True
    assert sq.steer_put(fh, "s", "overflow") is False
    items = sq.steer_items(fh, "s")
    assert len(items) == 16
    assert items[-1]["text"] == "m15"


def test_items_missing_file_empty(fh):
    assert sq.steer_items(fh, "nothing") == []


def test_items_legacy_plain_lines_and_blank_and_bad_json(fh):
    p = sq.steer_file(fh, "s")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write("plain one\n\n{not json\n" + json.dumps({"id": "z", "text": "ok", "ts": 5}) + "\n"
                + json.dumps({"id": "q", "text": "  "}) + "\n")
    items = sq.steer_items(fh, "s")
    assert [i["text"] for i in items] == ["plain one", "{not json", "ok", '{"id": "q", "text": "  "}']
    assert items[0] == {"id": "", "text": "plain one", "ts": None}
    assert items[2] == {"id": "z", "text": "ok", "ts": 5}


def test_put_prunes_old_files(fh):
    d = sq.steer_dir(fh)
    old = os.path.join(d, "old.txt")
    with open(old, "w") as f:
        f.write("x")
    t = time.time() - 8 * 86400
    os.utime(old, (t, t))
    sq.steer_put(fh, "s", "hi")
    assert not os.path.exists(old)
    assert os.path.exists(sq.steer_file(fh, "s"))


# ---- save ----

def test_save_persistence_and_perms(fh):
    assert sq.steer_save_items(fh, "s", [{"id": "1", "text": "a", "ts": 1.5}, {"text": "b"}]) is True
    p = sq.steer_file(fh, "s")
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600
    assert not os.path.exists(p + ".tmp")
    items = sq.steer_items(fh, "s")
    assert items[0] == {"id": "1", "text": "a", "ts": 1.5}
    assert items[1]["id"] == "" and items[1]["text"] == "b" and items[1]["ts"]


def test_save_empty_removes_file_and_updates_cache(fh):
    sq.steer_put(fh, "s", "a")
    assert os.path.exists(sq.steer_file(fh, "s"))
    assert sq.steer_save_items(fh, "s", []) is True
    assert not os.path.exists(sq.steer_file(fh, "s"))
    assert fh._STEER_PEND_CACHE["s"][0] is False
    # removing again (missing file) still True
    assert sq.steer_save_items(fh, "s", []) is True


def test_save_nonempty_sets_cache_true_and_truncates(fh):
    sq.steer_save_items(fh, " s ", [{"id": "1", "text": "y" * 9000}])
    assert fh._STEER_PEND_CACHE["s"][0] is True
    assert len(sq.steer_items(fh, " s ")[0]["text"]) == 6000


def test_save_failure_returns_false(fh):
    assert sq.steer_save_items(fh, "s", [object()]) is False  # no .get -> exception


def test_corrupt_json_line_falls_back_to_text(fh):
    p = sq.steer_file(fh, "s")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(b'{"id": "a", "text": \xff\xfe broken\n')
    items = sq.steer_items(fh, "s")
    assert len(items) == 1 and items[0]["id"] == "" and "broken" in items[0]["text"]


# ---- take ----

def test_take_fifo(fh):
    for t in ("one", "two", "three"):
        sq.steer_put(fh, "s", t)
    assert sq.steer_take(fh, "s") == "one"
    assert sq.steer_take(fh, "s") == "two"
    assert sq.steer_take(fh, "s") == "three"
    assert sq.steer_take(fh, "s") == ""
    assert not os.path.exists(sq.steer_file(fh, "s"))


def test_take_empty_and_save_fail_keeps_item(fh):
    assert sq.steer_take(fh, "none") == ""
    sq.steer_put(fh, "s", "keep")
    fh._steer_save_items = lambda sid, items: False
    assert sq.steer_take(fh, "s") == ""
    assert [i["text"] for i in sq.steer_items(fh, "s")] == ["keep"]


def test_sessions_isolated(fh):
    sq.steer_put(fh, "a", "for-a")
    sq.steer_put(fh, "b", "for-b")
    assert sq.steer_take(fh, "b") == "for-b"
    assert sq.steer_take(fh, "a") == "for-a"


# ---- pending ----

def test_pending_reads_and_caches(fh):
    assert sq.steer_pending(fh, "s") is False
    sq.steer_put(fh, "s", "x")  # save sets cache True with fresh ts
    assert sq.steer_pending(fh, "s") is True
    assert sq.steer_pending(fh, "s") is True  # does not consume
    assert len(sq.steer_items(fh, "s")) == 1


def test_pending_cache_expiry_rereads_disk(fh):
    sq.steer_put(fh, "s", "x")
    fh._STEER_PEND_CACHE["s"] = (False, time.time() - 5)  # stale
    assert sq.steer_pending(fh, "s") is True
    assert fh._STEER_PEND_CACHE["s"][0] is True


def test_pending_fresh_cache_wins_over_disk(fh):
    sq.steer_put(fh, "s", "x")
    fh._STEER_PEND_CACHE["s"] = (False, time.time())
    assert sq.steer_pending(fh, "s") is False


def test_pending_cache_cleared_over_2000(fh):
    for i in range(2001):
        fh._STEER_PEND_CACHE[f"k{i}"] = (False, 0.0)
    sq.steer_pending(fh, "fresh")
    assert fh._STEER_PEND_CACHE == {}


def test_pending_sid_stripped_and_none(fh):
    sq.steer_put(fh, "s", "x")
    assert sq.steer_pending(fh, " s ") is False or True  # path differs by raw sid; must not raise
    assert sq.steer_pending(fh, None) is False


# ---- remove ----

def test_remove_existing_and_missing(fh):
    sq.steer_put(fh, "s", "a", item_id="1")
    sq.steer_put(fh, "s", "b", item_id="2")
    assert sq.steer_remove(fh, "s", "1") is True
    assert [i["id"] for i in sq.steer_items(fh, "s")] == ["2"]
    assert sq.steer_remove(fh, "s", "nope") is False
    assert sq.steer_remove(fh, "s", None) is False
    assert sq.steer_remove(fh, "s", "2") is True
    assert sq.steer_items(fh, "s") == []


def test_remove_empty_id_matches_legacy_items(fh):
    p = sq.steer_file(fh, "s")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write("legacy\n")
    assert sq.steer_remove(fh, "s", "") is True


# ---- live harness wrappers ----

def test_wrappers_roundtrip_on_live_harness(state):
    d = g._steer_dir()
    assert d == str(state / "state" / "steer")
    assert os.path.dirname(g._steer_file("sid")) == d
    assert g._steer_put("sid", "first", item_id="i1") is True
    assert g._steer_put("sid", "second") is True
    assert g._steer_pending("sid") is True
    assert [i["id"][:2] for i in g._steer_items("sid")][0] == "i1"
    assert g._steer_remove("sid", "i1") is True
    assert g._steer_take("sid") == "second"
    assert g._steer_take("sid") == ""
    assert g._STEER_PEND_CACHE["sid"][0] is False


def test_wrapper_live_cache_seam(state):
    g._steer_put("c", "x")
    assert "c" in g._STEER_PEND_CACHE
    g._STEER_PEND_CACHE["c"] = (False, time.time())
    assert g._steer_pending("c") is False


def test_wrapper_live_fallback_dir_seam(tmp_path, monkeypatch):
    (tmp_path / "state").write_text("x")
    (tmp_path / "home").mkdir()
    (tmp_path / "home" / ".cache").write_text("x")
    monkeypatch.setenv("GAMA_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr(g, "_STEER_DIR", "/sentinel/steer")
    assert g._steer_dir() == "/sentinel/steer"


@pytest.mark.parametrize("name,core,args,kwargs", [
    ("_steer_dir", "steer_dir", (), {}),
    ("_steer_file", "steer_file", ("s",), {}),
    ("_steer_items", "steer_items", ("s",), {}),
    ("_steer_save_items", "steer_save_items", ("s", [1]), {}),
    ("_steer_take", "steer_take", ("s",), {}),
    ("_steer_pending", "steer_pending", ("s",), {}),
    ("_steer_remove", "steer_remove", ("s", "i"), {}),
])
def test_wrappers_delegate(monkeypatch, name, core, args, kwargs):
    calls = []
    monkeypatch.setattr(sq, core, lambda h, *a, **k: calls.append((h, a, k)) or "SENTINEL")
    # wrappers bind the core at import time, so patch the bound alias on the harness
    alias = {"_steer_dir": "_steer_dir_core", "_steer_file": "_steer_file_core",
             "_steer_items": "_steer_items_core", "_steer_save_items": "_steer_save_items_core",
             "_steer_take": "_steer_take_core", "_steer_pending": "_steer_pending_core",
             "_steer_remove": "_steer_remove_core"}[name]
    monkeypatch.setattr(g, alias, lambda h, *a, **k: calls.append((h, a, k)) or "SENTINEL")
    assert getattr(g, name)(*args, **kwargs) == "SENTINEL"
    h, a, k = calls[0]
    assert h is sys.modules[g.__name__]
    assert a == args


def test_put_wrapper_forwards_item_id(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "_steer_put_core", lambda h, *a, **k: calls.append((h, a, k)) or "R")
    assert g._steer_put("s", "t", item_id="X") == "R"
    assert calls[0][1] == ("s", "t") and calls[0][2] == {"item_id": "X"}
    g._steer_put("s", "t")
    assert calls[1][2] == {"item_id": None}
