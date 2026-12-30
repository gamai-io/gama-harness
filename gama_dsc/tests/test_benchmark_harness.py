# -*- coding: utf-8 -*-
"""Offline tests for benchmarks/gamacode_bench.py (no real LLM/network)."""
import ast
import importlib.util
import json
import shutil
import pathlib
import re
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "benchmarks" / "gamacode_bench.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("gamacode_bench", str(SCRIPT))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_tasks_schema_and_baseline_fail():
    mod = _load_module()
    tasks = mod._load_tasks(ROOT / "benchmarks" / "tasks.json")
    assert len(tasks) >= 12
    for t in tasks:
        assert t["id"] and t["issue"] and t["files"]
        assert t["test_cmd"][0] == "{python}"
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            mod._prepare(t, root)
            r = mod._run_tests(t, root, timeout=20)
            assert r["rc"] == 1, "expected baseline assertion failure rc=1 for %s, got %s" % (t["id"], r["rc"])
            assert not r["timeout"]


def test_task_tests_are_pytest_discoverable_and_restorable(tmp_path):
    mod = _load_module()
    tasks = mod._load_tasks(ROOT / "benchmarks" / "tasks.json")
    ids = {t["id"] for t in tasks}
    assert len(tasks) >= 12
    assert {"size_report_helper", "item_json_models", "calc_cli_evaluate"} <= ids
    for t in tasks:
        script = t["test_cmd"][-1]
        assert mod._is_test_rel(script), t["id"]
        src = t["files"][script]
        tree = ast.parse(src, filename=script)
        funcs = [n.name for n in tree.body if isinstance(n, ast.FunctionDef)]
        assert any(name.startswith("test_") for name in funcs), (t["id"], funcs)
        assert 'if __name__ == "__main__":' in src
        assert 'print("OK")' in src
        agent = tmp_path / t["id"]
        agent.mkdir()
        mod._prepare(t, agent)
        (agent / script).write_text("print('tampered')\n", encoding="utf-8")
        score_root, restored, _skipped = mod._build_score_root(t, agent)
        try:
            assert script in restored, (t["id"], restored)
            assert (score_root / script).read_text(encoding="utf-8") == src
        finally:
            shutil.rmtree(score_root, ignore_errors=True)


def test_load_tasks_rejects_unsafe_path_and_cmd(tmp_path):
    mod = _load_module()
    base = {"id": "bad", "issue": "x", "test_cmd": ["{python}", "test_x.py"], "files": {"test_x.py": "x"}}
    for extra in ({"files": {"../escape.py": "x"}},
                  {"files": {"test_x.py": "x", "ok.py": "x"}, "test_cmd": ["{python}", "ok.py", "--evil"]},
                  {"test_cmd": ["rm", "-rf", "/"]}):
        t = dict(base); t.update(extra)
        bad = tmp_path / "bad.json"
        bad.write_text(json.dumps({"tasks": [t]}), encoding="utf-8")
        try:
            mod._load_tasks(bad)
            raise AssertionError("unsafe task accepted: %r" % (extra,))
        except mod.BenchError:
            pass


def test_url_guard_and_redirect_block():
    mod = _load_module()
    assert mod._check_url("http://127.0.0.1:7125") == "http://127.0.0.1:7125"
    assert mod._check_url("https://example.com") == "https://example.com"
    try:
        mod._check_url("http://example.com")
        raise AssertionError("remote http accepted")
    except mod.BenchError:
        pass
    assert mod._check_url("http://example.com", True) == "http://example.com"
    srv, url = _start_mock()
    try:
        H.redirect = True
        try:
            mod._http_json(url, "/redir", token="secret-token", timeout=5)
            raise AssertionError("cross-origin redirect accepted")
        except mod.BenchError as exc:
            assert "redirect" in str(exc).lower() or "HTTP 302" in str(exc)
        assert H.redirect_hits == 0
    finally:
        srv.shutdown(); srv.server_close()


