"""Offline characterization tests for gama_hooks_norm.hooks_norm and the
harness wrapper g._hooks_norm. Fake harness namespace; no I/O."""
import shlex
import types

import pytest

import gama_hooks_norm as ghn
import gama_harness as g


def _ns(**over):
    d = dict(
        _HOOK_ALIASES={"PreToolUse": ("pre_tool",), "Stop": ("session_end", "stop")},
        _HOOK_DEFAULT_TIMEOUT=2.0,
        _HOOK_EVENTS=("PreToolUse", "PostToolUse", "Stop"),
        _HOOK_HTTP_MAX_TIMEOUT=5.0,
        _HOOK_HTTP_TIMEOUT=2.0,
        _shlex=shlex,
    )
    d.update(over)
    return types.SimpleNamespace(**d)


def run(data, source="workspace", **over):
    return ghn.hooks_norm(_ns(**over), data, source=source)


# ---------- data shape ----------

@pytest.mark.parametrize("data", [None, [], "x", 5, ()])
def test_non_dict_returns_empty(data):
    assert run(data) == {}


def test_empty_dict_gives_empty_chains_for_all_events():
    assert run({}) == {"PreToolUse": [], "PostToolUse": [], "Stop": []}


def test_hooks_nesting_and_flat():
    nested = run({"hooks": {"PostToolUse": [{"command": "echo hi"}]}})
    flat = run({"PostToolUse": [{"command": "echo hi"}]})
    assert nested == flat
    assert nested["PostToolUse"][0]["argv"] == ["echo", "hi"]


def test_hooks_non_dict_falls_back_to_top_level():
    r = run({"hooks": [1], "PostToolUse": [{"command": "a"}]})
    assert [x["argv"] for x in r["PostToolUse"]] == [["a"]]


def test_unknown_events_ignored_and_non_dict_items_skipped():
    r = run({"Bogus": [{"command": "x"}], "PostToolUse": ["str", 3, None, {"command": "ok"}]})
    assert "Bogus" not in r
    assert [x["argv"] for x in r["PostToolUse"]] == [["ok"]]


def test_event_aliases_appended_after_primary_in_order():
    r = run({"Stop": [{"command": "one"}], "session_end": [{"command": "two"}],
             "stop": [{"command": "three"}]})
    assert [x["argv"] for x in r["Stop"]] == [["one"], ["two"], ["three"]]


def test_alias_non_list_ignored():
    r = run({"pre_tool": {"command": "x"}})
    assert r["PreToolUse"] == []


def test_alias_for_unaliased_event_unused():
    r = run({"pre_tool": [{"command": "x"}]}, _HOOK_ALIASES={})
    assert r["PreToolUse"] == []


# ---------- command / argv ----------

def test_command_string_shlex_split_with_quotes():
    r = run({"PostToolUse": [{"command": "python -c 'print(1)'"}]})
    assert r["PostToolUse"][0]["argv"] == ["python", "-c", "print(1)"]


def test_cmd_key_fallback_and_command_precedence():
    r = run({"PostToolUse": [{"cmd": "a b"}, {"command": "c", "cmd": "d"}]})
    assert [x["argv"] for x in r["PostToolUse"]] == [["a", "b"], ["c"]]


def test_command_list_and_tuple_stringified():
    r = run({"PostToolUse": [{"command": ["x", 1, 2.5]}, {"command": ("y", "z")}]})
    assert [x["argv"] for x in r["PostToolUse"]] == [["x", "1", "2.5"], ["y", "z"]]


def test_shlex_error_drops_item():
    r = run({"PostToolUse": [{"command": "echo 'unterminated"}]})
    assert r["PostToolUse"] == []


def test_shlex_exception_from_fake_dep_drops_item():
    class Boom:
        @staticmethod
        def split(_):
            raise RuntimeError("x")
    r = run({"PostToolUse": [{"command": "a"}]}, _shlex=Boom)
    assert r["PostToolUse"] == []


