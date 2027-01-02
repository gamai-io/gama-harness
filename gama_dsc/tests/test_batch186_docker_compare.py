"""Batch 186: official Docker grader helper, predictions-out, OpenCode compare (offline)."""
import importlib.util
import json
import os
import pathlib
import re
import stat
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
BENCH = ROOT / "benchmarks"
REPORT = BENCH / "results" / "2027-01-02-opencode-compare-deepseek-flash-subset.json"
SECRET_MARKER = "SECRET-PATCH-BODY-XYZZY"


def _load(name):
    if str(BENCH) not in sys.path:
        sys.path.insert(0, str(BENCH))
    spec = importlib.util.spec_from_file_location("b186_" + name, str(BENCH / (name + ".py")))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def gr():
    return _load("swebench_docker_grader")


@pytest.fixture(scope="module")
def ad():
    return _load("swebench_adapter")


@pytest.fixture(scope="module")
def co():
    return _load("compare_opencode")


@pytest.fixture(scope="module")
def manifest_ids(gr):
    return gr.load_manifest_info(gr.DEFAULT_MANIFEST)[1]


def _cli(*args):
    return subprocess.run([sys.executable, str(BENCH / "swebench_docker_grader.py")] + list(args),
                          capture_output=True, text=True, timeout=120, cwd=str(ROOT))


def _row(iid, patch=None, model="m1"):
    if patch is None:
        patch = "diff --git a/x b/x\n+%s\n" % SECRET_MARKER
    return {"instance_id": iid, "model_name_or_path": model, "model_patch": patch}


def _write_jsonl(path, rows):
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return str(path)


# ---------------- docker grader: dry-run ----------------

def test_dry_run_json_shape():
    r = _cli("--dry-run", "--json")
    assert r.returncode == 0, r.stderr
    plan = json.loads(r.stdout)
    assert plan["mode"] == "dry-run"
    assert plan["schema_version"] == 1
    assert "not a leaderboard" in plan["limits"]
    assert plan["manifest"]["count"] == 20
    assert plan["specs_count"] == 20
    for key in ("docker", "swebench", "disk", "predictions", "notes"):
        assert key in plan
    assert "available" in plan["docker"] and "daemon_ok" in plan["docker"]
    assert "installed" in plan["swebench"]
    tpl = plan["commands"]["official_template"]
    assert "swebench.harness.run_evaluation" in tpl
    assert "{predictions}" in tpl
    assert plan["predictions"]["count"] == 0


def test_dry_run_default_is_dry_without_flag():
    r = _cli("--json")
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["mode"] == "dry-run"


def test_dry_run_valid_jsonl_no_patch_body(tmp_path, manifest_ids):
    rows = [_row(manifest_ids[0]), _row(manifest_ids[1])]
    p = _write_jsonl(tmp_path / "pred.jsonl", rows)
    r = _cli("--dry-run", "--json", "--predictions", p)
    assert r.returncode == 0, r.stderr
    plan = json.loads(r.stdout)
    pred = plan["predictions"]
    assert pred["count"] == 2
    assert pred["instance_ids"] == [manifest_ids[0], manifest_ids[1]]
    assert pred["unknown"] == [] and pred["missing_patches"] == []
    assert SECRET_MARKER not in r.stdout
    assert "model_patch" not in r.stdout


def test_dry_run_json_list_predictions_rejected_or_validated(tmp_path, manifest_ids):
    # JSONL loader: a single-line JSON list is not an object row -> rc 2
    p = tmp_path / "pred.json"
    p.write_text(json.dumps([_row(manifest_ids[0])]), encoding="utf-8")
    r = _cli("--dry-run", "--json", "--predictions", str(p))
    assert r.returncode == 2
    assert "must be a JSON object" in r.stderr
    assert SECRET_MARKER not in r.stdout + r.stderr


