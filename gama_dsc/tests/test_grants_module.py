"""Offline characterization tests for gama_grants and the harness wrappers."""
import json
import os
import stat
import threading
import time
import types

import pytest

import gama_grants as gg
import gama_harness as g


def _ns(tmp_path, **kw):
    h = types.SimpleNamespace()
    h._GRANT_FILE = str(tmp_path / "sub" / "grants.json")
    h._GRANT_D = {}
    h._GRANT_LOCK = threading.RLock()
    h._GRANT_IO_LOCK = threading.Lock()
    h._GRANT_CACHE = {"sig": None, "ts": 0.0}
    h._GRANT_GEN = {"n": 0}
    h._GRANT_TTL = 12 * 3600
    h._cur_sid_any = lambda: "cur"
    h.logs = []
    h.log = lambda m: h.logs.append(m)
    h.os = os
    h.json = json
    h.time = time
    h._grant_load = lambda: gg.grant_load(h)
    h._grant_save = lambda: gg.grant_save(h)
    h._grant_set = lambda sid, level="full", ttl=None: gg.grant_set(h, sid, level=level, ttl=ttl)
    h._grant_info = lambda sid=None: gg.grant_info(h, sid=sid)
    for k, v in kw.items():
        setattr(h, k, v)
    return h


def _write(h, data):
    os.makedirs(os.path.dirname(h._GRANT_FILE), exist_ok=True)
    with open(h._GRANT_FILE, "w") as f:
        f.write(data if isinstance(data, str) else json.dumps(data))


class _OSWrap:
    """os proxy with optional overrides."""

    def __init__(self, **over):
        self._over = over

    def __getattr__(self, n):
        if n in self._over:
            return self._over[n]
        return getattr(os, n)


# ---------- load ----------
def test_load_missing_file_sets_cache(tmp_path):
    h = _ns(tmp_path)
    gg.grant_load(h)
    assert h._GRANT_D == {}
    assert h._GRANT_CACHE["sig"] == ("missing", 0)
    assert h._GRANT_CACHE["ts"] > 0


def test_load_corrupt_file_yields_empty(tmp_path):
    h = _ns(tmp_path)
    _write(h, "{not json")
    gg.grant_load(h)
    assert h._GRANT_D == {}
    assert h._GRANT_CACHE["sig"][0] != "missing"


def test_load_parses_both_formats_and_drops_expired(tmp_path):
    h = _ns(tmp_path)
    now = time.time()
    _write(h, {"a": now + 100, "b": {"exp": now + 100, "level": "superadmin"},
               "c": now - 5, "d": {"exp": now - 5}, "e": {"exp": now + 50},
               "f": "garbage", "g": None})
    gg.grant_load(h)
    assert set(h._GRANT_D) == {"a", "b", "e"}
    assert h._GRANT_D["a"] == pytest.approx(now + 100)
    assert h._GRANT_D["b"]["level"] == "superadmin"
    assert h._GRANT_D["e"]["level"] == "full"


def test_load_non_dict_json_ignored(tmp_path):
    h = _ns(tmp_path)
    _write(h, "[1, 2]")
    gg.grant_load(h)
    assert h._GRANT_D == {}


def test_load_noop_when_dict_populated(tmp_path):
    h = _ns(tmp_path)
    h._GRANT_D["x"] = {"exp": time.time() + 100, "level": "full"}
    _write(h, {"y": time.time() + 100})
    gg.grant_load(h)
    assert set(h._GRANT_D) == {"x"}
    assert h._GRANT_CACHE["sig"] is None


def test_load_cache_hit_skips_reread(tmp_path):
    h = _ns(tmp_path)
    _write(h, {"a": time.time() + 100})
    gg.grant_load(h)
    assert "a" in h._GRANT_D
    h._GRANT_D.clear()
    gg.grant_load(h)  # same sig, fresh ts -> cached, no reload
    assert h._GRANT_D == {}


def test_load_cache_expired_rereads(tmp_path):
    h = _ns(tmp_path)
    _write(h, {"a": time.time() + 100})
    gg.grant_load(h)
    h._GRANT_D.clear()
    h._GRANT_CACHE["ts"] = time.time() - 10
    gg.grant_load(h)
    assert "a" in h._GRANT_D


