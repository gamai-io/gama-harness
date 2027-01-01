"""Batch 160 P0-2a: benchmark provenance/sanitize + SWE-bench adapter (offline, deterministic)."""
import copy
import importlib.util
import json
import pathlib
import re

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
BENCH_DIR = ROOT / "benchmarks"
HEX64 = re.compile(r"^[0-9a-f]{64}$")

SENT = {
    "test_patch": "SENTINEL_TEST_PATCH_aa11",
    "patch": "SENTINEL_GOLD_PATCH_bb22",
    "f2p": "SENTINEL_F2P_cc33",
    "p2p": "SENTINEL_P2P_dd44",
}


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, str(BENCH_DIR / filename))
    mod = importlib.util.module_from_spec(spec)
    import sys
    sys.modules[name] = mod  # needed for dataclass-style modules
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def bench():
    return _load("b160_gamacode_bench", "gamacode_bench.py")


@pytest.fixture(scope="module")
def adapter():
    return _load("b160_swebench_adapter", "swebench_adapter.py")


def _inst(i):
    return {
        "instance_id": "proj__repo-%d" % i,
        "repo": "proj/repo",
        "base_commit": "%040x" % (i + 1),
        "problem_statement": "PROBLEM_TEXT_%d fix the bug" % i,
        "test_patch": "diff --git a/t.py b/t.py\n+%s_%d\n" % (SENT["test_patch"], i),
        "patch": "diff --git a/s.py b/s.py\n+%s_%d\n" % (SENT["patch"], i),
        "FAIL_TO_PASS": ["tests/test_x.py::%s_%d" % (SENT["f2p"], i), "tests/test_x.py::b"],
        "PASS_TO_PASS": ["tests/test_y.py::%s_%d" % (SENT["p2p"], i)],
    }


def _write_manifest(path, insts):
    path.write_text(json.dumps(insts), encoding="utf-8")
    return path


def _dump(obj):
    return json.dumps(obj, ensure_ascii=False)


# ---------------------------------------------------------------- bench provenance

def test_provenance_keys_and_hashes(bench, tmp_path):
    tasks = tmp_path / "tasks.json"
    tasks.write_text("[]", encoding="utf-8")
    p = bench._provenance(str(tasks))
    for k in ("runner", "runner_sha256", "tasks_sha256", "python", "git_commit", "command"):
        assert k in p, k
    assert HEX64.match(p["runner_sha256"])
    assert HEX64.match(p["tasks_sha256"])
    assert isinstance(p["command"], list)
    assert p["python"]


def test_provenance_command_sanitized(bench, tmp_path, monkeypatch):
    tasks = tmp_path / "tasks.json"
    tasks.write_text("[]", encoding="utf-8")
    monkeypatch.setattr(bench.sys, "argv",
                        ["gamacode_bench.py", "--token", "secret-token", "--other", "x"])
    p = bench._provenance(str(tasks))
    assert "secret-token" not in _dump(p["command"])
    assert "--token" in p["command"] or any(str(c).startswith("--token") for c in p["command"])
    monkeypatch.setattr(bench.sys, "argv",
                        ["gamacode_bench.py", "--token=secret-token", "--list"])
    p = bench._provenance(str(tasks))
    assert "secret-token" not in _dump(p["command"])


def _fake_report():
    return {
        "schema_version": 1,
        "suite": "local-coding-v1",
        "server": {"url": "http://127.0.0.1:7125", "version": "1", "build": "b",
                   "health": {"ok": True}},
        "summary": {"passed": 1, "failed": 1, "errors": 0, "invalid": 0, "valid": 2,
                    "pass_rate": 0.5, "error_kinds": {},
                    "usage_totals": {"input_tokens": 1}},
        "results": [
            {"id": "t1", "status": "passed", "reply_excerpt": "hello secret"},
            {"id": "t2", "status": "failed", "failure_out": "OUT", "failure_err": "ERR",
             "reply_excerpt": "x"},
        ],
    }


def test_sanitize_report(bench):
    rep = _fake_report()
    orig = copy.deepcopy(rep)
    out = bench.sanitize_report(rep)
    out = out if out is not None else rep
    assert out.get("sanitized") is True
    assert "url" not in out["server"]
    assert "health" not in out["server"]
    for r in out["results"]:
        for k in ("reply_excerpt", "failure_out", "failure_err"):
            assert k not in r
    assert [r["id"] for r in out["results"]] == ["t1", "t2"]
    assert out["summary"] == orig["summary"]
    assert "127.0.0.1" not in _dump(out)


# ---------------------------------------------------------------- swebench adapter

def test_load_manifest_ok(adapter, tmp_path):
    m = _write_manifest(tmp_path / "m.json", [_inst(0), _inst(1)])
    insts = adapter.load_manifest(str(m))
    assert [i["instance_id"] for i in insts] == ["proj__repo-0", "proj__repo-1"]


def test_load_manifest_rejects_duplicate(adapter, tmp_path):
    a, b = _inst(0), _inst(1)
    b["instance_id"] = a["instance_id"]
    m = _write_manifest(tmp_path / "m.json", [a, b])
    with pytest.raises(Exception):
        adapter.load_manifest(str(m))


@pytest.mark.parametrize("field", ["instance_id", "repo", "base_commit", "problem_statement",
                                   "test_patch", "patch", "FAIL_TO_PASS", "PASS_TO_PASS"])
def test_load_manifest_rejects_missing_field(adapter, tmp_path, field):
    a = _inst(0)
    del a[field]
    m = _write_manifest(tmp_path / "m.json", [a, _inst(1)])
    with pytest.raises(Exception):
        adapter.load_manifest(str(m))