def test_unknown_id_rejected_then_allowed(tmp_path, manifest_ids):
    p = _write_jsonl(tmp_path / "p.jsonl", [_row("nope__nope-1")])
    r = _cli("--dry-run", "--json", "--predictions", p)
    assert r.returncode == 2
    assert "unknown instance_id" in r.stderr
    r = _cli("--dry-run", "--json", "--predictions", p, "--allow-unknown")
    assert r.returncode == 0, r.stderr
    pred = json.loads(r.stdout)["predictions"]
    assert pred["unknown"] == ["nope__nope-1"]
    assert SECRET_MARKER not in r.stdout


def test_empty_patch_reported_and_require_patches(tmp_path, manifest_ids):
    p = _write_jsonl(tmp_path / "p.jsonl", [_row(manifest_ids[0], patch="  \n")])
    r = _cli("--dry-run", "--json", "--predictions", p)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["predictions"]["missing_patches"] == [manifest_ids[0]]
    r = _cli("--dry-run", "--json", "--predictions", p, "--require-patches")
    assert r.returncode == 2
    assert "empty model_patch" in r.stderr


@pytest.mark.parametrize("content", [
    "{not json}\n",
    json.dumps({"instance_id": "psf__requests-1", "model_patch": "x"}) + "\n",   # no model name
    json.dumps({"instance_id": "../evil", "model_name_or_path": "m", "model_patch": "x"}) + "\n",
    json.dumps({"instance_id": "a-1", "model_name_or_path": "m", "model_patch": 5}) + "\n",
    "[1, 2]\n",
])
def test_bad_predictions_rc2(tmp_path, content):
    p = tmp_path / "bad.jsonl"
    p.write_text(content, encoding="utf-8")
    r = _cli("--dry-run", "--json", "--predictions", str(p), "--allow-unknown")
    assert r.returncode == 2
    assert "SWEBENCH DOCKER GRADER ERROR" in r.stderr


def test_duplicate_prediction_id_rc2(tmp_path, manifest_ids):
    p = _write_jsonl(tmp_path / "d.jsonl", [_row(manifest_ids[0]), _row(manifest_ids[0])])
    r = _cli("--dry-run", "--json", "--predictions", p)
    assert r.returncode == 2
    assert "duplicate" in r.stderr


def test_run_requires_predictions_and_run_id():
    r = _cli("--run", "--run-id", "x1")
    assert r.returncode == 2
    assert "--run requires --predictions" in r.stderr
    r = _cli("--run", "--predictions", "/nonexistent.jsonl")
    assert r.returncode == 2
    assert "--run requires --run-id" in r.stderr


def test_run_missing_predictions_file_rc2(tmp_path):
    r = _cli("--run", "--run-id", "x1", "--predictions", str(tmp_path / "none.jsonl"))
    assert r.returncode == 2


def test_run_unsafe_run_id_rejected(gr, tmp_path, manifest_ids):
    p = _write_jsonl(tmp_path / "p.jsonl", [_row(manifest_ids[0])])
    with pytest.raises(gr.GraderError):
        gr.run_grader(str(gr.DEFAULT_MANIFEST), p, "bad id;rm", report_dir=str(tmp_path))


# ---------------- docker grader: run (in-process, mocked prerequisites) ----------------

def test_run_swebench_missing_honest_failure(gr, tmp_path, manifest_ids, monkeypatch, capsys):
    monkeypatch.setattr(gr, "check_docker",
                        lambda env=None: {"available": True, "version": "d", "daemon_ok": True})
    monkeypatch.setattr(gr, "check_swebench",
                        lambda env=None: {"installed": False, "version": None, "error": "nope"})

    def boom(*a, **k):
        raise AssertionError("harness must not be launched")
    monkeypatch.setattr(gr.subprocess, "Popen", boom)
    p = _write_jsonl(tmp_path / "p.jsonl", [_row(manifest_ids[0])])
    out = tmp_path / "rep.json"
    rc = gr.main(["--run", "--run-id", "t1", "--predictions", p, "--out", str(out)])
    assert rc == 1
    stdout = capsys.readouterr().out
    rep = json.loads(stdout)
    assert rep["complete"] is False
    assert rep["exit_code"] is None
    assert rep["error_kind"] == "swebench_not_installed"
    assert "score" not in rep and "resolved" not in rep
    assert SECRET_MARKER not in stdout
    assert json.loads(out.read_text())["complete"] is False
    assert SECRET_MARKER not in out.read_text()