def test_load_generation_change_discards_result(tmp_path):
    h = _ns(tmp_path)
    _write(h, {"a": time.time() + 100})
    real_stat = os.stat

    def stat_bump(p):
        h._GRANT_GEN["n"] += 1  # simulate concurrent revoke during read
        return real_stat(p)

    h.os = _OSWrap(stat=stat_bump)
    gg.grant_load(h)
    assert h._GRANT_D == {}
    assert h._GRANT_CACHE["sig"] is None


def test_load_swallows_exceptions(tmp_path):
    h = _ns(tmp_path)
    h._GRANT_LOCK = None
    gg.grant_load(h)  # must not raise


# ---------- save ----------
def test_save_writes_json_with_0600(tmp_path):
    h = _ns(tmp_path)
    h._GRANT_D["s"] = {"exp": 123.0, "level": "full"}
    h._GRANT_CACHE.update(sig=("x", 1), ts=5.0)
    assert gg.grant_save(h) is True
    assert json.load(open(h._GRANT_FILE)) == {"s": {"exp": 123.0, "level": "full"}}
    assert stat.S_IMODE(os.stat(h._GRANT_FILE).st_mode) == 0o600
    assert h._GRANT_CACHE == {"sig": None, "ts": 0.0}
    assert [p for p in os.listdir(os.path.dirname(h._GRANT_FILE)) if ".tmp." in p] == []


def test_save_creates_missing_dir(tmp_path):
    h = _ns(tmp_path)
    assert not os.path.isdir(os.path.dirname(h._GRANT_FILE))
    assert gg.grant_save(h) is True
    assert os.path.isfile(h._GRANT_FILE)


def test_save_failure_returns_false(tmp_path):
    h = _ns(tmp_path)
    blocker = tmp_path / "blocker"
    blocker.write_text("x")
    h._GRANT_FILE = str(blocker / "grants.json")
    assert gg.grant_save(h) is False


def test_save_replace_error_returns_false_and_keeps_cache(tmp_path):
    h = _ns(tmp_path)
    h._GRANT_CACHE.update(sig=("x", 1), ts=5.0)

    def bad_replace(a, b):
        raise OSError("boom")

    h.os = _OSWrap(replace=bad_replace)
    assert gg.grant_save(h) is False
    assert h._GRANT_CACHE["sig"] == ("x", 1)


def test_save_chmod_error_ignored(tmp_path):
    h = _ns(tmp_path)

    def bad_chmod(*a):
        raise OSError("no")

    h.os = _OSWrap(chmod=bad_chmod)
    assert gg.grant_save(h) is True


# ---------- set ----------
def test_set_empty_sid_false(tmp_path):
    h = _ns(tmp_path)
    assert gg.grant_set(h, "") is False
    assert gg.grant_set(h, None) is False
    assert h.logs == []


def test_set_full_default_ttl_and_persist(tmp_path):
    h = _ns(tmp_path)
    t0 = time.time()
    assert gg.grant_set(h, "sid1") is True
    e = h._GRANT_D["sid1"]
    assert e["level"] == "full"
    assert e["exp"] == pytest.approx(t0 + h._GRANT_TTL, abs=5)
    assert h._GRANT_GEN["n"] == 1
    assert "sid1" in json.load(open(h._GRANT_FILE))
    assert any(m.startswith("SESSION_GRANT_V1") and "full" in m and "12.0 h" in m for m in h.logs)


def test_set_admin_alias_and_unknown_level(tmp_path):
    h = _ns(tmp_path)
    gg.grant_set(h, "a", "ADMIN")
    gg.grant_set(h, "b", "weird")
    assert h._GRANT_D["a"]["level"] == "superadmin"
    assert h._GRANT_D["b"]["level"] == "full"