@pytest.mark.parametrize("cmd", [None, 5, {}, "", "   ", []])
def test_missing_or_empty_command_dropped(cmd):
    assert run({"PostToolUse": [{"command": cmd}]})["PostToolUse"] == []


def test_matcher_coerced_to_str():
    r = run({"PostToolUse": [{"command": "a", "matcher": "Bash|Edit"},
                             {"command": "a"}, {"command": "a", "matcher": 7},
                             {"command": "a", "matcher": None}]})
    assert [x["matcher"] for x in r["PostToolUse"]] == ["Bash|Edit", "", "7", ""]


# ---------- timeouts ----------

@pytest.mark.parametrize("raw,exp", [
    (None, 2.0), (0, 2.0), ("bad", 2.0), (5, 5.0), ("3.5", 3.5),
    (0.01, 0.1), (-4, 0.1), (999, 60.0),
])
def test_command_timeout_default_and_clamp(raw, exp):
    it = {"command": "a"}
    if raw is not None:
        it["timeout_s"] = raw
    assert run({"PostToolUse": [it]})["PostToolUse"][0]["timeout_s"] == exp


def test_custom_default_timeout_used():
    r = run({"PostToolUse": [{"command": "a"}]}, _HOOK_DEFAULT_TIMEOUT=7.0)
    assert r["PostToolUse"][0]["timeout_s"] == 7.0


# ---------- on_error ----------

@pytest.mark.parametrize("oe", ["block", "DENY", " fail_closed ", "closed"])
def test_on_error_block_values(oe):
    for ev in ("PreToolUse", "PostToolUse"):
        r = run({ev: [{"command": "a", "on_error": oe}]})
        assert r[ev][0]["on_error"] == "block"


@pytest.mark.parametrize("oe", ["allow", "ignore", "whatever"])
def test_on_error_other_values_allow_even_for_pretool(oe):
    r = run({"PreToolUse": [{"command": "a", "on_error": oe}]})
    assert r["PreToolUse"][0]["on_error"] == "allow"


def test_on_error_default_pretool_blocks_others_allow():
    r = run({"PreToolUse": [{"command": "a"}], "PostToolUse": [{"command": "a"}],
             "Stop": [{"command": "a", "on_error": None}]})
    assert r["PreToolUse"][0]["on_error"] == "block"
    assert r["PostToolUse"][0]["on_error"] == "allow"
    assert r["Stop"][0]["on_error"] == "allow"


# ---------- http ----------

def test_http_type_item_itself_is_config():
    r = run({"PostToolUse": [{"type": "HTTP", "url": " http://x/y "}]})
    e = r["PostToolUse"][0]
    assert e["argv"] == []
    assert e["http"] == {"url": "http://x/y", "method": "POST", "headers": {}, "timeout_s": 2.0}
    assert e["timeout_s"] == 2.0


def test_http_nested_dict_with_argv_present():
    r = run({"PostToolUse": [{"command": "a b", "timeout_s": 30,
                              "http": {"url": "u", "method": "get",
                                       "headers": {"A": 1, 2: "b"}, "timeout_ms": 1500}}]})
    e = r["PostToolUse"][0]
    assert e["argv"] == ["a", "b"]
    assert e["http"] == {"url": "u", "method": "GET", "headers": {"A": "1", "2": "b"},
                         "timeout_s": 1.5}
    assert e["timeout_s"] == 1.5  # http timeout overrides timeout_s


@pytest.mark.parametrize("m,exp", [("put", "PUT"), ("PATCH", "PATCH"), ("delete", "POST"),
                                   ("", "POST"), (None, "POST")])
def test_http_method_validation(m, exp):
    it = {"type": "http", "url": "u"}
    if m is not None:
        it["method"] = m
    assert run({"PostToolUse": [it]})["PostToolUse"][0]["http"]["method"] == exp


@pytest.mark.parametrize("ms,exp", [(None, 2.0), (50, 0.1), (3000, 3.0), (999999, 5.0),
                                    ("bad", 2.0), (-100, 0.1)])