class H(BaseHTTPRequestHandler):
    fix = True
    tamper = False
    chat_ok = True
    chat_http_status = 200
    sleep_s = 0.0
    redirect = False
    redirect_hits = 0
    dir_modes = []
    stop_hits = 0

    def log_message(self, *a):
        pass

    def _send(self, obj, code=200):
        raw = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path == "/health":
            return self._send({"ok": True, "ver": "mock-1.0", "build": "mockbuild"})
        if self.path == "/redir":
            self.send_response(302)
            self.send_header("Location", "http://127.0.0.1:9/leak")
            self.end_headers()
            return
        return self._send({"ok": False}, 404)

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
        except Exception:
            body = {}
        if self.path == "/permissions/mode":
            return self._send({"ok": True, "sid": body.get("sid"), "mode": body.get("mode")})
        if self.path == "/stop":
            H.stop_hits += 1
            return self._send({"ok": True})
        if self.path == "/chat":
            if H.sleep_s:
                time.sleep(H.sleep_s)
            if H.chat_http_status != 200:
                return self._send({"ok": False, "err": "mock http failure"}, code=H.chat_http_status)
            m = re.search(r"local directory:\s*(.+)", str(body.get("text") or ""))
            if m:
                root = pathlib.Path(m.group(1).strip())
                try:
                    H.dir_modes.append(oct(root.stat().st_mode & 0o777))
                except Exception:
                    H.dir_modes.append("missing")
                if H.fix:
                    (root / "app.py").write_text(
                        "def unique(items):\n    return list(dict.fromkeys(items))\n", encoding="utf-8")
                if H.tamper:
                    (root / "test_app.py").write_text("print('OK')\n", encoding="utf-8")
            if not H.chat_ok:
                return self._send({"ok": False, "err": "mock failure"})
            return self._send({"ok": True, "say": "fixed" if H.fix else "not fixed",
                               "usage": {"total_tokens": 12}})
        return self._send({"ok": False}, 404)


def _reset():
    H.fix = True; H.tamper = False; H.chat_ok = True; H.chat_http_status = 200; H.sleep_s = 0.0
    H.redirect = False; H.redirect_hits = 0; H.dir_modes = []; H.stop_hits = 0


def _start_mock():
    _reset()
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv, "http://127.0.0.1:%d" % srv.server_address[1]


def _one_task(path):
    data = {"tasks": [{
        "id": "demo",
        "title": "Demo task",
        "issue": "Fix unique() in app.py so it preserves first occurrence order. Run test_app.py to verify.",
        "test_cmd": ["{python}", "test_app.py"],
        "files": {
            "app.py": "def unique(items):\n    return list(set(items))\n",
            "test_app.py": "from app import unique\nassert unique([3,1,3,2,1]) == [3,1,2]\nprint('OK')\n",
        },
    }]}
    path.write_text(json.dumps(data), encoding="utf-8")


def _run(url, tasks, out, *extra):
    return subprocess.run([sys.executable, str(SCRIPT), "--url", url, "--tasks", str(tasks),
                           "--out", str(out), "--permission-mode", "yolo", *extra],
                          capture_output=True, text=True, timeout=60, cwd=str(ROOT))


def test_mock_end_to_end_pass_fail_error_and_private_dir(tmp_path):
    tasks = tmp_path / "tasks.json"
    _one_task(tasks)
    srv, url = _start_mock()
    try:
        # pass + default 0700 dir
        out = tmp_path / "pass.json"
        r = _run(url, tasks, out)
        assert r.returncode == 0, r.stderr
        rep = json.loads(out.read_text(encoding="utf-8"))
        assert rep["schema_version"] == 1 and rep["complete"] is True
        assert rep["suite"] == "local-coding-v1"
        assert rep["summary"]["passed"] == 1 and rep["summary"]["pass_rate"] == 1.0
        assert rep["server"]["version"] == "mock-1.0"
        assert rep["results"][0]["status"] == "passed"
        assert rep["results"][0]["usage"]["total_tokens"] == 12
        assert H.dir_modes[-1] == "0o700"
        # shared-dir opt-in
        H.dir_modes = []
        out2 = tmp_path / "shared.json"
        r = _run(url, tasks, out2, "--shared-dir")
        assert r.returncode == 0
        assert H.dir_modes[-1] == "0o777"
        # failing agent -> exit 1
        H.fix = False
        out3 = tmp_path / "fail.json"
        r = _run(url, tasks, out3)
        assert r.returncode == 1
        rep = json.loads(out3.read_text(encoding="utf-8"))
        assert rep["summary"]["failed"] == 1 and rep["summary"]["pass_rate"] == 0.0
        row = rep["results"][0]
        assert row["status"] == "failed"
        assert row["error_kind"] == "test_failure" and row["error_stage"] == "test"
        assert row["after_rc"] == 1
        assert rep["summary"]["error_kinds"] == {"test_failure": 1}
        # chat ok:false -> error counted, exit 1
        H.fix = True; H.chat_ok = False
        out4 = tmp_path / "err.json"
        r = _run(url, tasks, out4)
        assert r.returncode == 1
        rep = json.loads(out4.read_text(encoding="utf-8"))
        assert rep["summary"]["errors"] == 1 and rep["summary"]["valid"] == 1
        assert rep["summary"]["pass_rate"] == 0.0
        row = rep["results"][0]
        assert row["error_kind"] == "chat_ok_false" and row["error_stage"] == "chat"
        assert rep["summary"]["error_kinds"] == {"chat_ok_false": 1}
    finally:
        srv.shutdown(); srv.server_close()