@pytest.mark.parametrize("ttl,expected", [(1, 60.0), (10 ** 9, 30 * 86400.0), (3600, 3600.0)])
def test_set_ttl_clamped(tmp_path, ttl, expected):
    h = _ns(tmp_path)
    t0 = time.time()
    gg.grant_set(h, "s", "full", ttl)
    assert h._GRANT_D["s"]["exp"] - t0 == pytest.approx(expected, abs=5)


@pytest.mark.parametrize("lv", ["none", "off", "revoke", "ukini", "0", "false", " NONE "])
def test_set_revoke_levels(tmp_path, lv):
    h = _ns(tmp_path)
    gg.grant_set(h, "s", "full")
    n = h._GRANT_GEN["n"]
    assert gg.grant_set(h, "s", lv) is True
    assert "s" not in h._GRANT_D
    assert h._GRANT_GEN["n"] == n + 1
    assert json.load(open(h._GRANT_FILE)) == {}
    assert any("grant povucen" in m for m in h.logs)


def test_set_no_downgrade_superadmin(tmp_path):
    h = _ns(tmp_path)
    gg.grant_set(h, "s", "superadmin")
    n = h._GRANT_GEN["n"]
    assert gg.grant_set(h, "s", "full") is True
    assert h._GRANT_D["s"]["level"] == "superadmin"
    assert h._GRANT_GEN["n"] == n
    assert any("zadrzan" in m for m in h.logs)


def test_set_upgrade_and_expired_superadmin_replaced(tmp_path):
    h = _ns(tmp_path)
    gg.grant_set(h, "s", "full")
    gg.grant_set(h, "s", "superadmin")
    assert h._GRANT_D["s"]["level"] == "superadmin"
    h._GRANT_D["s"] = {"exp": time.time() - 1, "level": "superadmin"}
    gg.grant_set(h, "s", "full")
    assert h._GRANT_D["s"]["level"] == "full"


def test_set_legacy_float_old_value_replaced(tmp_path):
    h = _ns(tmp_path)
    h._GRANT_D["s"] = time.time() + 1000
    gg.grant_set(h, "s", "superadmin")
    assert h._GRANT_D["s"]["level"] == "superadmin"


def test_set_save_failure_returns_false_without_log(tmp_path):
    h = _ns(tmp_path)
    h._grant_save = lambda: False
    assert gg.grant_set(h, "s") is False
    assert h.logs == []
    assert "s" in h._GRANT_D


def test_set_log_truncates_sid(tmp_path):
    h = _ns(tmp_path)
    gg.grant_set(h, "x" * 50)
    assert "x" * 24 in h.logs[-1] and "x" * 25 not in h.logs[-1]


# ---------- info / level / active ----------
def test_info_unknown_sid(tmp_path):
    h = _ns(tmp_path)
    assert gg.grant_info(h, "nobody") == (False, "", 0.0)


def test_info_explicit_sid_dict_and_float(tmp_path):
    h = _ns(tmp_path)
    h._GRANT_D["a"] = {"exp": time.time() + 100, "level": "superadmin"}
    h._GRANT_D["b"] = time.time() + 100
    a = gg.grant_info(h, "a")
    b = gg.grant_info(h, "b")
    assert a[0] is True and a[1] == "superadmin" and a[2] == pytest.approx(100, abs=3)
    assert b[:2] == (True, "full")


def test_info_uses_current_sid(tmp_path):
    h = _ns(tmp_path)
    h._GRANT_D["cur"] = {"exp": time.time() + 100, "level": "full"}
    assert gg.grant_info(h)[:2] == (True, "full")
    assert gg.grant_info(h, "")[:2] == (True, "full")
    assert gg.grant_info(h, "other") == (False, "", 0.0)


def test_info_current_sid_failure_or_empty(tmp_path):
    h = _ns(tmp_path)

    def boom():
        raise RuntimeError

    h._cur_sid_any = boom
    assert gg.grant_info(h) == (False, "", 0.0)
    h._cur_sid_any = lambda: ""
    assert gg.grant_info(h) == (False, "", 0.0)