def test_run_docker_unavailable_honest_failure(gr, tmp_path, manifest_ids, monkeypatch):
    monkeypatch.setattr(gr, "check_docker",
                        lambda env=None: {"available": False, "version": None,
                                          "daemon_ok": False, "error": "no docker"})
    monkeypatch.setattr(gr, "check_swebench",
                        lambda env=None: {"installed": True, "version": "1"})
    p = _write_jsonl(tmp_path / "p.jsonl", [_row(manifest_ids[0])])
    report, rc = gr.run_grader(str(gr.DEFAULT_MANIFEST), p, "t2", report_dir=str(tmp_path))
    assert rc == 1
    assert report["complete"] is False
    assert report["error_kind"] == "docker_unavailable"
    assert (tmp_path / "docker-grader-t2.json").exists()


def test_run_docker_daemon_down(gr, tmp_path, manifest_ids, monkeypatch):
    monkeypatch.setattr(gr, "check_docker",
                        lambda env=None: {"available": True, "version": "d", "daemon_ok": False,
                                          "error": "cannot connect"})
    monkeypatch.setattr(gr, "check_swebench",
                        lambda env=None: {"installed": True, "version": "1"})
    p = _write_jsonl(tmp_path / "p.jsonl", [_row(manifest_ids[0])])
    report, rc = gr.run_grader(str(gr.DEFAULT_MANIFEST), p, "t3", report_dir=str(tmp_path))
    assert rc == 1 and report["error_kind"] == "docker_daemon_unavailable"


class _FakeProc:
    def __init__(self, rc, log_fh):
        self.pid = 999999
        self.returncode = rc
        log_fh.write(b"official output token=abc123secret\n")

    def wait(self, timeout=None):
        return self.returncode


def test_run_with_mocked_prereqs_builds_shell_free_argv(gr, tmp_path, manifest_ids, monkeypatch):
    monkeypatch.setattr(gr, "check_docker",
                        lambda env=None: {"available": True, "version": "d", "daemon_ok": True})
    monkeypatch.setattr(gr, "check_swebench",
                        lambda env=None: {"installed": True, "version": "9"})
    calls = []

    def fake_popen(argv, **kw):
        calls.append((argv, kw))
        return _FakeProc(0, kw["stdout"])
    monkeypatch.setattr(gr.subprocess, "Popen", fake_popen)
    p = _write_jsonl(tmp_path / "p.jsonl", [_row(manifest_ids[0]), _row(manifest_ids[1])])
    report, rc = gr.run_grader(str(gr.DEFAULT_MANIFEST), p, "t4", max_workers=2,
                               report_dir=str(tmp_path), only=manifest_ids[0])
    assert rc == 0
    assert len(calls) == 1
    argv, kw = calls[0]
    assert isinstance(argv, list) and not kw.get("shell")
    assert argv[1:3] == ["-m", "swebench.harness.run_evaluation"]
    assert argv[argv.index("--run_id") + 1] == "t4"
    assert argv[argv.index("--max_workers") + 1] == "2"
    assert argv[argv.index("--predictions_path") + 1] == os.path.abspath(p)
    assert argv[argv.index("--instance_ids") + 1:] == [manifest_ids[0]]
    assert report["complete"] is True and report["exit_code"] == 0
    assert "abc123secret" not in report["output_tail"]
    assert SECRET_MARKER not in json.dumps(report)
    saved = json.loads((tmp_path / "docker-grader-t4.json").read_text())
    assert saved["exit_code"] == 0