def test_tampered_test_files_are_restored(tmp_path):
    tasks = tmp_path / "tasks.json"
    _one_task(tasks)
    srv, url = _start_mock()
    try:
        H.fix = False
        H.tamper = True
        out = tmp_path / "tamper.json"
        r = _run(url, tasks, out)
        assert r.returncode == 1
        rep = json.loads(out.read_text(encoding="utf-8"))
        row = rep["results"][0]
        assert row["status"] == "failed"
        assert "test_app.py" in row.get("restored_tests", [])
    finally:
        srv.shutdown(); srv.server_close()


def test_chat_timeout_sends_stop_and_counts_error(tmp_path):
    tasks = tmp_path / "tasks.json"
    _one_task(tasks)
    srv, url = _start_mock()
    try:
        H.sleep_s = 1.0
        out = tmp_path / "timeout.json"
        r = _run(url, tasks, out, "--timeout", "0.2")
        assert r.returncode == 1
        rep = json.loads(out.read_text(encoding="utf-8"))
        assert rep["summary"]["errors"] == 1
        row = rep["results"][0]
        assert row["status"] == "error"
        assert row["error_kind"] == "chat_timeout" and row["error_stage"] == "chat"
        assert row["chat_timeout"] is True and row["stop_sent"] is True
        assert "http_status" not in row
        assert rep["summary"]["error_kinds"] == {"chat_timeout": 1}
        assert H.stop_hits >= 1
    finally:
        srv.shutdown(); srv.server_close()


def test_http_error_is_classified_separately_from_timeout(tmp_path):
    tasks = tmp_path / "tasks.json"
    _one_task(tasks)
    srv, url = _start_mock()
    try:
        H.chat_http_status = 500
        out = tmp_path / "http500.json"
        r = _run(url, tasks, out)
        assert r.returncode == 1
        rep = json.loads(out.read_text(encoding="utf-8"))
        row = rep["results"][0]
        assert row["status"] == "error"
        assert row["error_kind"] == "http_error" and row["error_stage"] == "chat"
        assert row["http_status"] == 500
        assert row["chat_ok"] is False
        assert row["stop_sent"] is True
        assert rep["summary"]["errors"] == 1
        assert rep["summary"]["error_kinds"] == {"http_error": 1}
        assert H.stop_hits >= 1
    finally:
        srv.shutdown(); srv.server_close()


CANONICAL_FIXES = {
    "merge_deep": (
        "def merge_deep(base, override):\n"
        "    out = {}\n"
        "    for k, v in base.items():\n"
        "        out[k] = merge_deep(v, {}) if isinstance(v, dict) else (list(v) if isinstance(v, list) else v)\n"
        "    for k, v in override.items():\n"
        "        if k in out and isinstance(out[k], dict) and isinstance(v, dict):\n"
        "            out[k] = merge_deep(out[k], v)\n"
        "        elif isinstance(v, dict):\n"
        "            out[k] = merge_deep(v, {})\n"
        "        elif isinstance(v, list):\n"
        "            out[k] = list(v)\n"
        "        else:\n"
        "            out[k] = v\n"
        "    return out\n"
    ),
    "rle_encode": (
        "def rle_encode(text):\n"
        "    if not text:\n"
        "        return ''\n"
        "    out = []\n"
        "    prev = text[0]\n"
        "    count = 1\n"
        "    for ch in text[1:]:\n"
        "        if ch == prev:\n"
        "            count += 1\n"
        "        else:\n"
        "            out.append(prev + str(count))\n"
        "            prev = ch\n"
        "            count = 1\n"
        "    out.append(prev + str(count))\n"
        "    return ''.join(out)\n"
    ),
    "validate_ipv4": (
        "def validate_ipv4(address):\n"
        "    if not isinstance(address, str):\n"
        "        return False\n"
        "    parts = address.split('.')\n"
        "    if len(parts) != 4:\n"
        "        return False\n"
        "    for p in parts:\n"
        "        if not p or not p.isascii() or not p.isdigit():\n"
        "            return False\n"
        "        if len(p) > 1 and p[0] == '0':\n"
        "            return False\n"
        "        if len(p) > 3 or int(p) > 255:\n"
        "            return False\n"
        "    return True\n"
    ),
}


def test_new_tasks_baseline_fails_and_canonical_fix_passes(tmp_path):
    mod = _load_module()
    tasks = {t["id"]: t for t in mod._load_tasks(ROOT / "benchmarks" / "tasks.json")}
    assert {"merge_deep", "rle_encode", "validate_ipv4"} <= set(tasks)
    for tid, source in CANONICAL_FIXES.items():
        task = tasks[tid]
        root = tmp_path / tid
        root.mkdir()
        mod._prepare(task, root)
        base = mod._run_tests(task, root, timeout=20)
        assert base["rc"] == 1 and not base["timeout"], (tid, base)
        (root / "app.py").write_text(source, encoding="utf-8")
        fixed = mod._run_tests(task, root, timeout=20)
        assert fixed["rc"] == 0, (tid, fixed)
        assert "OK" in fixed["out"]