def test_info_expired_cleans_up(tmp_path):
    h = _ns(tmp_path)
    h._GRANT_D["old"] = {"exp": time.time() - 5, "level": "full"}
    h._GRANT_D["keep"] = {"exp": time.time() + 500, "level": "full"}
    h._grant_load = lambda: None
    n = h._GRANT_GEN["n"]
    assert gg.grant_info(h, "old") == (False, "", 0.0)
    assert "old" not in h._GRANT_D and "keep" in h._GRANT_D
    assert h._GRANT_GEN["n"] == n + 1


def test_info_loads_from_disk(tmp_path):
    h = _ns(tmp_path)
    _write(h, {"disk": {"exp": time.time() + 100, "level": "superadmin"}})
    assert gg.grant_info(h, "disk")[:2] == (True, "superadmin")


def test_info_exception_returns_default(tmp_path):
    h = _ns(tmp_path)

    def boom():
        raise RuntimeError

    h._grant_load = boom
    assert gg.grant_info(h, "a") == (False, "", 0.0)


def test_level_and_active(tmp_path):
    h = _ns(tmp_path)
    gg.grant_set(h, "s", "superadmin")
    assert gg.grant_level(h, "s") == "superadmin"
    assert gg.grant_active(h, "s") is True
    assert gg.grant_level(h, "zz") == ""
    assert gg.grant_active(h, "zz") is False


def test_level_active_forward_sid(tmp_path):
    h = _ns(tmp_path)
    seen = []

    def fake_info(sid=None):
        seen.append(sid)
        return (True, "lv", 1.0)

    h._grant_info = fake_info
    assert gg.grant_level(h) == "lv"
    assert gg.grant_active(h, "q") is True
    assert seen == [None, "q"]


# ---------- harness wrappers / live seams ----------
@pytest.fixture
def live(tmp_path, monkeypatch):
    monkeypatch.setattr(g, "_GRANT_FILE", str(tmp_path / "live" / "grants.json"))
    monkeypatch.setattr(g, "_GRANT_D", {})
    monkeypatch.setattr(g, "_GRANT_CACHE", {"sig": None, "ts": 0.0})
    monkeypatch.setattr(g, "_GRANT_GEN", {"n": 0})
    monkeypatch.setattr(g, "log", lambda *a, **k: None)
    return g


def test_wrapper_set_info_level_active_roundtrip(live):
    assert live._grant_set("W", "superadmin", 3600) is True
    assert live._grant_level("W") == "superadmin"
    assert live._grant_active("W") is True
    a, lv, rem = live._grant_info("W")
    assert a and lv == "superadmin" and 3500 < rem <= 3600
    assert json.load(open(live._GRANT_FILE))["W"]["level"] == "superadmin"
    assert live._grant_set("W", "none") is True
    assert live._grant_active("W") is False


def test_wrapper_seam_grant_file_respected(live, tmp_path):
    new = tmp_path / "other.json"
    live._GRANT_FILE = str(new)
    live._grant_set("Z")
    assert new.exists()


def test_wrapper_save_load_use_live_state(live):
    live._GRANT_D["L"] = {"exp": time.time() + 100, "level": "full"}
    assert live._grant_save() is True
    live._GRANT_D.clear()
    live._GRANT_CACHE.update(sig=None, ts=0.0)
    live._grant_load()
    assert live._GRANT_D["L"]["level"] == "full"


def test_wrapper_forwarding_args(live, monkeypatch):
    calls = []

    def fake_core(h, sid, level="full", ttl=None):
        calls.append((h, sid, level, ttl))
        return "R"

    monkeypatch.setattr(g, "_grant_set_core", fake_core)
    assert g._grant_set("s", "admin", 99.0) == "R"
    assert calls == [(g, "s", "admin", 99.0)]
    seen = []

    def fake_info(sid=None):
        seen.append(sid)
        return (True, "x", 2.0)

    monkeypatch.setattr(g, "_grant_info", fake_info)
    assert g._grant_level("a") == "x"
    assert g._grant_active() is True
    assert seen == ["a", None]


def test_core_resolves_live_grant_save_seam(live, monkeypatch):
    monkeypatch.setattr(g, "_grant_save", lambda: False)
    assert gg.grant_set(g, "S") is False
