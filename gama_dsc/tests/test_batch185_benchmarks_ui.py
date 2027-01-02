"""Batch 185: benchmark specs/slice/adapters and worktree UI static checks (offline)."""
import hashlib
import importlib.util
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
BENCH = ROOT / "benchmarks"
APP_JS = ROOT / "ui" / "app.js"


def _load(name):
    path = BENCH / (name + ".py")
    if str(BENCH) not in sys.path:
        sys.path.insert(0, str(BENCH))
    spec = importlib.util.spec_from_file_location("b185_" + name, str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def gb():
    return _load("gamacode_bench")


@pytest.fixture(scope="module")
def swe():
    return _load("swebench_adapter")


@pytest.fixture(scope="module")
def tba():
    return _load("terminal_bench_adapter")


@pytest.fixture(scope="module")
def cmp_oc():
    return _load("compare_opencode")


def _run(script, *args, timeout=60):
    return subprocess.run([sys.executable, "-E", "-s", "-B", str(BENCH / script)] + list(args),
                          capture_output=True, text=True, timeout=timeout)


def _sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


# ---------------------------------------------------------------- env specs

def test_env_specs_cover_manifest(swe):
    specs = swe.load_env_specs()
    manifest = json.loads((BENCH / "swebench_verified_mini20.json").read_text("utf-8"))
    ids = [i["instance_id"] for i in manifest["instances"]]
    assert len(specs) == 20
    assert len(ids) == 20
    assert set(specs) == set(ids)
    for iid, s in specs.items():
        assert isinstance(s["python"], str) and re.match(r"^3\.\d+$", s["python"]), iid
        assert isinstance(s["install"], list) and all(isinstance(x, str) for x in s["install"])
        assert isinstance(s["env"], dict)
        assert all(isinstance(k, str) and isinstance(v, str) for k, v in s["env"].items())
        assert s["p2p_mode"] in ("nodeids", "files")


def test_env_specs_preserved_entries(swe):
    specs = swe.load_env_specs()
    flask = specs["pallets__flask-5014"]
    assert flask["install"][:2] == ["-e", "."]
    assert "Werkzeug<3" in flask["install"]
    assert flask["p2p_mode"] == "nodeids"
    pt = specs["pytest-dev__pytest-10356"]
    assert pt["install"][:2] == ["-e", "."]
    assert pt["env"].get("SETUPTOOLS_SCM_PRETEND_VERSION") == "7.2.0"
    assert pt["p2p_mode"] in ("nodeids", "files")


def test_swebench_dry_run_has_20_instances():
    r = _run("swebench_adapter.py", "--dry-run")
    assert r.returncode == 0, r.stderr
    data = json.loads(r.stdout)
    insts = data.get("instances")
    if insts is None:
        insts = data.get("tasks")
    assert isinstance(insts, list) and len(insts) == 20


# ---------------------------------------------------------- terminal slice

SLICE = BENCH / "terminal_bench_slice.json"
SLICE_IDS = ["log_error_summary", "backup_quoting", "csv_to_json", "build_script", "cleanup_dry_run"]


def test_slice_loads_and_is_safe(gb):
    tasks = gb._load_tasks(SLICE)
    assert [t["id"] for t in tasks] == SLICE_IDS
    assert gb._load_suite(SLICE) == "terminal-coding-slice-v1"
    for t in tasks:
        assert t["title"].strip()
        assert t["test_cmd"][0] == "{python}"
        assert t["test_cmd"][-1] in t["files"]
        for rel in t["files"]:
            p = pathlib.PurePosixPath(rel)
            assert not p.is_absolute() and ".." not in p.parts


@pytest.mark.parametrize("tid", SLICE_IDS)
def test_slice_baseline_fails_with_rc1(gb, tmp_path, tid):
    task = next(t for t in gb._load_tasks(SLICE) if t["id"] == tid)
    root = tmp_path / tid
    root.mkdir()
    for rel, content in task["files"].items():
        dest = root / pathlib.PurePosixPath(rel)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
    cmd = [sys.executable, "-E", "-s", "-B"] + task["test_cmd"][1:]
    r = subprocess.run(cmd, cwd=str(root), capture_output=True, text=True, timeout=60)
    assert r.returncode == 1, (r.returncode, r.stdout, r.stderr)


def test_terminal_adapter_dry_run_shape():
    r = _run("terminal_bench_adapter.py", "--dry-run")
    assert r.returncode == 0, r.stderr
    d = json.loads(r.stdout)
    assert d["schema_version"] == 1
    assert d["mode"] == "dry-run"
    assert d["suite"] == "terminal-coding-slice-v1"
    assert d["count"] == 5 == len(d["tasks"])
    assert [t["id"] for t in d["tasks"]] == SLICE_IDS
    assert all(t["title"] and t["test_cmd"][0] == "{python}" for t in d["tasks"])
    assert d["sha256"] == _sha(SLICE)
    assert "not official Terminal-Bench" in d["limits"]


def test_terminal_adapter_list_mode_and_errors():
    r = _run("terminal_bench_adapter.py", "--list")
    assert r.returncode == 0, r.stderr
    d = json.loads(r.stdout)
    assert d["mode"] == "list" and d["count"] == 5
    assert _run("terminal_bench_adapter.py", "--run", "--dry-run").returncode == 2
    assert _run("terminal_bench_adapter.py", "--dry-run", "--bogus-flag").returncode == 2


def test_terminal_adapter_forward_argv(tba):
    args, unknown = tba._build_parser().parse_known_args(
        ["--run", "--only", "csv_to_json", "--model", "m1", "--sanitize-out"])
    argv = tba.build_forward_argv(args, "slice.json", unknown)
    assert argv[:2] == ["--tasks", "slice.json"]
    assert argv[argv.index("--only") + 1] == "csv_to_json"
    assert argv[argv.index("--model") + 1] == "m1"
    assert "--sanitize-out" in argv


def test_gamacode_bench_suite_override(gb, tmp_path):
    tasks = [{"id": "t1", "issue": "fix", "test_cmd": ["{python}", "t.py"],
              "files": {"t.py": "raise SystemExit(1)\n"}}]
    p = tmp_path / "t.json"
    p.write_text(json.dumps({"suite": "my-suite-x", "tasks": tasks}), encoding="utf-8")
    assert gb._load_suite(p) == "my-suite-x"
    assert len(gb._load_tasks(p)) == 1
    p.write_text(json.dumps({"tasks": tasks}), encoding="utf-8")
    assert gb._load_suite(p) == gb.SUITE
    assert gb._load_suite(tmp_path / "missing.json") == gb.SUITE


# ---------------------------------------------------------- compare_opencode

def _dry(*args):
    r = _run("compare_opencode.py", "--dry-run", "--json", *args)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_compare_dry_run_shape(gb):
    d = _dry()
    assert d["mode"] == "dry-run"
    assert d["schema_version"] == 1
    assert d["limits"].startswith("not a leaderboard")
    n = len(gb._load_tasks(BENCH / "tasks.json"))
    assert n == 12
    assert d["count"] == n == len(d["tasks"])
    assert d["suite"].endswith("-vs-opencode")
    assert d["gama_health"] == {"checked": False}
    prov = d["provenance"]
    assert prov["runner"] == "benchmarks/compare_opencode.py"
    assert prov["runner_sha256"] == _sha(BENCH / "compare_opencode.py")
    assert prov["tasks_sha256"] == _sha(BENCH / "tasks.json")
    oc = d["commands"]["opencode_task_template"]
    assert oc[1:4] == ["run", "--standalone", "--auto"] and "--model" in oc
    gt = d["commands"]["gama_bench_template"]
    assert "--sanitize-out" in gt and "gamacode_bench.py" in " ".join(gt)
    assert gt[gt.index("--token") + 1] == "[REDACTED]"
    if not os.environ.get("GAMA_BENCH_MODEL"):
        assert d["model"] == "(default)"
        assert any("model not explicit" in w for w in d["warnings"])


def test_compare_dry_run_explicit_model_and_only():
    first = json.loads((BENCH / "tasks.json").read_text("utf-8"))["tasks"][0]["id"]
    d = _dry("--model", "vendor/model-x", "--only", "nonexistent-zzz," + first)
    assert d["model"] == "vendor/model-x"
    assert not any("model not explicit" in w for w in d["warnings"])
    oc = d["commands"]["opencode_task_template"]
    assert oc[oc.index("--model") + 1] == "vendor/model-x"
    gt = d["commands"]["gama_bench_template"]
    assert gt[gt.index("--model") + 1] == "vendor/model-x"
    assert d["count"] == 1 and [t["id"] for t in d["tasks"]] == [first]


def test_compare_only_no_match_errors():
    r = _run("compare_opencode.py", "--dry-run", "--only", "nonexistent-zzz")
    assert r.returncode == 2
    assert "matched no tasks" in r.stderr


def test_compare_run_and_dry_run_conflict():
    assert _run("compare_opencode.py", "--run", "--dry-run").returncode == 2


def test_compare_dry_run_inprocess_no_opencode(cmp_oc, monkeypatch, capsys):
    monkeypatch.delenv("GAMA_BENCH_MODEL", raising=False)
    monkeypatch.setattr(cmp_oc, "_opencode_version",
                        lambda *a, **k: {"binary": "opencode", "found": False,
                                         "version": None, "error": "opencode not found on PATH"})
    assert cmp_oc.main(["--dry-run", "--token", "SEKRET123"]) == 0
    out = capsys.readouterr().out
    assert "SEKRET123" not in out
    d = json.loads(out)
    assert d["versions"]["opencode_found"] is False
    assert any("opencode binary not found" in w for w in d["warnings"])
    assert "[REDACTED]" in d["provenance"]["command"]


def test_compare_redaction_helpers(cmp_oc):
    assert cmp_oc._redact_argv(["--token", "abc", "--x", "1"]) == ["--token", "[REDACTED]", "--x", "1"]
    assert cmp_oc._redact_argv(["--token=abc"]) == ["--token=[REDACTED]"]
    assert cmp_oc._redact_argv(["--api-secret=zz", "--model", "m"]) == ["--api-secret=[REDACTED]", "--model", "m"]
    rep = {"a": "x SEK y", "b": ["SEK", {"c": "SEK"}], "n": 3}
    assert cmp_oc._scrub_token(rep, "SEK") == {
        "a": "x [REDACTED] y", "b": ["[REDACTED]", {"c": "[REDACTED]"}], "n": 3}
    assert cmp_oc._scrub_token(rep, "") == rep


def test_compare_argv_builders_and_env(cmp_oc):
    argv = cmp_oc._build_opencode_argv("/bin/oc", "mm", "PROMPT", "/tmp/x")
    assert argv == ["/bin/oc", "run", "--standalone", "--auto", "--model", "mm",
                    "--prompt", "PROMPT", "/tmp/x"]
    g = cmp_oc._build_gama_argv("t.json", "mm", "o.json", "http://127.0.0.1:1", "tok", only="a")
    assert "--sanitize-out" in g and g[g.index("--only") + 1] == "a"
    env = cmp_oc._opencode_env({"PATH": "/bin", "HOME": "/h", "GAMA_X": "1",
                                "HARNESS_TOKEN": "t", "MY_HARNESS_SECRET": "s",
                                "OPENAI_API_KEY": "k"})
    assert env == {"PATH": "/bin", "HOME": "/h", "OPENAI_API_KEY": "k"}
    assert cmp_oc._classify_opencode_error("401 unauthorized", "") == "opencode_auth_error"
    assert cmp_oc._classify_opencode_error("boom", "") == "opencode_exit"


# ---------------------------------------------------------------- UI static

def _wt_block():
    src = APP_JS.read_text(encoding="utf-8")
    start = src.index("function loadWorktreePanel()")
    m = re.search(r"\n  function [A-Za-z_]", src[start + 10:])
    end = start + 10 + m.start() if m else len(src)
    return src[start:end]


def test_ui_worktree_markers_and_actions():
    b = _wt_block()
    for marker in ("wtDiff", "wtTest", "wtMerge", "wtReject", "wtPreview"):
        assert marker in b, marker
    for act in ("diff", "test", "merge", "reject"):
        assert 'action: "%s"' % act in b, act
    assert "Merge worktree branch into repo?" in b
    assert "Reject and remove session worktree?" in b
    assert '"Merged: "' in b
    assert "Worktree rejected" in b
    assert "pv.textContent" in b


def test_ui_worktree_no_innerhtml():
    b = _wt_block()
    assert "innerHTML" not in b
    assert "insertAdjacentHTML" not in b
    assert "document.write" not in b


def test_ui_app_js_syntax():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, "--check", str(APP_JS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr


def test_compare_opencode_run_group_timeout_and_success():
    import importlib.util, pathlib, sys, time
    p = pathlib.Path(__file__).resolve().parents[2] / "benchmarks" / "compare_opencode.py"
    spec = importlib.util.spec_from_file_location("cmp_open_185_t", str(p))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    rc, out, err, to = mod._run_group([sys.executable, "-c", "print('ok')"], timeout=5)
    assert rc == 0 and "ok" in out and to is False
    t0 = time.time()
    rc2, out2, err2, to2 = mod._run_group([sys.executable, "-c", "import time; time.sleep(30)"], timeout=0.5)
    assert to2 is True and rc2 == 124 and (time.time() - t0) < 4.0