@pytest.mark.parametrize("field", ["instance_id", "problem_statement", "test_patch", "patch",
                                   "FAIL_TO_PASS"])
def test_load_manifest_rejects_empty_field(adapter, tmp_path, field):
    a = _inst(0)
    a[field] = [] if isinstance(a[field], list) else ""
    m = _write_manifest(tmp_path / "m.json", [a, _inst(1)])
    with pytest.raises(Exception):
        adapter.load_manifest(str(m))


def test_build_prompt_hides_hidden_fields(adapter):
    inst = _inst(0)
    prompt = adapter.build_prompt(inst)
    assert inst["problem_statement"] in prompt
    assert inst["repo"] in prompt
    assert inst["base_commit"] in prompt
    for s in SENT.values():
        assert s not in prompt
    for s in ("FAIL_TO_PASS", "PASS_TO_PASS", "test_patch"):
        assert s not in prompt


def _dry(adapter, insts):
    return adapter.dry_run_report(insts)


def test_dry_run_report_schema(adapter, tmp_path):
    insts = adapter.load_manifest(str(_write_manifest(tmp_path / "m.json", [_inst(0), _inst(1)])))
    rep = _dry(adapter, insts)
    assert rep["schema_version"] == 1
    assert rep["suite"] == "swebench-verified-mini20"
    assert rep["mode"] == "dry-run"
    assert rep["count"] == 2
    assert HEX64.match(rep["instance_ids_sha256"])
    assert len(rep["instances"]) == 2
    for row, src in zip(rep["instances"], insts):
        assert row["instance_id"] == src["instance_id"]
        assert row["f2p_count"] == len(src["FAIL_TO_PASS"])
        assert row["p2p_count"] == len(src["PASS_TO_PASS"])
        assert row["hidden_fields_excluded"] is True
    blob = _dump(rep)
    for s in SENT.values():
        assert s not in blob
    for k in ("test_patch", "problem_statement", "FAIL_TO_PASS", "PASS_TO_PASS"):
        assert '"%s"' % k not in blob


def test_dry_run_ids_hash_deterministic(adapter, tmp_path):
    insts = adapter.load_manifest(str(_write_manifest(tmp_path / "m.json", [_inst(0), _inst(1)])))
    assert _dry(adapter, insts)["instance_ids_sha256"] == _dry(adapter, insts)["instance_ids_sha256"]
    assert _dry(adapter, insts[:1])["instance_ids_sha256"] != _dry(adapter, insts)["instance_ids_sha256"]


def test_cli_dry_run_out(adapter, tmp_path, capsys):
    m = _write_manifest(tmp_path / "m.json", [_inst(0), _inst(1)])
    out = tmp_path / "sub" / "rep.json"
    rc = adapter.main(["--manifest", str(m), "--dry-run", "--out", str(out)])
    assert rc == 0
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert rep["mode"] == "dry-run" and rep["count"] == 2
    for s in SENT.values():
        assert s not in out.read_text(encoding="utf-8")


def test_cli_only_filter(adapter, tmp_path):
    m = _write_manifest(tmp_path / "m.json", [_inst(0), _inst(1)])
    out = tmp_path / "rep.json"
    rc = adapter.main(["--manifest", str(m), "--dry-run", "--only", "proj__repo-1",
                       "--out", str(out)])
    assert rc == 0
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert rep["count"] == 1
    assert [r["instance_id"] for r in rep["instances"]] == ["proj__repo-1"]


def test_cli_list(adapter, tmp_path, capsys):
    m = _write_manifest(tmp_path / "m.json", [_inst(0), _inst(1)])
    assert adapter.main(["--manifest", str(m), "--list"]) == 0
    o = capsys.readouterr().out
    assert "proj__repo-0" in o and "proj__repo-1" in o
    for s in SENT.values():
        assert s not in o


def test_cli_invalid_manifest_nonzero(adapter, tmp_path):
    a, b = _inst(0), _inst(1)
    b["instance_id"] = a["instance_id"]
    m = _write_manifest(tmp_path / "bad.json", [a, b])
    try:
        rc = adapter.main(["--manifest", str(m), "--dry-run", "--out", str(tmp_path / "o.json")])
    except SystemExit as e:
        rc = e.code
    assert rc not in (0, None)
    assert not (tmp_path / "o.json").exists()


# ---------------------------------------------------------------- real manifest

def test_real_manifest_dry_run(adapter, tmp_path):
    path = BENCH_DIR / "swebench_verified_mini20.json"
    assert path.exists()
    insts = adapter.load_manifest(str(path))
    assert len(insts) == 20
    rep = _dry(adapter, insts)
    assert rep["count"] == 20
    assert rep["suite"] == "swebench-verified-mini20"
    blob = _dump(rep)
    for i in insts:
        assert i["test_patch"][:80] not in blob
        assert i["patch"][:80] not in blob
        assert i["problem_statement"][:80] not in blob
    for i in insts:
        assert i["problem_statement"] in adapter.build_prompt(i)
        assert i["patch"][:80] not in adapter.build_prompt(i)
        assert i["test_patch"][:80] not in adapter.build_prompt(i)


def test_sanitize_report_redacts_url_short_flag_and_errors(bench):
    rep = _fake_report()
    rep["provenance"] = {"command": ["--u", "http://internal:7125", "--out=/tmp/x.json",
                                     "--tok", "T0KEN"]}
    rep["results"][0]["error"] = "failed at http://internal:7125"
    rep["results"][0]["tests_tampered"] = True
    out = bench.sanitize_report(rep)
    blob = _dump(out)
    assert "internal:7125" not in blob and "T0KEN" not in blob and "/tmp/x.json" not in blob
    assert '"error"' not in blob or "failed at" not in blob
    assert "tests_tampered" not in blob
