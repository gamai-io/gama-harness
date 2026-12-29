# -*- coding: utf-8 -*-
"""Offline tests for gama_code_api (pure stdlib, no network)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import gama_code_api as api


def rule(tool, pattern, decision):
    return {"tool": tool, "pattern": pattern, "decision": decision}


# --- virtual_url_to_path ---------------------------------------------------

def test_url_path_passthrough_and_query():
    assert api.virtual_url_to_path("/jobs") == (True, "/jobs", "")
    ok, path, err = api.virtual_url_to_path("/jobs/123?x=1&y=2")
    assert ok is True and path == "/jobs/123?x=1&y=2" and err == ""


def test_url_virtual_schemes():
    assert api.virtual_url_to_path("opencode://jobs/123?x=1") == (True, "/jobs/123?x=1", "")
    assert api.virtual_url_to_path("opencode://sessions") == (True, "/sessions", "")
    assert api.virtual_url_to_path("gama://sessions/abc") == (True, "/sessions/abc", "")
    assert api.virtual_url_to_path("opencode:///jobs") == (True, "/jobs", "")


def test_url_rejects_other_schemes_and_empty():
    for bad in ("", "opencode://", "gama://", "http://example.com/x",
                "file:///etc/passwd", "javascript:alert(1)", "ftp://host/x",
                "jobs/123", "opencode:jobs"):
        ok, path, err = api.virtual_url_to_path(bad)
        assert ok is False and path == "" and err, bad


def test_url_rejects_traversal_raw_and_encoded():
    for bad in ("/jobs/../etc", "/../etc", "/jobs/%2e%2e/etc",
                "/jobs/%2E%2E/etc", "/jobs/.%2e/etc",
                "/jobs/%2e%2e%2fetc", "/jobs/%2e%2e"):
        ok, path, err = api.virtual_url_to_path(bad)
        assert ok is False and path == "" and "traversal" in err, bad
    # Percent-decoded only once: double encoding is not treated as dot-dot.
    ok, path, err = api.virtual_url_to_path("/jobs/%252e%252e/etc")
    assert ok is True and path == "/jobs/%252e%252e/etc"


def test_url_rejects_backslash_control_fragment_and_charset():
    for bad in ("/jobs\\..\\etc", "/jobs%5c..", "/jobs\n", "/jobs\x00",
                "/jobs\x7f", "/jobs%00", "/jobs/%0a", "/jobs#frag",
                "opencode://jobs#frag", "/jobs with space", "/caf\u00e9",
                "/jobs/<script>", "/jobs/%zz"):
        ok, path, err = api.virtual_url_to_path(bad)
        assert ok is False and path == "" and err, repr(bad)


def test_url_length_boundary():
    good = "/" + "a" * 1999
    assert len(good) == 2000
    assert api.virtual_url_to_path(good)[0] is True
    bad = "/" + "a" * 2000
    assert len(bad) == 2001
    assert api.virtual_url_to_path(bad)[0] is False


def test_url_non_string_fails_closed():
    for bad in (None, 123, ["/jobs"], {}):
        ok, path, err = api.virtual_url_to_path(bad)
        assert ok is False and path == "" and err


# --- normalize_request -----------------------------------------------------

def test_normalize_method_and_path():
    assert api.normalize_request("get", "/jobs") == (True, "GET", "/jobs", "", "")
    assert api.normalize_request("Post", "/jobs/") == (True, "POST", "/jobs", "", "")
    assert api.normalize_request("GET", "/jobs//123///") == (True, "GET", "/jobs/123", "", "")
    assert api.normalize_request("GET", "/") == (True, "GET", "/", "", "")
    assert api.normalize_request("GET", "///") == (True, "GET", "/", "", "")


def test_normalize_query_preserved():
    ok, m, clean, query, err = api.normalize_request("GET", "/jobs/?a=1&b=2")
    assert ok is True and m == "GET" and clean == "/jobs" and query == "a=1&b=2" and err == ""
    ok, m, clean, query, err = api.normalize_request("GET", "/jobs")
    assert ok is True and query == ""


def test_normalize_method_restrictions():
    for bad in ("PUT", "DELETE", "PATCH", "HEAD", "OPTIONS", "", " get post "):
        ok, m, clean, query, err = api.normalize_request(bad, "/jobs")
        assert ok is False and m == "" and err, bad


def test_normalize_rejects_bad_paths():
    for bad in ("jobs", "", "/jobs/../etc", "/jobs/%2e%2e/etc",
                "/jobs\\etc", "/jobs\n", "/jobs#frag", "/jobs/%00",
                "/jobs with space", "/jobs/%zz", "/" + "a" * 2000):
        ok, m, clean, query, err = api.normalize_request("GET", bad)
        assert ok is False and err, repr(bad)


def test_normalize_non_string_inputs_fail_closed():
    ok, m, clean, query, err = api.normalize_request(None, "/jobs")
    assert ok is False and err
    ok, m, clean, query, err = api.normalize_request("GET", None)
    assert ok is False and err
    ok, m, clean, query, err = api.normalize_request("GET", ["/jobs"])
    assert ok is False and err


# --- parse_rule_pattern / match_rule --------------------------------------

def test_parse_rule_pattern_variants():
    assert api.parse_rule_pattern("GET /jobs") == (True, "GET", "/jobs", "")
    assert api.parse_rule_pattern("post /mcp/servers/*") == (True, "POST", "/mcp/servers/*", "")
    assert api.parse_rule_pattern("GET /sessions*") == (True, "GET", "/sessions*", "")
    assert api.parse_rule_pattern("* /jobs") == (True, "*", "/jobs", "")
    assert api.parse_rule_pattern("/jobs") == (True, "*", "/jobs", "")


def test_parse_rule_pattern_invalid():
    for bad in ("", "   ", None, 42, "GET", "PUT /jobs", "DELETE /jobs",
                "GET jobs", "GET /jobs/../x", "GET /jobs/%2e%2e/x",
                "GET /jobs\\x", "GET /jobs\n", "GET /jobs#x",
                "GET /" + "a" * 201):
        ok, m, p, err = api.parse_rule_pattern(bad)
        assert ok is False and err, repr(bad)
    ok, m, p, err = api.parse_rule_pattern("GET /" + "a" * 199)
    assert ok is True and m == "GET" and p == "/" + "a" * 199
    assert len(p) == 200


def test_match_rule_basic_and_wildcards():
    assert api.match_rule("GET", "/jobs", "GET /jobs") is True
    assert api.match_rule("get", "/jobs", "GET /jobs") is True
    assert api.match_rule("GET", "/jobs", "* /jobs") is True
    assert api.match_rule("POST", "/jobs", "/jobs") is True
    assert api.match_rule("POST", "/mcp/servers/abc", "POST /mcp/servers/*") is True
    assert api.match_rule("GET", "/sessions/123", "GET /sessions*") is True
    assert api.match_rule("GET", "/sessions/123", "GET /jobs*") is False


def test_match_rule_query_ignored_and_path_case_sensitive():
    assert api.match_rule("GET", "/jobs?x=1", "GET /jobs") is True
    assert api.match_rule("GET", "/Jobs", "GET /jobs") is False
    assert api.match_rule("GET", "/jobs", "GET /Jobs") is False
    assert api.match_rule("GET", "/jobs", "POST /jobs") is False


def test_match_rule_invalid_inputs_false():
    assert api.match_rule("PUT", "/jobs", "PUT /jobs") is False
    assert api.match_rule("GET", "../jobs", "GET /jobs") is False
    assert api.match_rule("GET", "/jobs/../x", "* /jobs") is False
    assert api.match_rule("GET", "/jobs#x", "GET /jobs") is False
    assert api.match_rule("GET", "/jobs", "BAD") is False
    assert api.match_rule(None, "/jobs", "GET /jobs") is False
    assert api.match_rule("GET", None, "GET /jobs") is False


# --- check -----------------------------------------------------------------

def test_check_default_modes_allow_unless_rule():
    for mode in ("default", "yolo", "ask", None, "", "unknown"):
        res = api.check("GET", "/jobs", rules=[], mode=mode)
        assert res["allow"] is True
        assert res["effect"] == "allow"
        assert res["rule"] == "default"
        assert res["reason"] == "default mode"
        assert res["method"] == "GET"
        assert res["path"] == "/jobs"


def test_check_plan_default_deny():
    res = api.check("GET", "/jobs", rules=None, mode="plan")
    assert res["allow"] is False
    assert res["effect"] == "deny"
    assert res["rule"] == "default"
    assert res["reason"] == "plan mode: gama_api disabled by default"
    res2 = api.check("POST", "/jobs/", mode="PLAN")
    assert res2["allow"] is False and res2["path"] == "/jobs"


def test_check_explicit_rules_override_defaults():
    allow_rule = rule("gama_api", "GET /jobs", "allow")
    res = api.check("GET", "/jobs", rules=[allow_rule], mode="plan")
    assert res["allow"] is True and res["effect"] == "allow"
    assert res["rule"] == "gama_api:GET /jobs"

    # deny wins even in yolo/default, and even with an allow rule present
    rules = [allow_rule, rule("opencode_api", "GET /jobs", "deny")]
    for mode in ("default", "yolo", "ask", "plan"):
        res = api.check("GET", "/jobs", rules=rules, mode=mode)
        assert res["allow"] is False and res["effect"] == "deny"
        assert res["rule"] == "opencode_api:GET /jobs"


def test_check_precedence_deny_gt_ask_gt_allow():
    allow_r = rule("gama_api", "POST /jobs", "allow")
    ask_r = rule("opencode_api", "POST /sessions*", "ask")
    deny_r = rule("gama_api", "POST /jobs/*", "deny")

    # ask beats allow, regardless of list order
    res = api.check("POST", "/sessions/1", rules=[allow_r, ask_r], mode="yolo")
    assert res["allow"] is False and res["effect"] == "ask"
    assert res["reason"] == "approval_required"
    assert res["rule"] == "opencode_api:POST /sessions*"

    # ask alone in plan mode still asks (not silently allowed)
    res = api.check("POST", "/sessions/1", rules=[ask_r], mode="plan")
    assert res["allow"] is False and res["effect"] == "ask"

    # deny beats ask and allow
    ask_all = [
        rule("gama_api", "POST /jobs/1", "allow"),
        rule("opencode_api", "POST /jobs/*", "ask"),
        deny_r,
    ]
    res = api.check("POST", "/jobs/1", rules=ask_all, mode="yolo")
    assert res["allow"] is False and res["effect"] == "deny"
    assert res["rule"] == "gama_api:POST /jobs/*"


def test_check_tool_filter_and_invalid_rules_ignored():
    rules = [
        None, 42, "nope", {},
        rule("shell", "GET /jobs", "deny"),
        rule("gama_api_tool", "GET /jobs", "deny"),
        rule("gama_api", "PUT /jobs", "deny"),
        rule("gama_api", "GET /jobs", "maybe"),
        rule("opencode_api", "GET /jobs/../x", "deny"),
        rule(" GAMA_API ", "GET /jobs", "allow"),
    ]
    res = api.check("GET", "/jobs", rules=rules, mode="plan")
    assert res["allow"] is True
    assert res["effect"] == "allow"
    assert res["rule"] == "gama_api:GET /jobs"


def test_check_opencode_api_and_ask_tool_accepted():
    res = api.check("GET", "/sessions", rules=[rule("OPENCODE_API", "/sessions", "ask")], mode="default")
    assert res["allow"] is False and res["effect"] == "ask"
    assert res["rule"] == "opencode_api:/sessions"
    assert res["reason"] == "approval_required"


def test_check_query_not_matched_in_pattern():
    # Patterns match the request path without query.
    res = api.check("GET", "/jobs?x=1", rules=[rule("gama_api", "GET /jobs", "deny")])
    assert res["allow"] is False and res["path"] == "/jobs"


def test_check_fail_closed_malformed_inputs():
    for method, path in (("PUT", "/jobs"), (None, "/jobs"), ("GET", None),
                         ("GET", "jobs"), ("GET", "/jobs/../x"),
                         ("GET", "/jobs\x00"), ("GET", "/jobs#x")):
        res = api.check(method, path, rules=[rule("gama_api", "* /*", "allow")])
        assert res["allow"] is False and res["effect"] == "deny", (method, path)
        assert set(res) >= {"allow", "effect", "rule", "reason", "method", "path"}

    # Malformed rules container fails closed.
    for bad_rules in ("garbage", 123, {"tool": "gama_api"}):
        res = api.check("GET", "/jobs", rules=bad_rules)
        assert res["allow"] is False and res["effect"] == "deny"

    # None means "no rules" (normal default), not malformed.
    assert api.check("GET", "/jobs", rules=None)["allow"] is True


def test_check_never_raises_on_hostile_rules():
    class Boom(dict):
        def get(self, *_a, **_kw):
            raise RuntimeError("boom")

    rules = [Boom(), rule("gama_api", "GET /jobs", "allow")]
    res = api.check("GET", "/jobs", rules=rules, mode="plan")
    # Hostile entry skipped; valid entry still evaluated.
    assert res["allow"] is True
    res2 = api.check("GET", "/jobs", rules=[Boom()], mode="default")
    assert res2["allow"] is True and res2["rule"] == "default"


# --- summary ---------------------------------------------------------------

def test_summary_valid_and_invalid_rules():
    rules = [
        rule("gama_api", "GET /jobs", "allow"),
        rule("OPENCODE_API", "post /mcp/servers/*", "ask"),
        rule("other", "GET /jobs", "deny"),
        rule("gama_api", "PUT /jobs", "deny"),
        rule("gama_api", "GET /jobs", "maybe"),
        None,
    ]
    out = api.summary(rules)
    assert out["default"] == {"plan": "deny", "other": "allow"}
    assert len(out["rules"]) == 2
    assert out["rules"][0]["tool"] == "gama_api"
    assert out["rules"][0]["method"] == "GET"
    assert out["rules"][0]["path"] == "/jobs"
    assert out["rules"][0]["decision"] == "allow"
    assert out["rules"][1]["tool"] == "opencode_api"
    assert out["rules"][1]["method"] == "POST"
    assert out["rules"][1]["path"] == "/mcp/servers/*"
    assert out["rules"][1]["decision"] == "ask"


def test_summary_handles_malformed_container():
    assert api.summary(None)["rules"] == []
    assert api.summary("garbage")["rules"] == []
    assert api.summary([None, 1, "x"])["rules"] == []


# --- module hygiene --------------------------------------------------------

def test_module_is_pure_stdlib_and_no_secrets():
    import ast

    src = open(api.__file__, "r", encoding="utf-8").read()
    tree = ast.parse(src)
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imported.add(node.module.split(".")[0])
    assert imported <= {"__future__", "fnmatch", "re", "urllib"}
    assert "gama_harness" not in imported
    assert "socket" not in imported and "logging" not in imported
    # No hardcoded credential-looking literals.
    low = src.lower()
    for marker in ("sk-", "api_key =", "password =", "bearer "):
        assert marker not in low
