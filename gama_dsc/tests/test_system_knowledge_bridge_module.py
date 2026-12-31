"""Offline characterization tests for gama_system_knowledge_bridge.system_knowledge_bridge and harness wrapper."""
import os
import re
import time
import types

import gama_system_knowledge_bridge as skb
import gama_harness as g

HEADER = ("\n\nSISTEMSKO ZNANJE (isti izvori kao opencode: pravila, remote, alati, mape; "
          "koristi ovo za pitanja o sistemu i procedurama):\n")


def _ns(workdir, external=False, cache=None, clock=None):
    return types.SimpleNamespace(
        WORKDIR=str(workdir),
        _SYS_KNOW_CACHE=cache if cache is not None else {"at": 0.0, "txt": ""},
        _external_profile=lambda: external,
        _re=re,
        os=os,
        time=types.SimpleNamespace(time=clock or time.time),
    )


def _write(root, rel, text):
    p = os.path.join(str(root), rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)
    return p


def test_external_profile_returns_empty_and_skips_cache(tmp_path):
    _write(tmp_path, "workspace/AGENTS.md", "hello")
    cache = {"at": 0.0, "txt": ""}
    assert skb.system_knowledge_bridge(_ns(tmp_path, external=True, cache=cache)) == ""
    assert cache == {"at": 0.0, "txt": ""}


def test_no_files_gives_empty_and_caches_empty(tmp_path):
    cache = {"at": 0.0, "txt": ""}
    assert skb.system_knowledge_bridge(_ns(tmp_path, cache=cache, clock=lambda: 1000.0)) == ""
    assert cache == {"at": 1000.0, "txt": ""}


def test_discovers_files_in_order_and_shape(tmp_path):
    _write(tmp_path, "workspace/config/AGENTS.md", "cfg rules")
    _write(tmp_path, "workspace/shared/GAMA_SYSTEM_MAP.md", "map line")
    _write(tmp_path, "workspace/AGENTS.md", "root rules")
    _write(tmp_path, "workspace/C:/Users/User/Documents/Default Project/AGENTS.md", "proj rules")
    res = skb.system_knowledge_bridge(_ns(tmp_path))
    assert res.startswith(HEADER)
    body = res[len(HEADER):]
    assert body == ("### AGENTS.md\ncfg rules\n\n### AGENTS.md\nproj rules\n\n"
                    "### GAMA_SYSTEM_MAP.md\nmap line\n\n### AGENTS.md\nroot rules")


def test_missing_and_unreadable_files_skipped(tmp_path):
    _write(tmp_path, "workspace/shared/GAMA_SYSTEM_MAP.md", "only map")
    # a directory where a file is expected -> not isfile -> skipped
    os.makedirs(os.path.join(str(tmp_path), "workspace/AGENTS.md"))
    res = skb.system_knowledge_bridge(_ns(tmp_path))
    assert res == HEADER + "### GAMA_SYSTEM_MAP.md\nonly map"


def test_read_exception_is_swallowed(tmp_path, monkeypatch):
    _write(tmp_path, "workspace/config/AGENTS.md", "a")
    _write(tmp_path, "workspace/AGENTS.md", "b")
    real_open = open

    def bad_open(fp, *a, **k):
        if str(fp).endswith(os.path.join("config", "AGENTS.md")):
            raise PermissionError("nope")
        return real_open(fp, *a, **k)

    monkeypatch.setattr("builtins.open", bad_open)
    res = skb.system_knowledge_bridge(_ns(tmp_path))
    assert res == HEADER + "### AGENTS.md\nb"


def test_secret_lines_filtered(tmp_path):
    text = "\n".join([
        "keep one", "API_KEY=abc", "my secret here", "Password: x", "passwd y",
        "Authorization: Bearer abc123", "sk-abcdefghijkl1234", "token: zzz", "token = zzz",
        "api-key foo", "keep two", "tokens are fine",
    ])
    _write(tmp_path, "workspace/AGENTS.md", text)
    res = skb.system_knowledge_bridge(_ns(tmp_path))
    assert res == HEADER + "### AGENTS.md\nkeep one\nkeep two\ntokens are fine"


def test_all_secret_file_skipped(tmp_path):
    _write(tmp_path, "workspace/AGENTS.md", "password=1\nsecret=2")
    assert skb.system_knowledge_bridge(_ns(tmp_path)) == ""


