"""Docker compose persistence (GAMA_DATA_DIR=/data) and Solo/default compatibility."""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_compose_and_dockerfile_persist_data_volume():
    compose = (ROOT / "packaging" / "docker-compose.yml").read_text(encoding="utf-8")
    assert "gamacode-data:/data" in compose
    assert "GAMA_DATA_DIR: /data" in compose
    assert "GAMA_STATE_DIR: /data/state" in compose
    assert "/.gamacode/out" not in compose

    bridge = (ROOT / "packaging" / "docker-compose.bridge.yml").read_text(encoding="utf-8")
    assert "gamacode-bridge-data:/data" in bridge
    assert "GAMA_DATA_DIR: /data" in bridge
    assert "/.gamacode/out" not in bridge
    assert "gamacode-bridge-data:" in bridge.split("volumes:", 1)[1]

    df = (ROOT / "packaging" / "Dockerfile").read_text(encoding="utf-8")
    assert "GAMA_DATA_DIR=/data" in df
    assert "GAMA_STATE_DIR=/data/state" in df
    assert "mkdir -p /data/state" in df
    assert "VOLUME [\"/data\"]" in df
    assert "chown -R 10001:0 /opt/gama-harness /data" in df

    ep = (ROOT / "packaging" / "docker-entrypoint.sh").read_text(encoding="utf-8")
    assert "GAMA_DATA_DIR" in ep and "not writable" in ep

    docs = (ROOT / "packaging" / "README_DOCKER.md").read_text(encoding="utf-8")
    assert "down -v" in docs and "Backup and restore" in docs and "GAMA_DATA_DIR" in docs
    install = (ROOT / "docs" / "INSTALL.md").read_text(encoding="utf-8")
    assert "GAMA_DATA_DIR=/data" in install


def test_data_dir_redirects_state_and_denies_secrets(tmp_path):
    data = tmp_path / "gama-data"
    env = dict(os.environ)
    env["GAMA_DATA_DIR"] = str(data)
    code = r'''
import json, os, sys, tempfile
import gama_harness as g
out = {
    "data": g.DATA_DIR,
    "workdir": g.WORKDIR,
    "sessions": g.SESSION_FILE,
    "meta": g.SESS_META_FILE,
    "owners": g.SESS_OWNERS_FILE,
    "plans": g.PLANS_DIR,
    "plan_modes": g.PLAN_MODES_FILE,
    "changes": g.CHANGES_DIR,
    "checkpoints": g._CK_DIR,
    "rewind": g._REWIND_DIR,
    "conv": g._CONV_MEM_FILE,
    "ledger": g._tl_db_path(),
    "jobs": g.JOBS_FILE,
    "hooks": g.HOOKS_FILE,
    "policy": g.POLICY_FILE,
    "idem": g._IDEM_DIR,
    "bg_subs": g._BG_SUBS_FILE,
    "subagents": g._SUBAGENT_HIST_FILE,
}
import gama_mcp_native as _mn, gama_mcp_oauth as _mo
out["mcp_registry"] = _mn.DEFAULT_PATH
out["mcp_oauth"] = _mo.STORE_PATH
os.makedirs(os.path.join(g.DATA_DIR, "uploads", "s1"), exist_ok=True)
with open(os.path.join(g.DATA_DIR, "uploads", "s1", "a.txt"), "w") as f:
    f.write("hi")
out["media"] = g._media_resolve("s1", "a.txt")
os.makedirs(os.path.join(g.DATA_DIR, "out"), exist_ok=True)
with open(os.path.join(g.DATA_DIR, "out", "ok.txt"), "w") as f:
    f.write("ok")
with open(os.path.join(g.DATA_DIR, "_sessions.json"), "w") as f:
    f.write("{}")
g._superadmin = lambda *a, **k: False
g._no_limit = lambda: False
g._product_desktop = lambda: False
out["fs_out_ok"] = g._fs_ok(os.path.join(g.DATA_DIR, "out", "ok.txt")) is not None
out["fs_sessions_denied"] = g._fs_ok(os.path.join(g.DATA_DIR, "_sessions.json")) is None
print(json.dumps(out))
'''
    r = subprocess.run([sys.executable, "-c", code], cwd=str(ROOT), env=env,
                       capture_output=True, text=True, timeout=90)
    assert r.returncode == 0, r.stderr
    res = json.loads(r.stdout.strip().splitlines()[-1])
    assert res["data"] == str(data)
    assert res["data"] != res["workdir"]
    for k in ("sessions", "meta", "owners", "plans", "plan_modes", "changes",
              "checkpoints", "rewind", "conv", "ledger", "jobs", "hooks", "policy",
              "idem", "bg_subs", "subagents", "mcp_registry", "mcp_oauth"):
        assert str(data) in res[k], (k, res[k])
    assert res["media"].startswith(str(data) + os.sep + "uploads")
    assert res["fs_out_ok"] is True
    assert res["fs_sessions_denied"] is True


def test_data_dir_unset_keeps_solo_desktop_layout(tmp_path):
    env = dict(os.environ)
    env.pop("GAMA_DATA_DIR", None)
    env.pop("GAMA_PERMISSION_MODE", None)
    env.pop("GAMA_DEFAULT_PERMISSION_MODE", None)
    env.pop("GAMA_PRODUCT_STRICT", None)
    env["GAMA_PROFILE"] = "external"
    code = r'''
import json
import gama_harness as g
print(json.dumps({"data": g.DATA_DIR, "workdir": g.WORKDIR,
                  "sessions": g.SESSION_FILE, "plans": g.PLANS_DIR,
                  "permission_mode": __import__("gama_permission_modes").current_mode("")}))
'''
    r = subprocess.run([sys.executable, "-c", code], cwd=str(ROOT), env=env,
                       capture_output=True, text=True, timeout=90)
    assert r.returncode == 0, r.stderr
    res = json.loads(r.stdout.strip().splitlines()[-1])
    assert res["data"] == res["workdir"] == str(ROOT)
    assert res["sessions"].startswith(str(ROOT))
    assert res["plans"].startswith(str(ROOT))
    # Safe default: file edits allowed; shell/send/network ask.
    assert res["permission_mode"] == "acceptEdits"
