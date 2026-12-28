# -*- coding: utf-8 -*-
"""gama_codeexec — izolovano izvrsavanje code_mode runnera i lokalni root fallback.

ROOTLESS_SPLIT_V1 (20.12.2026): privilegovane operacije (drop na nobody, chown,
systemctl restart) su izdvojene iz gama_harness.py u ovaj modul.
- Pod rootless (User=gama) harness zove `gama_helper_client` (root helper servis).
- Ako harness radi kao root (legacy), ovaj modul radi lokalni fallback.
"""
from __future__ import annotations

import os
import subprocess
import time
from typing import Callable, Dict, Optional


def code_preexec(cpu_s: int) -> Callable[[], None]:
    """rlimit + drop na nobody (nema tajni u env-u); lokalni root fallback."""
    _cpu = int(cpu_s) + 5

    def _f() -> None:
        try:
            import resource as _rc
            _rc.setrlimit(_rc.RLIMIT_CPU, (_cpu, _cpu + 2))
            _rc.setrlimit(_rc.RLIMIT_AS, (2 * 1024 ** 3, 2 * 1024 ** 3))
            _rc.setrlimit(_rc.RLIMIT_FSIZE, (50 * 1024 ** 2, 50 * 1024 ** 2))
            _rc.setrlimit(_rc.RLIMIT_NPROC, (64, 64))
        except Exception:
            pass
        try:
            os.setgroups([])
        except Exception:
            pass
        try:
            os.setgid(65534)
            os.setuid(65534)
        except Exception:
            pass

    return _f


def chown_nobody(directory: str, runner: str) -> bool:
    """Root fallback: chown dir+runner na nobody (65534)."""
    try:
        os.chown(directory, 65534, 65534)
        os.chown(runner, 65534, 65534)
        os.chmod(directory, 0o777)
        os.chmod(runner, 0o644)
        return True
    except Exception:
        return False


def run_local(runner: str, directory: str, timeout_s: int, env: Dict[str, str]) -> Dict[str, object]:
    """Lokalni root fallback: pokreni runner kao nobody sa rlimitima."""
    t0 = time.time()
    try:
        p = subprocess.run(["/usr/bin/python3", "-I", runner], capture_output=True, text=True,
                           timeout=int(timeout_s), cwd=directory, env=env,
                           preexec_fn=code_preexec(int(timeout_s)))
    except subprocess.TimeoutExpired:
        return {"ok": False, "timeout": True, "ms": int((time.time() - t0) * 1000)}
    except Exception as e:
        return {"ok": False, "err": str(e)[:200]}
    return {"ok": p.returncode == 0, "rc": p.returncode,
            "stdout": p.stdout or "", "stderr": p.stderr or "",
            "ms": int((time.time() - t0) * 1000)}


def schedule_self_restart(delay_s: float = 1.0) -> bool:
    """Lokalni root fallback: zakazi restart gama-harness servisa."""
    try:
        d = float(delay_s)
        if d != d or d < 0 or d > 300:
            d = 1.0
    except Exception:
        d = 1.0
    try:
        subprocess.Popen(["/bin/sh", "-c", "sleep %.3f; systemctl restart gama-harness" % d],
                         start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception:
        return False


def read_env_file(path: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for ln in f:
                s = ln.strip()
                if not s or s.startswith("#") or "=" not in s:
                    continue
                if s.startswith("export "):
                    s = s[7:].strip()
                k, v = s.split("=", 1)
                out[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    return out