def test_http_timeout_default_clamp_and_max(ms, exp):
    it = {"type": "http", "url": "u"}
    if ms is not None:
        it["timeout_ms"] = ms
    assert run({"PostToolUse": [it]})["PostToolUse"][0]["http"]["timeout_s"] == exp


def test_http_max_timeout_dep_respected():
    r = run({"PostToolUse": [{"type": "http", "url": "u", "timeout_ms": 9000}]},
            _HOOK_HTTP_MAX_TIMEOUT=8.0)
    assert r["PostToolUse"][0]["http"]["timeout_s"] == 8.0


def test_http_default_timeout_dep_used():
    r = run({"PostToolUse": [{"type": "http", "url": "u"}]}, _HOOK_HTTP_TIMEOUT=4.0)
    assert r["PostToolUse"][0]["http"]["timeout_s"] == 4.0


@pytest.mark.parametrize("it", [
    {"type": "http"}, {"type": "http", "url": "  "}, {"type": "http", "url": None},
    {"http": {"url": ""}}, {"http": "notdict", "type": "x"}, {"type": "ftp", "url": "u"},
])
def test_http_without_url_or_command_dropped(it):
    assert run({"PostToolUse": [it]})["PostToolUse"] == []


def test_http_headers_non_dict_becomes_empty():
    r = run({"PostToolUse": [{"type": "http", "url": "u", "headers": ["a"]}]})
    assert r["PostToolUse"][0]["http"]["headers"] == {}


# ---------- source / ordering ----------

def test_source_default_and_custom():
    d = {"PostToolUse": [{"command": "a"}]}
    assert run(d)["PostToolUse"][0]["source"] == "workspace"
    assert run(d, source="user")["PostToolUse"][0]["source"] == "user"


def test_multiple_hooks_ordered_and_full_shape():
    r = run({"hooks": {"PreToolUse": [{"command": "first", "matcher": "Bash"},
                                      {"command": "second", "on_error": "allow"}],
                       "pre_tool": [{"command": "third"}],
                       "PostToolUse": [{"command": "p"}]}}, source="s")
    assert list(r) == ["PreToolUse", "PostToolUse", "Stop"]
    assert r["PreToolUse"] == [
        {"matcher": "Bash", "argv": ["first"], "http": None, "timeout_s": 2.0,
         "source": "s", "on_error": "block"},
        {"matcher": "", "argv": ["second"], "http": None, "timeout_s": 2.0,
         "source": "s", "on_error": "allow"},
        {"matcher": "", "argv": ["third"], "http": None, "timeout_s": 2.0,
         "source": "s", "on_error": "block"},
    ]
    assert len(r["PostToolUse"]) == 1 and r["Stop"] == []


# ---------- harness wrapper ----------

def test_wrapper_default_source(monkeypatch):
    seen = {}

    def fake(h, data, source="workspace"):
        seen.update(h=h, data=data, source=source)
        return {"ok": 1}

    monkeypatch.setattr(g, "_hooks_norm_core", fake)
    assert g._hooks_norm({"a": 1}) == {"ok": 1}
    assert seen["data"] == {"a": 1}
    assert seen["source"] == "workspace"
    assert seen["h"] is g


def test_wrapper_forwards_keyword_and_positional_source(monkeypatch):
    calls = []
    monkeypatch.setattr(g, "_hooks_norm_core",
                        lambda h, d, source="workspace": calls.append(source) or {})
    g._hooks_norm({}, source="user")
    g._hooks_norm({}, "global")
    assert calls == ["user", "global"]


def test_wrapper_live_harness_integration():
    r = g._hooks_norm({"PreToolUse": [{"command": "echo 'a b'", "matcher": "Bash"}]},
                      source="t")
    e = r["PreToolUse"][0]
    assert e["argv"] == ["echo", "a b"] and e["source"] == "t"
    assert e["on_error"] == "block" and e["matcher"] == "Bash"
    assert set(r) == set(g._HOOK_EVENTS)