def test_run_nonzero_exit_is_rc1(gr, tmp_path, manifest_ids, monkeypatch):
    monkeypatch.setattr(gr, "check_docker",
                        lambda env=None: {"available": True, "version": "d", "daemon_ok": True})
    monkeypatch.setattr(gr, "check_swebench",
                        lambda env=None: {"installed": True, "version": "9"})
    monkeypatch.setattr(gr.subprocess, "Popen",
                        lambda argv, **kw: _FakeProc(3, kw["stdout"]))
    p = _write_jsonl(tmp_path / "p.jsonl", [_row(manifest_ids[0])])
    report, rc = gr.run_grader(str(gr.DEFAULT_MANIFEST), p, "t5", report_dir=str(tmp_path))
    assert rc == 1 and report["exit_code"] == 3


def test_scrubbed_env_drops_secrets(gr, monkeypatch):
    monkeypatch.setenv("GAMA_FOO", "a")
    monkeypatch.setenv("MY_API_KEY", "b")
    monkeypatch.setenv("HARMLESS_VAR", "c")
    env = gr._clean_env()
    assert "GAMA_FOO" not in env and "MY_API_KEY" not in env
    assert env["HARMLESS_VAR"] == "c"


# ---------------- adapter: write_predictions_jsonl ----------------

def test_write_predictions_jsonl_rows_and_perms(ad, tmp_path):
    out = tmp_path / "sub" / "pred.jsonl"
    rows = [_row("psf__requests-1", "d1\n"), _row("psf__requests-2", "d2\n")]
    rows[0]["extra"] = "dropped"
    n = ad.write_predictions_jsonl(rows, out)
    assert n == 2
    assert stat.S_IMODE(out.stat().st_mode) == 0o600
    lines = out.read_text().splitlines()
    parsed = [json.loads(x) for x in lines]
    assert [p["instance_id"] for p in parsed] == ["psf__requests-1", "psf__requests-2"]
    assert set(parsed[0]) == {"instance_id", "model_name_or_path", "model_patch"}
    assert not [f for f in out.parent.iterdir() if f.name.endswith(".tmp")]


def test_write_predictions_jsonl_empty_and_overwrite(ad, tmp_path):
    out = tmp_path / "p.jsonl"
    out.write_text("old\n")
    assert ad.write_predictions_jsonl([], out) == 0
    assert out.read_text() == ""
    assert stat.S_IMODE(out.stat().st_mode) == 0o600


def test_write_predictions_jsonl_rejects_bad_rows(ad, tmp_path):
    out = tmp_path / "p.jsonl"
    out.write_text("keep\n")
    for bad in ([{"instance_id": "a-1", "model_name_or_path": "", "model_patch": "x"}],
                [{"instance_id": "a-1", "model_name_or_path": "m", "model_patch": None}],
                [{"instance_id": "../x", "model_name_or_path": "m", "model_patch": "x"}],
                ["notdict"]):
        with pytest.raises(ad.ManifestError):
            ad.write_predictions_jsonl(bad, out)
    assert out.read_text() == "keep\n"
    with pytest.raises(ad.ManifestError):
        ad.write_predictions_jsonl([], tmp_path)


def test_written_predictions_roundtrip_through_grader(ad, gr, tmp_path, manifest_ids):
    out = tmp_path / "p.jsonl"
    ad.write_predictions_jsonl([_row(manifest_ids[2])], out)
    info, rows = gr.load_predictions(out, manifest_ids)
    assert info["count"] == 1 and rows[0]["model_patch"].count(SECRET_MARKER) == 1


# ---------------- compare_opencode ----------------