def test_per_file_cap_truncation(tmp_path):
    _write(tmp_path, "workspace/AGENTS.md", "x" * 7000)  # exactly cap: untouched
    _write(tmp_path, "workspace/config/AGENTS.md", "y" * 9001)  # over cap 9000
    res = skb.system_knowledge_bridge(_ns(tmp_path))
    assert ("y" * 9000 + "\n...[trimmed]") in res
    assert "y" * 9001 not in res
    assert ("x" * 7000) in res and "x" * 7000 + "\n...[trimmed]" not in res


def test_map_cap_12000(tmp_path):
    _write(tmp_path, "workspace/shared/GAMA_SYSTEM_MAP.md", "m" * 13000)
    res = skb.system_knowledge_bridge(_ns(tmp_path))
    assert res.endswith("m" * 12000 + "\n...[trimmed]")


def test_duplicate_realpath_deduped(tmp_path):
    p = _write(tmp_path, "workspace/config/AGENTS.md", "same")
    link = os.path.join(str(tmp_path), "workspace/AGENTS.md")
    os.symlink(p, link)
    res = skb.system_knowledge_bridge(_ns(tmp_path))
    assert res.count("### AGENTS.md") == 1


def test_cache_hit_within_300s(tmp_path):
    _write(tmp_path, "workspace/AGENTS.md", "v1")
    now = [1000.0]
    cache = {"at": 0.0, "txt": ""}
    ns = _ns(tmp_path, cache=cache, clock=lambda: now[0])
    first = skb.system_knowledge_bridge(ns)
    assert "v1" in first and cache["at"] == 1000.0 and cache["txt"] == first
    _write(tmp_path, "workspace/AGENTS.md", "v2")
    now[0] = 1299.0
    assert skb.system_knowledge_bridge(ns) == first
    assert cache["at"] == 1000.0


def test_cache_expiry_at_300s(tmp_path):
    _write(tmp_path, "workspace/AGENTS.md", "v1")
    now = [1000.0]
    cache = {"at": 0.0, "txt": ""}
    ns = _ns(tmp_path, cache=cache, clock=lambda: now[0])
    skb.system_knowledge_bridge(ns)
    _write(tmp_path, "workspace/AGENTS.md", "v2")
    now[0] = 1300.0
    res = skb.system_knowledge_bridge(ns)
    assert "v2" in res and "v1" not in res
    assert cache["at"] == 1300.0 and cache["txt"] == res


def test_empty_cached_txt_is_not_hit(tmp_path):
    _write(tmp_path, "workspace/AGENTS.md", "fresh")
    cache = {"at": 1000.0, "txt": ""}
    res = skb.system_knowledge_bridge(_ns(tmp_path, cache=cache, clock=lambda: 1001.0))
    assert "fresh" in res


def test_bad_cache_at_value_falls_through(tmp_path):
    _write(tmp_path, "workspace/AGENTS.md", "fresh")
    cache = {"at": "garbage", "txt": "stale"}
    res = skb.system_knowledge_bridge(_ns(tmp_path, cache=cache, clock=lambda: 5.0))
    assert "fresh" in res and "stale" not in res


def test_read_only_cache_does_not_break(tmp_path):
    _write(tmp_path, "workspace/AGENTS.md", "ok")

    class RO(dict):
        def __setitem__(self, k, v):
            raise TypeError("ro")

    res = skb.system_knowledge_bridge(_ns(tmp_path, cache=RO()))
    assert "ok" in res


def test_absolute_existing_path_not_joined(tmp_path, monkeypatch):
    # relative path that exists relative to cwd is used as-is rather than joined with WORKDIR
    other = tmp_path / "cwd"
    work = tmp_path / "wd"
    _write(other, "workspace/AGENTS.md", "from cwd")
    _write(work, "workspace/AGENTS.md", "from workdir")
    monkeypatch.chdir(other)
    res = skb.system_knowledge_bridge(_ns(work))
    assert "from cwd" in res and "from workdir" not in res


def test_harness_wrapper_forwards_module(monkeypatch):
    seen = []
    monkeypatch.setattr(g, "_system_knowledge_bridge_core", lambda h: seen.append(h) or "RES")
    assert g._system_knowledge_bridge() == "RES"
    assert seen == [g]


def test_harness_live_external_profile(monkeypatch):
    monkeypatch.setattr(g, "_external_profile", lambda: True)
    assert g._system_knowledge_bridge() == ""


def test_harness_live_cache_dict(monkeypatch, tmp_path):
    monkeypatch.setattr(g, "_external_profile", lambda: False)
    monkeypatch.setattr(g, "_SYS_KNOW_CACHE", {"at": time.time(), "txt": "CACHED"})
    assert g._system_knowledge_bridge() == "CACHED"
