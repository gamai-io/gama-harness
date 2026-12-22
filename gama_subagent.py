#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gama_subagent.py — N izolovanih subagenata u paraleli (stdlib only).

Svrha:
  Pokreni N nezavisnih subagenata paralelno, svaki u SVOM kontekst folderu
  (+ opciono git-worktree), i vrati SAZETE rezultate.

Javni API:
  run(tasks, max_workers=6, runner=None, isolated_dir="/tmp/gama_subagents")
      tasks = [{"id": <hashable>, "prompt": <str>}, ...]
      Svaki task dobija svoj dir + svjezu izolaciju (thread; default runner
      pokrece svjez subprocess). `runner(task, workdir)` se injektuje.
      Vraca listu [{id, result, ok, ms, dir}].

  worktree(path, name)
      Ako je `path` git repo -> napravi `git worktree` i vrati njegovu putanju.
      Inace -> napravi obican dir i vrati ga.

Karakteristike:
  - konkurentnost preko ThreadPoolExecutor
  - per-task timeout (zadano 120s)
  - max_workers je capiran
  - svaki rezultat se skracuje na 4000 znakova (RESULT_CAP)

Samostalan — ne uvozi nista iz GAMA koda. Namjerno bez vanjskih zavisnosti.
"""

import json
import os
import shutil
import subprocess
import sys
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed

__all__ = ["run", "worktree", "RESULT_CAP", "DEFAULT_TIMEOUT"]

RESULT_CAP = 4000          # max znakova po (kondenzovanom) rezultatu
DEFAULT_TIMEOUT = 120      # sekundi po zadatku


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _safe_name(value):
    """Sigurno ime foldera/fajla od bilo kog id-a."""
    out = []
    for ch in str(value):
        if ch.isalnum() or ch in "-_.":
            out.append(ch)
        else:
            out.append("_")
    name = "".join(out).strip("._")
    return (name or "task")[:80]


def _condense(value):
    """Pretvori bilo koji rezultat u string i skrati na RESULT_CAP."""
    if value is None:
        return ""
    if not isinstance(value, str):
        try:
            value = json.dumps(value, ensure_ascii=False, default=str)
        except Exception:
            value = str(value)
    if len(value) > RESULT_CAP:
        extra = len(value) - RESULT_CAP
        value = value[:RESULT_CAP] + "\n...[truncated %d chars]" % extra
    return value


def _is_git_repo(path):
    try:
        r = subprocess.run(
            ["git", "-C", path, "rev-parse", "--is-inside-work-tree"],
            capture_output=True, text=True, timeout=15,
        )
        return r.returncode == 0 and r.stdout.strip() == "true"
    except Exception:
        return False


# ---------------------------------------------------------------------------
# worktree
# ---------------------------------------------------------------------------
def worktree(path, name):
    """
    Napravi izolovan radni prostor.

    - Ako je `path` git repo: `git worktree add` u novi dir (nova grana) i vrati ga.
    - Inace: napravi obican dir `<path>/<name>` i vrati ga.

    Vraca punu putanju.
    """
    base = os.path.abspath(path)
    safe = _safe_name(name)

    if os.path.isdir(base) and _is_git_repo(base):
        dest = os.path.join(os.path.dirname(base), "gama_wt_" + safe)
        branch = "gama/" + safe + "-" + str(int(time.time()))
        try:
            if os.path.isdir(dest):
                shutil.rmtree(dest, ignore_errors=True)
            subprocess.run(
                ["git", "-C", base, "worktree", "add", "-b", branch, dest],
                capture_output=True, text=True, timeout=60, check=True,
            )
            return dest
        except Exception:
            # fallback: obican dir (npr. grana vec postoji)
            os.makedirs(dest, exist_ok=True)
            return dest

    # nije git repo -> obican dir
    if os.path.isfile(base):
        base = os.path.dirname(base)
    dest = os.path.join(base, safe)
    os.makedirs(dest, exist_ok=True)
    return dest


# ---------------------------------------------------------------------------
# default runner — svjez subprocess po zadatku (stub: echo)
# ---------------------------------------------------------------------------
def _default_runner(task, workdir):
    """
    Stub runner: pokrece SVJEZ subprocess u `workdir` i vrati njegov stdout.
    U toku se moze zamijeniti pravim agentom preko `runner=`.
    """
    prompt = str(task.get("prompt", ""))
    script = (
        "import os, sys\n"
        "print('echo:' + sys.argv[1])\n"
        "print('cwd:' + os.getcwd())\n"
        "print('pid:' + str(os.getpid()))\n"
    )
    p = subprocess.run(
        [sys.executable, "-c", script, prompt],
        cwd=workdir, capture_output=True, text=True, timeout=DEFAULT_TIMEOUT,
    )
    return (p.stdout or "") + (p.stderr or "")


# ---------------------------------------------------------------------------
# per-task invoke sa tvrdim timeoutom
# ---------------------------------------------------------------------------
def _invoke(runner, task, workdir, timeout):
    """
    Pokreni runner(task, workdir) u izolovanom (daemon) threadu;
    vrati (result, err, ok, ms). Thread-timeout ne ubija thread ali oslobadja
    worker i proces moze izaci (daemon=True).
    """
    box = {}
    t0 = time.time()

    def _target():
        try:
            box["res"] = runner(task, workdir)
            box["ok"] = True
        except Exception:
            box["err"] = traceback.format_exc()
            box["ok"] = False

    th = threading.Thread(target=_target, daemon=True)
    th.start()
    th.join(timeout)
    ms = int((time.time() - t0) * 1000)

    if th.is_alive():
        return None, "timeout after %ss" % timeout, False, ms
    if not box.get("ok", False):
        return None, box.get("err", "unknown error"), False, ms
    return box.get("res"), None, True, ms


# ---------------------------------------------------------------------------
# run — glavni ulaz
# ---------------------------------------------------------------------------
def run(tasks, max_workers=6, runner=None, isolated_dir="/tmp/gama_subagents",
        timeout=DEFAULT_TIMEOUT):
    """
    Pokreni N izolovanih subagenata paralelno.

    Args:
      tasks:        [{"id": <hashable>, "prompt": <str>}, ...]
      max_workers:  maks. paralelnih subagenata (capiran na >=1)
      runner:       runner(task, workdir) -> result (injektovano).
                    Default: _default_runner (svjez subprocess, echo stub).
      isolated_dir: bazni dir; svaki task dobija svoj poddir.
      timeout:      sekundi po zadatku.

    Returns:
      [{"id", "result" (str, <=4000), "ok" (bool), "ms" (int), "dir" (str)}, ...]
    """
    runner = runner or _default_runner
    try:
        max_workers = int(max_workers)
    except Exception:
        max_workers = 6
    max_workers = max(1, max_workers)
    try:
        timeout = float(timeout)
    except Exception:
        timeout = DEFAULT_TIMEOUT

    os.makedirs(isolated_dir, exist_ok=True)

    # 1) pripremi zadatke + njihove izolovane foldere
    prepared = []
    stamp = int(time.time() * 1000)
    used_dirs = set()
    for i, t in enumerate(tasks or []):
        tid = t.get("id", i)
        wd = os.path.join(isolated_dir, _safe_name(tid))
        if wd in used_dirs:
            wd = "%s__%d" % (wd, stamp + i)
        used_dirs.add(wd)
        os.makedirs(wd, exist_ok=True)
        prepared.append((tid, t, wd))

    if not prepared:
        return []

    # 2) paralelno izvrsi (capiraj broj radnika)
    n = min(max_workers, len(prepared))
    results = {}
    ex = ThreadPoolExecutor(max_workers=n)
    futs = {}
    for tid, t, wd in prepared:
        futs[ex.submit(_invoke, runner, t, wd, timeout)] = (tid, t, wd)

    try:
        for f in as_completed(futs):
            tid, t, wd = futs[f]
            try:
                res, err, ok, ms = f.result()
            except Exception as e:
                res, err, ok, ms = None, "future error: %s" % e, False, -1
            results[tid] = {
                "id": tid,
                "result": _condense(res if ok else ("ERROR: %s" % err)),
                "ok": bool(ok),
                "ms": int(ms),
                "dir": wd,
            }
    finally:
        ex.shutdown(wait=False, cancel_futures=True)

    # 3) vrati u originalnom redoslijedu, sa ms i dir
    out = []
    for tid, t, wd in prepared:
        r = results.get(tid) or {"id": tid, "result": "", "ok": False, "dir": wd}
        out.append({
            "id": r["id"],
            "result": r["result"],
            "ok": r["ok"],
            "ms": r.get("ms", 0),
            "dir": r["dir"],
        })
    return out


# ---------------------------------------------------------------------------
# self-test
# ---------------------------------------------------------------------------
def self_test():
    """Stub runner vraca 'res-<id>' za 5 zadataka; provjeri dirs + sve OK."""
    tasks = [{"id": "t%d" % i, "prompt": "zadatak %d" % i} for i in range(1, 6)]

    def stub(task, workdir):
        # svaki task mora imati svoj, postojan dir
        assert os.path.isdir(workdir), "nema workdir %r" % workdir
        with open(os.path.join(workdir, "ctx.txt"), "w") as fh:
            fh.write("prompt=%s" % task.get("prompt"))
        time.sleep(0.05)
        return "res-%s" % task["id"]

    import tempfile
    base = tempfile.mkdtemp(prefix="gama_subagent_selftest_")
    try:
        res = run(tasks, max_workers=3, runner=stub, isolated_dir=base)

        assert len(res) == 5, "ocekivano 5 rezultata, dobiveno %d" % len(res)
        ids = [r["id"] for r in res]
        assert ids == ["t1", "t2", "t3", "t4", "t5"], "redoslijed/id: %r" % ids

        dirs = set()
        for r in res:
            assert r["ok"] is True, "%s nije ok: %s" % (r["id"], r["result"])
            assert r["result"] == "res-%s" % r["id"], "pogresan rezultat: %r" % r
            assert r["dir"] and os.path.isdir(r["dir"]), "task bez svog dir-a: %r" % r
            dirs.add(r["dir"])
            # kontekst fajl je u SVOM diru
            assert os.path.isfile(os.path.join(r["dir"], "ctx.txt"))
        assert len(dirs) == 5, "dir-ovi nisu izolovani: %d" % len(dirs)

        print("SELF-TEST OK: %d/%d zadataka, svaki sa svojim dir-om"
              % (sum(1 for r in res if r["ok"]), len(res)))
        for r in res:
            print("  [%s] %-8s %-40s dir=%s"
                  % ("OK" if r["ok"] else "FAIL", r["id"], r["result"], r["dir"]))
        return True
    finally:
        shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    ok = self_test()
    sys.exit(0 if ok else 1)
