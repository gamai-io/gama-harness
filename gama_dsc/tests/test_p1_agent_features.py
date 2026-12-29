# -*- coding: utf-8 -*-
"""Tests for P1 agent features: agents CLI, goal loop, oracle, json-schema,
branch summary, markdown checks and feature registry."""
import json
import os
import stat
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

import gama_agents_cli as agents_cli
import gama_checks as checks
import gama_cli_run as cli
import gama_features as features
import gama_goal as goal
import gama_json_schema as js
import gama_oracle as oracle
import gama_session_tree as st


def _serve(handler_cls):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv, "http://127.0.0.1:%d" % srv.server_address[1]


# ---------------------------------------------------------------------------
# json schema validator + CLI --json-schema

def test_json_schema_validator_subset():
    schema = {
        "type": "object",
        "required": ["name", "age", "tags"],
        "additionalProperties": False,
        "properties": {
            "name": {"type": "string", "minLength": 2, "maxLength": 20},
            "age": {"type": "integer", "minimum": 0, "maximum": 130},
            "tags": {"type": "array", "items": {"type": "string", "enum": ["a", "b"]},
                     "minItems": 1, "maxItems": 3},
            "score": {"type": ["number", "null"]},
        },
    }
    ok = {"name": "Ana", "age": 30, "tags": ["a"], "score": 1.5}
    assert js.validate_schema(ok, schema) == []
    bad = js.validate_schema({"name": "A", "age": -1, "tags": ["c", "a"], "extra": 1}, schema)
    assert any("string too short" in e for e in bad)
    assert any("below minimum" in e for e in bad)
    assert any("unexpected property" in e for e in bad)
    assert any("must be one of" in e for e in bad)
    assert js.validate_schema({"name": "Ana", "age": True, "tags": ["a"]}, schema)
    assert js.validate_schema(ok, False)
    assert js.validate_schema(ok, {"not": {"type": "object"}})
    assert js.validate_schema(5, {"oneOf": [{"type": "string"}, {"type": "integer"}]}) == []
    assert js.validate_schema(True, {"type": ["string", "integer"]})
    obj, errs = js.parse_and_validate('```json\n{"name": "Ana", "age": 30, "tags": ["a"]}\n```', schema)
    assert obj and errs == []
    assert js.parse_and_validate("nema jsona", schema)[1] == ["response is not valid JSON"]