def test_build_opencode_argv_positional_prompt(co):
    argv = co._build_opencode_argv("/bin/opencode", "prov/model", "do the thing", "/tmp/x")
    assert argv[:2] == ["/bin/opencode", "run"]
    assert "--prompt" not in argv
    assert argv[-1] == "do the thing"
    assert argv[argv.index("--model") + 1] == "prov/model"
    assert "--standalone" in argv and "--auto" in argv
    assert "/tmp/x" not in argv


def _compare(*args, env_extra=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GAMA")}
    env["PATH"] = "/nonexistent-bin"  # opencode never found/executed
    env.update(env_extra or {})
    return subprocess.run([sys.executable, str(BENCH / "compare_opencode.py"), "--dry-run",
                           "--json", "--opencode-bin", "definitely-not-opencode-bin"]
                          + list(args), capture_output=True, text=True, timeout=120,
                          cwd=str(ROOT), env=env)


def test_compare_dry_run_no_model_warns():
    r = _compare()
    assert r.returncode == 0, r.stderr
    plan = json.loads(r.stdout)
    assert plan["mode"] == "dry-run"
    assert plan["model"] == "(default)"
    assert any("model not explicit" in w for w in plan["warnings"])
    assert any("opencode" in w for w in plan["warnings"])
    tpl = plan["commands"]["opencode_task_template"]
    assert "--prompt" not in tpl and tpl[-1] == "{prompt}"
    assert plan["versions"]["opencode_found"] is False
    assert plan["count"] == len(plan["tasks"]) >= 1


def test_compare_dry_run_explicit_model_and_token_redacted():
    r = _compare("--model", "prov/m1", "--token", "tok-SUPERSECRET-123", "--only", "dedupe_order")
    assert r.returncode == 0, r.stderr
    assert "tok-SUPERSECRET-123" not in r.stdout
    plan = json.loads(r.stdout)
    assert plan["model"] == "prov/m1"
    assert not any("model not explicit" in w for w in plan["warnings"])
    assert plan["count"] == 1 and plan["tasks"][0]["id"] == "dedupe_order"
    assert plan["commands"]["opencode_task_template"][-2:] == ["prov/m1", "{prompt}"]
    assert "[REDACTED]" in plan["provenance"]["command"]


# ---------------- committed live report ----------------

@pytest.fixture(scope="module")
def live_report():
    return json.loads(REPORT.read_text(encoding="utf-8"))


def test_live_report_summary(live_report):
    rep = live_report
    assert rep["mode"] == "run"
    assert rep["complete"] is True and rep["success"] is True
    assert rep["model"] == "deepseek/deepseek-flash"
    s = rep["summary"]
    assert s["task_count"] == 2
    for side in ("gama", "opencode"):
        assert s[side]["passed"] == 2 and s[side]["failed"] == 0
        assert s[side]["errors"] == 0 and s[side]["valid"] == 2
        assert s[side]["pass_rate"] == 1.0
    assert sorted(r["id"] for r in rep["results"]) == ["dedupe_order", "parse_duration"]
    assert "not a leaderboard" in rep["limits"]


def test_live_report_provenance_and_no_secrets(live_report):
    prov = live_report["provenance"]
    cmd = prov["command"]
    assert cmd[cmd.index("--token") + 1] == "[REDACTED]"
    assert re.fullmatch(r"[0-9a-f]{64}", prov["runner_sha256"])
    assert re.fullmatch(r"[0-9a-f]{64}", prov["tasks_sha256"])
    assert live_report["versions"]["opencode_found"] is True
    assert live_report["gama"]["command"][live_report["gama"]["command"].index("--token") + 1] \
        == "[REDACTED]"
    text = REPORT.read_text(encoding="utf-8")
    for pat in (r"sk-[A-Za-z0-9]{16,}", r"Bearer\s+[A-Za-z0-9._-]{12,}",
                r"(?i)api[_-]?key\"\s*:\s*\"(?!\[REDACTED\])[^\"]+",
                r"/tmp/compare-opencode-[A-Za-z0-9_]+/(?:work|task)"):
        assert not re.search(pat, text), pat