class _SchemaHandler(BaseHTTPRequestHandler):
    replies = []
    calls = []

    def log_message(self, *a):
        pass

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        data = json.loads(self.rfile.read(n).decode("utf-8"))
        self.__class__.calls.append(data)
        idx = min(len(self.__class__.calls) - 1, len(self.__class__.replies) - 1)
        reply = self.__class__.replies[idx]
        body = json.dumps(reply, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def test_cli_run_json_schema_retries_and_exhaustion(tmp_path, capsys):
    schema_file = tmp_path / "schema.json"
    schema_file.write_text(json.dumps({
        "type": "object", "required": ["name", "age"],
        "properties": {"name": {"type": "string"}, "age": {"type": "integer"}},
    }), encoding="utf-8")

    _SchemaHandler.replies = [
        {"ok": True, "say": "ovo nije json"},
        {"ok": True, "say": "```json\n{\"name\": \"Ana\", \"age\": 30}\n```"},
    ]
    _SchemaHandler.calls = []
    srv, base = _serve(_SchemaHandler)
    try:
        rc = cli.cli_run(["hello", "--url", base, "--token", "tok", "--no-stream",
                          "--json-schema", str(schema_file)])
        out = capsys.readouterr().out
        assert rc == 0 and '"name": "Ana"' in out
        assert len(_SchemaHandler.calls) == 2
        assert "OUTPUT_FORMAT_JSON_SCHEMA" in _SchemaHandler.calls[0]["text"]
        assert "NIJE validan" in _SchemaHandler.calls[1]["text"]
        assert _SchemaHandler.calls[1]["sid"] == _SchemaHandler.calls[0]["sid"]

        _SchemaHandler.replies = [{"ok": True, "say": '{"name": "Ana", "age": "nope"}'}]
        _SchemaHandler.calls = []
        rc = cli.cli_run(["hello", "--url", base, "--token", "tok", "--no-stream",
                          "--json-schema", str(schema_file)])
        err = capsys.readouterr().err
        assert rc == 1 and "JSON schema validacija nije prosla" in err
        assert len(_SchemaHandler.calls) == 3  # 1 initial + 2 retries

        _SchemaHandler.replies = [{"ok": True, "say": '{"name": "Ana", "age": "x"}'}]
        _SchemaHandler.calls = []
        rc = cli.cli_run(["hello", "--url", base, "--token", "tok", "--no-stream",
                          "--json-schema", str(schema_file), "--json-schema-retries", "1"])
        capsys.readouterr()
        assert rc == 1 and len(_SchemaHandler.calls) == 2
    finally:
        srv.shutdown()
        srv.server_close()

    bad = tmp_path / "bad.json"
    bad.write_text("{nije json", encoding="utf-8")
    rc = cli.cli_run(["hello", "--json-schema", str(bad)])
    capsys.readouterr()
    assert rc == 2


# ---------------------------------------------------------------------------
# agents CLI

class _AgentsHandler(BaseHTTPRequestHandler):
    calls = []

    def log_message(self, *a):
        pass

    def _send(self, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.__class__.calls.append(("GET", self.path, None))
        if self.path.startswith("/subagents/status"):
            self._send({"ok": True, "running": 1,
                        "active": [{"id": "bg_1", "sub_sid": "sub-1", "status": "running",
                                    "task": "radi \x1b[31mcrveno", "parent_sid": "p"}],
                        "background": [{"id": "bg_0", "sub_sid": "sub-0", "status": "done",
                                        "ok": True, "task": "gotovo", "say": "rezultat"}]})
        elif self.path.startswith("/agents/view"):
            self._send({"ok": True, "total": 1, "counts": {"idle": 1},
                        "agents": [{"sid": "s1", "state": "idle", "name": "n", "title": "t"}]})
        else:
            self._send({"ok": False, "err": "unknown"})

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        data = json.loads(self.rfile.read(n).decode("utf-8"))
        self.__class__.calls.append(("POST", self.path, data))
        if self.path == "/subagents/cancel":
            self._send({"ok": True, "cancelled": [{"id": data.get("id") or "all"}], "count": 1})
        else:
            self._send({"ok": False, "err": "unknown"})


def test_agents_cli_over_http(capsys):
    _AgentsHandler.calls = []
    srv, base = _serve(_AgentsHandler)
    try:
        common = ["--url", base, "--token", "tok"]
        rc = agents_cli.main(common + ["--json", "list"])
        out = json.loads(capsys.readouterr().out)
        assert rc == 0 and out["running"] == 1

        rc = agents_cli.main(common + ["list"])
        out = capsys.readouterr().out
        assert rc == 0 and "bg_1" in out and "\x1b" not in out and "crveno" in out

        rc = agents_cli.main(common + ["--json", "logs", "bg_0"])
        out = json.loads(capsys.readouterr().out)
        assert rc == 0 and out["subagent"]["say"] == "rezultat"

        rc = agents_cli.main(common + ["--json", "logs", "missing"])
        capsys.readouterr()
        assert rc == 1

        rc = agents_cli.main(common + ["--json", "wait", "bg_0", "--max-wait", "0.2", "--interval", "0.05"])
        capsys.readouterr()
        assert rc == 0

        rc = agents_cli.main(common + ["wait", "bg_1", "--max-wait", "0.15", "--interval", "0.05"])
        capsys.readouterr()
        assert rc == 1

        rc = agents_cli.main(common + ["stop", "bg_1"])
        capsys.readouterr()
        assert rc == 0
        posts = [c for c in _AgentsHandler.calls if c[0] == "POST"]
        assert posts[-1][2] == {"id": "bg_1"}

        rc = agents_cli.main(common + ["stop", "--all"])
        capsys.readouterr()
        assert rc == 0 and [c for c in _AgentsHandler.calls if c[0] == "POST"][-1][2] == {"all": True}

        rc = agents_cli.main(common + ["stop"])
        capsys.readouterr()
        assert rc == 2

        rc = agents_cli.main(common + ["sessions", "--json"])
        out = json.loads(capsys.readouterr().out)
        assert rc == 0 and out["total"] == 1
    finally:
        srv.shutdown()
        srv.server_close()

    # unreachable server -> clear non-zero exit
    rc = agents_cli.main(["--url", "http://127.0.0.1:1", "--token", "x", "list"])
    capsys.readouterr()
    assert rc == 2


# ---------------------------------------------------------------------------
# goal loop

def test_goal_loop_verified_after_retries_and_state_permissions(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_GOALS_DIR", str(tmp_path / "goals"))
    turns = {"n": 0}
    def turn(info):
        turns["n"] += 1
        return {"reply": "odgovor %d" % info["turn"], "usage": {"total_tokens": 100}}
    def verify(info):
        return {"ok": info["turn"] >= 3,
                "reason": "nije gotovo" if info["turn"] < 3 else "ispunjeno",
                "tokens": 10}
    st = goal.run_goal("napravi task", turn, verify, max_turns=5, token_budget=10000,
                       repeated_blocker_limit=2, goal_id="g-test")
    assert st["status"] == "verified" and st["turn"] == 3
    assert st["tokens_used"] == 330  # 3 * (100 + 10 verifier tokens)
    assert len(st["history"]) == 3
    p = tmp_path / "goals" / "g-test.json"
    assert p.is_file()
    assert stat.S_IMODE(p.stat().st_mode) == 0o600
    loaded = goal.load_goal("g-test", directory=str(tmp_path / "goals"))
    assert loaded["status"] == "verified" and loaded["objective"] == "napravi task"
    assert goal.list_goals(str(tmp_path / "goals"))[0]["id"] == "g-test"


def test_goal_loop_budget_blocker_and_errors(tmp_path):
    # token budget exhaustion (exact) stops before another turn
    n = {"n": 0}
    def turn(info):
        n["n"] += 1
        return {"reply": "r", "usage": {"total_tokens": 500}}
    calls = {"v": 0}
    def verify(info):
        calls["v"] += 1
        return {"ok": False, "reason": "jos nije"}
    st = goal.run_goal("x", turn, verify, max_turns=10, token_budget=1000,
                       repeated_blocker_limit=5, state_path=str(tmp_path / "b.json"))
    assert st["status"] == "budget" and st["turn"] == 2 and n["n"] == 2

    # overshoot after a single turn -> budget status (not running)
    st2 = goal.run_goal("x", lambda i: {"reply": "r", "usage": {"total_tokens": 5000}},
                        lambda i: {"ok": True}, max_turns=3, token_budget=1000,
                        state_path=str(tmp_path / "b2.json"))
    assert st2["status"] == "budget" and st2["turn"] == 1

    # repeated blocker stops
    def blocked(info):
        return {"reply": "", "ok": False, "blocked": True, "blocker": "  Same   ERROR "}
    st3 = goal.run_goal("x", blocked, lambda i: {"ok": True}, max_turns=9,
                        repeated_blocker_limit=2, state_path=str(tmp_path / "b3.json"))
    assert st3["status"] == "blocked" and st3["turn"] == 3
    assert st3["blocker_count"] == 3

    # verifier exception -> error status
    st4 = goal.run_goal("x", lambda i: {"reply": "r"},
                        lambda i: (_ for _ in ()).throw(ValueError("boom")),
                        state_path=str(tmp_path / "b4.json"))
    assert st4["status"] == "error" and "ValueError" in st4["reason"]

    # malformed verifier verdict -> not done, repeated -> blocked
    st5 = goal.run_goal("x", lambda i: {"reply": "r"}, lambda i: None,
                        repeated_blocker_limit=1, max_turns=5,
                        state_path=str(tmp_path / "b5.json"))
    assert st5["status"] == "blocked"

    # max turns cap
    st6 = goal.run_goal("x", lambda i: {"reply": "r", "usage": {"total_tokens": 1}},
                        lambda i: {"ok": False, "reason": "turn %d" % i["turn"]},
                        repeated_blocker_limit=9, max_turns=2,
                        state_path=str(tmp_path / "b6.json"))
    assert st6["status"] == "max_turns" and st6["turn"] == 2


class _GoalHandler(BaseHTTPRequestHandler):
    calls = []

    def log_message(self, *a):
        pass

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        data = json.loads(self.rfile.read(n).decode("utf-8"))
        self.__class__.calls.append(data)
        if "NEZAVISNI VERIFIER" in data.get("text", ""):
            reply = {"ok": True, "say": '{"ok": true, "reason": "verifikovano"}',
                     "usage": {"total_tokens": 7}}
        else:
            reply = {"ok": True, "say": "uradjeno", "usage": {"total_tokens": 11}}
        body = json.dumps(reply, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def test_goal_cli_verifier_no_tools_and_state(tmp_path, capsys):
    _GoalHandler.calls = []
    srv, base = _serve(_GoalHandler)
    try:
        rc = goal.main(["--url", base, "--token", "tok", "--json", "run", "moj cilj",
                        "--state-dir", str(tmp_path / "goals")])
        out = json.loads(capsys.readouterr().out)
        assert rc == 0 and out["status"] == "verified"
        assert len(_GoalHandler.calls) == 2
        ver = [c for c in _GoalHandler.calls if "NEZAVISNI VERIFIER" in c.get("text", "")][0]
        assert ver["tools"] == [] and ver["max_steps"] == 1
        assert ver["max_tokens_budget"] == 600
        turn = [c for c in _GoalHandler.calls if "CILJ:" in c.get("text", "")][0]
        assert "tools" not in turn
        p = tmp_path / "goals" / (out["id"] + ".json")
        assert p.is_file() and stat.S_IMODE(p.stat().st_mode) == 0o600
    finally:
        srv.shutdown()
        srv.server_close()


# ---------------------------------------------------------------------------
# oracle

class _OracleHandler(BaseHTTPRequestHandler):
    calls = []
    fail = False

    def log_message(self, *a):
        pass

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        data = json.loads(self.rfile.read(n).decode("utf-8"))
        self.__class__.calls.append(data)
        if self.__class__.fail:
            self.send_response(500)
            self.end_headers()
            return
        body = json.dumps({"ok": True, "say": "oracle savjet", "model": "m-oracle",
                           "usage": {"prompt_tokens": 10, "completion_tokens": 5,
                                     "cost_usd": 0.0012}}, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def test_oracle_read_only_ledger_and_cli(tmp_path, capsys):
    _OracleHandler.calls = []
    _OracleHandler.fail = False
    srv, base = _serve(_OracleHandler)
    ledger = tmp_path / "oracle_ledger.jsonl"
    try:
        res = oracle.ask_oracle("procijeni ovo", primary_answer="predlog", model="m-oracle",
                                base_url=base, token="tok", max_tokens=321,
                                max_cost_usd=0.05, ledger_path=str(ledger))
        assert res["ok"] and res["read_only"] is True and res["advice"] == "oracle savjet"
        body = _OracleHandler.calls[-1]
        assert body["tools"] == [] and body["max_steps"] == 1
        assert body["max_tokens_budget"] == 321 and body["model"] == "m-oracle"
        assert body["max_cost_usd"] == 0.05
        assert ledger.is_file() and stat.S_IMODE(ledger.stat().st_mode) == 0o600
        recs = [json.loads(x) for x in ledger.read_text(encoding="utf-8").splitlines()]
        assert len(recs) == 1 and recs[0]["total_tokens"] == 15
        assert recs[0]["cost_usd"] == 0.0012 and recs[0]["read_only"] is True
        assert "procijeni ovo" not in ledger.read_text(encoding="utf-8")  # no prompt text in ledger
        oracle.ask_oracle("jos jedno", base_url=base, token="tok", ledger_path=str(ledger))
        assert len(ledger.read_text(encoding="utf-8").splitlines()) == 2

        rc = oracle.main(["pitanje", "--url", base, "--token", "tok", "--ledger", str(ledger), "--json"])
        out = json.loads(capsys.readouterr().out)
        assert rc == 0 and out["ok"] and out["read_only"] is True

        _OracleHandler.fail = True
        rc = oracle.main(["pitanje", "--url", base, "--token", "tok", "--ledger", str(ledger)])
        capsys.readouterr()
        assert rc == 1
        assert oracle.ask_oracle("", base_url=base)["ok"] is False
    finally:
        srv.shutdown()
        srv.server_close()


# ---------------------------------------------------------------------------
# session tree branch summary

def test_branch_summary_redaction_and_tree(tmp_path):
    secret = "sk-" + "TESTSECRET1234567890"
    records = [
        {"sid": "s0", "parent_sid": None, "title": "root", "messages": [
            {"role": "user", "content": "root poruka"}]},
        {"sid": "s1", "parent_sid": "s0", "title": "grana 1", "messages": [
            {"role": "user", "content": "tajna %s i password=hunter2" % secret},
            {"role": "assistant", "content": "odgovor"}]},
        {"sid": "s2", "parent_sid": "s1", "title": "dijete", "messages": [
            {"role": "user", "content": "dijete poruka"}]},
        {"sid": "s3", "parent_sid": "s0", "title": "druga", "messages": [
            {"role": "user", "content": "druga grana"}]},
    ]
    res = st.summarize_branch(records, "s1")
    assert res["ok"] and res["nodes"] == 2 and res["messages"] == 3
    assert secret not in res["summary"] and "hunter2" not in res["summary"]
    assert "[REDACTED]" in res["summary"] and "s3" not in res["summary"]
    seen = {}
    def sumfn(raw):
        seen["raw"] = raw
        return "SAZETAK " + raw[:20]
    res2 = st.summarize_branch(records, "s1", summarize_fn=sumfn, max_chars=100)
    assert res2["ok"] and res2["summary"].startswith("SAZETAK") and len(res2["summary"]) <= 100
    assert secret not in seen["raw"]
    assert st.summarize_branch(records, "missing")["ok"] is False
    cyc = [{"sid": "a", "parent_sid": "b"}, {"sid": "b", "parent_sid": "a"}]
    assert st.summarize_branch(cyc, "a")["ok"] is True
    assert st.summarize_branch(records, "s1", summarize_fn=lambda x: (_ for _ in ()).throw(ValueError()))["ok"] is False


# ---------------------------------------------------------------------------
# markdown checks

class _ChecksHandler(BaseHTTPRequestHandler):
    calls = []
    say = '{"findings":[{"file":"a.py","line":2,"severity":"P0","issue":"problem","fix":"popravi"}]}'

    def log_message(self, *a):
        pass

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        data = json.loads(self.rfile.read(n).decode("utf-8"))
        self.__class__.calls.append(data)
        body = json.dumps({"ok": True, "say": self.__class__.say}, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def test_checks_parser_runner_and_cli(tmp_path, capsys):
    repo = tmp_path / "repo"
    cdir = repo / ".gama" / "checks"
    cdir.mkdir(parents=True)
    (cdir / "02-style.md").write_text("---\nname: style\nseverity: P1\n---\nCheck style.\n", encoding="utf-8")
    (cdir / "01-sec.md").write_text("Bez tajni u diffu.", encoding="utf-8")
    (cdir / "ignore.txt").write_text("nije md", encoding="utf-8")
    links = cdir / "link.md"
    try:
        os.symlink(str(cdir / "01-sec.md"), str(links))
    except Exception:
        links = None

    loaded = checks.load_checks(str(repo))
    names = [c["name"] for c in loaded]
    assert names == ["01-sec", "style"]  # sorted, symlink ignored
    assert loaded[0]["severity"] == "P2" and loaded[1]["severity"] == "P1"
    p = checks.parse_check_md("---\nseverity: BAD\n---\ntekst", "x.md")
    assert p["severity"] == "P2" and p["instructions"] == "tekst"

    # no checks -> no-op pass, reviewer not called
    empty = tmp_path / "empty"
    empty.mkdir()
    called = {"n": 0}
    res = checks.run_checks("diff --git a b", root=str(empty), reviewer_fn=lambda p: called.__setitem__("n", 1))
    assert res["verdict"] == "no_checks" and res["ok"] and called["n"] == 0
    assert checks.run_checks("", root=str(repo), reviewer_fn=None)["verdict"] == "empty_diff"
    assert checks.run_checks("diff", root=str(repo), reviewer_fn=None)["verdict"] == "error"

    res = checks.run_checks("diff x", root=str(repo),
                            reviewer_fn=lambda prompt: {"findings": [
                                {"file": "a.py", "line": 1, "issue": "manual", "fix": "f"}]})
    assert res["verdict"] == "fail" and len(res["findings"]) == 2
    assert res["findings"][0]["check"] == "01-sec" and res["findings"][0]["severity"] == "P2"
    assert res["findings"][1]["check"] == "style" and res["findings"][1]["severity"] == "P1"

    # one reviewer exception does not hide other checks; clean other -> error verdict
    def flaky(prompt):
        if "CHECK [01-sec]" in prompt:
            raise RuntimeError("down")
        return {"findings": []}
    res = checks.run_checks("diff x", root=str(repo), reviewer_fn=flaky)
    assert res["verdict"] == "error" and res["errors"] and not res["ok"]

    patch = tmp_path / "x.patch"
    patch.write_text("diff --git a/a.py b/a.py\n+print(1)\n", encoding="utf-8")
    _ChecksHandler.calls = []
    srv, base = _serve(_ChecksHandler)
    try:
        rc = checks.main(["--repo", str(repo), "--patch", str(patch), "--url", base,
                          "--token", "tok", "--json"])
        out = json.loads(capsys.readouterr().out)
        assert rc == 1 and out["verdict"] == "fail" and len(out["findings"]) == 2
        assert all(c["tools"] == [] and c["max_steps"] == 1 for c in _ChecksHandler.calls)
        assert len(_ChecksHandler.calls) == 2
        assert len({c["sid"] for c in _ChecksHandler.calls}) == 2
    finally:
        srv.shutdown()
        srv.server_close()


# ---------------------------------------------------------------------------
# feature registry

def test_feature_registry_and_introspect():
    reg = features.registry()
    ids = [f["id"] for f in reg["features"]]
    assert reg["version"] == 1 and reg["count"] == len(ids) and len(ids) == len(set(ids))
    for fid in ("prompt_snapshot", "safe_mode", "agents_cli", "goal_loop", "oracle",
                "json_schema", "branch_summary", "markdown_checks", "unified_doctor"):
        f = features.get_feature(fid)
        assert f and f["status"] in ("stable", "experimental", "disabled")
    assert features.get_feature("nope") is None
    assert all(f["id"] != "disabled_only" for f in features.list_features(include_disabled=False))
    assert features.list_features(status="stable")
    import gama_introspect as gi
    ab = gi.about(include_live=False)
    assert isinstance(ab.get("features"), int) and ab["features"] >= 15

# ---------------------------------------------------------------------------
# review-fix regressions (P1 review findings)

def test_review_fixes_schema_fail_closed(tmp_path, capsys):
    schema = {"type": "object", "properties": {"a": {"$ref": "#/defs/a"}}}
    errs = js.validate_schema({"a": 1}, schema)
    assert any("unsupported schema keyword" in e for e in errs)
    assert js.parse_and_validate('{"a": 1}', schema)[1]
    assert js.check_schema_supported({"type": "string", "format": "email"})
    assert any("invalid schema pattern" in e for e in
               js.validate_schema("x", {"type": "string", "pattern": "["}))
    bad = tmp_path / "ref.json"
    bad.write_text(json.dumps(schema), encoding="utf-8")
    rc = cli.cli_run(["hello", "--json-schema", str(bad)])
    capsys.readouterr()
    assert rc == 2


def test_review_fixes_cli_schema_budget_and_validated_json(capsys):
    schema_file = "/tmp/gama_p1_schema_tmp.json"
    with open(schema_file, "w", encoding="utf-8") as f:
        json.dump({"type": "object", "required": ["x"], "properties": {"x": {"type": "integer"}}}, f)
    _SchemaHandler.replies = [
        {"ok": True, "say": "nije json", "usage": {"cost_usd": 0.04}},
        {"ok": True, "say": "opet nije json", "usage": {"cost_usd": 0.04}},
        {"ok": True, "say": '{"x": 1}', "usage": {"cost_usd": 0.01}},
    ]
    _SchemaHandler.calls = []
    srv, base = _serve(_SchemaHandler)
    try:
        rc = cli.cli_run(["hello", "--url", base, "--token", "tok", "--no-stream",
                          "--json-schema", schema_file, "--json-schema-retries", "2",
                          "--max-budget-usd", "0.05"])
        capsys.readouterr()
        assert rc == 1
        assert len(_SchemaHandler.calls) == 2  # budget exhausted before 3rd attempt
        assert _SchemaHandler.calls[0]["max_cost_usd"] == 0.05
        assert abs(_SchemaHandler.calls[1]["max_cost_usd"] - 0.01) < 1e-9

        _SchemaHandler.replies = [{"ok": True, "say": '```json\n{"x": 7}\n```'}]
        _SchemaHandler.calls = []
        rc = cli.cli_run(["hello", "--url", base, "--token", "tok", "--no-stream", "--json",
                          "--json-schema", schema_file])
        out = json.loads(capsys.readouterr().out)
        assert rc == 0 and out == {"x": 7}  # validated object only, not raw chat envelope
    finally:
        srv.shutdown()
        srv.server_close()


def test_review_fixes_branch_redaction_even_if_disabled(monkeypatch):
    monkeypatch.setenv("GAMA_REDACT_OUT", "0")
    secret = "sk-" + "ANOTHERSECRET1234567890"
    recs = [{"sid": "s", "messages": [
        {"role": "user", "content": "Bearer abcdefghijklmnop " + secret + " password=x"}]}]
    r = st.summarize_branch(recs, "s")
    assert r["ok"] and r["redacted"] is True
    assert secret not in r["summary"] and "abcdefghijklmnop" not in r["summary"]
    assert "password=x" not in r["summary"]


def test_review_fixes_checks_fail_closed_severity_and_truncation(tmp_path, capsys):
    repo = tmp_path / "nochecks"
    repo.mkdir()
    (repo / "README.md").write_text("# README\nThis is docs, not a check.", encoding="utf-8")
    assert checks.load_checks(str(repo)) == []
    res = checks.run_checks("diff", root=str(repo), reviewer_fn=None)
    assert res["verdict"] == "no_checks" and res["ok"]

    cdir = repo / ".gama" / "checks"
    cdir.mkdir(parents=True)
    (cdir / "sec.md").write_text("---\nname: sec\nseverity: P0\n---\nNo secrets.\n", encoding="utf-8")
    # finding downgrade to P2 is lifted to check severity P0
    res = checks.run_checks("diff x", root=str(repo), reviewer_fn=lambda p: {
        "findings": [{"file": "a", "line": 1, "severity": "P2", "issue": "x", "fix": "y"}]})
    assert res["verdict"] == "fail" and res["findings"][0]["severity"] == "P0"

    # truncated diff is not a silent pass
    big = "x" * (checks.MAX_DIFF_CHARS + 10)
    res = checks.run_checks(big, root=str(repo), reviewer_fn=lambda p: {"findings": []})
    assert res["truncated"] is True and res["verdict"] == "error" and not res["ok"]

    # invalid base/option injection and non-git repo fail closed (exit 2)
    patch = tmp_path / "p.patch"
    patch.write_text("diff --git a/a b/a\n+1\n", encoding="utf-8")
    notgit = tmp_path / "notgit"
    notgit.mkdir()
    rc = checks.main(["--repo", str(notgit), "--base", "HEAD"])
    capsys.readouterr()
    assert rc == 2
    rc = checks.main(["--repo", str(repo), "--base=--output=/tmp/gama_p1_evil"])
    capsys.readouterr()
    assert rc == 2


def test_review_fixes_goal_strict_verifier_and_redaction(tmp_path, capsys):
    # verifier must be strict JSON; "DA" / embedded {"ok": true} are not accepted
    class H(BaseHTTPRequestHandler):
        say = "DA"
        def log_message(self, *a): pass
        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            self.rfile.read(n)
            body = json.dumps({"ok": True, "say": self.__class__.say}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    srv, base = _serve(H)
    try:
        v = goal.make_http_verifier(base, token="tok")
        assert v({"objective": "x", "reply": "y"})["ok"] is False
        H.say = 'The answer contains {"ok": true} but is unverified'
        assert v({"objective": "x", "reply": "y"})["ok"] is False
        H.say = '{"ok": true, "reason": "ok"}'
        assert v({"objective": "x", "reply": "y"})["ok"] is True
    finally:
        srv.shutdown()
        srv.server_close()

    secret = "sk-" + "GOALSECRET1234567890"
    st1 = goal.run_goal("cilj " + secret,
                        lambda i: {"reply": "odgovor " + secret, "usage": {"total_tokens": "bad"}},
                        lambda i: {"ok": True, "reason": "ok", "tokens": "bad"},
                        state_path=str(tmp_path / "gsec.json"))
    assert st1["status"] == "verified" and st1["tokens_used"] > 0
    raw = (tmp_path / "gsec.json").read_text(encoding="utf-8")
    assert secret not in raw
    assert stat.S_IMODE((tmp_path / "gsec.json").stat().st_mode) == 0o600


def test_review_fixes_oracle_redaction_symlink_and_bad_usage(tmp_path):
    _OracleHandler.calls = []
    _OracleHandler.fail = False
    srv, base = _serve(_OracleHandler)
    secret = "sk-" + "ORACLESECRET1234567890"
    try:
        res = oracle.ask_oracle("pitanje " + secret, primary_answer="ans " + secret,
                                diff="diff password=hunter2", base_url=base, token="tok",
                                ledger_path=str(tmp_path / "led.jsonl"))
        assert res["ok"]
        prompt = _OracleHandler.calls[-1]["text"]
        assert secret not in prompt and "hunter2" not in prompt and "[REDACTED]" in prompt
        # symlink ledger target must not be followed/written
        target = tmp_path / "target.jsonl"
        target.write_text("", encoding="utf-8")
        link = tmp_path / "link.jsonl"
        os.symlink(str(target), str(link))
        res2 = oracle.ask_oracle("q", base_url=base, token="tok", ledger_path=str(link))
        assert res2["ok"] and res2["ledger_ok"] is False and target.read_text() == ""
    finally:
        srv.shutdown()
        srv.server_close()

    # bad usage numeric strings do not crash after a successful /chat
    class BadUsage(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            self.rfile.read(n)
            body = json.dumps({"ok": True, "say": "ok", "usage": {
                "prompt_tokens": "x", "completion_tokens": None, "cost_usd": "bad"}}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    srv2, base2 = _serve(BadUsage)
    try:
        res3 = oracle.ask_oracle("q", base_url=base2, token="tok",
                                 ledger_path=str(tmp_path / "led2.jsonl"))
        assert res3["ok"] and res3["usage"]["prompt_tokens"] == "x"
    finally:
        srv2.shutdown()
        srv2.server_close()


def test_review_fixes_agents_failed_done_and_api_error(capsys):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def _send(self, obj):
            b = json.dumps(obj).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
        def do_GET(self):
            if self.path.startswith("/subagents/status"):
                self._send({"ok": True, "running": 0, "active": [],
                            "background": [{"id": "bg_fail", "status": "done", "ok": False,
                                            "err": "puklo"}]})
            else:
                self._send({"ok": False, "err": "view down"})
    srv, base = _serve(H)
    try:
        rc = agents_cli.main(["--url", base, "--token", "t", "--json", "wait", "bg_fail"])
        capsys.readouterr()
        assert rc == 1  # done but ok=false must fail
        rc = agents_cli.main(["--url", base, "--token", "t", "sessions"])
        out = capsys.readouterr()
        assert rc == 1 and "view down" in out.err
    finally:
        srv.shutdown()
        srv.server_close()


def test_review_fixes_http_cross_host_redirect_blocked():
    import gama_http_client as hc
    class R(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_POST(self):
            self.send_response(302)
            self.send_header("Location", "http://example.com/steal")
            self.end_headers()
    srv, base = _serve(R)
    try:
        d, err = hc.post_json(base + "/x", {"a": 1}, token="secret-token", timeout=5)
        assert d is None and err and ("redirect blocked" in err or "HTTP 302" in err)
    finally:
        srv.shutdown()
        srv.server_close()
