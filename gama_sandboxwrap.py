import contextlib
import os
import shutil
import signal
import subprocess
import threading
import time

DENY_ENV = (
    "GAMA_TOKEN",
    "GAMA_API_KEY",
    "GAMA_API_KEYS",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "API_KEY",
    "TOKEN",
    "SECRET",
    "PASSWORD",
    "AWS_ACCESS_KEY_ID",
    "AWS_SECRET_ACCESS_KEY",
)

MODES = ("auto", "offline", "net", "direct")
MAX_OUTPUT_CHARS = 200_000
GAMA_WHICH_TTL = 60.0
_READ_CHUNK = 65536

_BASE_ENV = ("PATH", "HOME", "LANG", "LC_ALL", "LC_CTYPE", "TERM",
             "TMPDIR", "TEMP", "TMP", "PYTHONIOENCODING")

_probe_cache = {"ts": 0.0, "path": None}


def _base_env():
    # SECRET_ENV_CLEAN_V1: nikad ne nasljedjuj cijeli env; samo sigurni minimum
    out = {k: os.environ[k] for k in _BASE_ENV if k in os.environ}
    out.setdefault("PATH", os.defpath)
    return out


def _filter_env(env_allow):
    """Vrati cist env dict: sigurni minimum + dozvoljene kljuceve, tajne nikad."""
    out = _base_env()
    if not env_allow:
        return out
    for k, v in env_allow.items():
        ku = str(k).upper()
        if any(d in ku for d in DENY_ENV):
            continue
        out[str(k)] = str(v)
    return out


def probe(force=False):
    """Vrati {ok, gama, mode, path}; shutil.which("gama") keširan GAMA_WHICH_TTL s."""
    now = time.monotonic()
    if force or (now - _probe_cache["ts"]) > GAMA_WHICH_TTL:
        try:
            _probe_cache["path"] = shutil.which("gama")
        except Exception:
            _probe_cache["path"] = None
        _probe_cache["ts"] = now
    path = _probe_cache["path"]
    return {
        "ok": True,
        "gama": bool(path),
        "mode": "gama-sandbox" if path else "direct",
        "path": path,
    }


def _truncate(text):
    if text and len(text) > MAX_OUTPUT_CHARS:
        return text[:MAX_OUTPUT_CHARS], True
    return text, False


def _decode(data):
    if isinstance(data, bytes):
        return data.decode("utf-8", "replace")
    return data or ""


def _read_bounded(stream, cap):
    """Cita stream do EOF; u memoriji drzi najvise cap znakova (bajtova)."""
    parts = []
    total = 0
    truncated = False
    while True:
        chunk = stream.read(_READ_CHUNK)
        if not chunk:
            break
        room = cap - total
        if room > 0:
            take = chunk[:room]
            parts.append(take)
            total += len(take)
        if len(chunk) > max(room, 0):
            truncated = True
    return b"".join(parts), truncated


def _kill_group(proc):
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except Exception:
        with contextlib.suppress(Exception):
            proc.kill()


def _run_bounded(argv, workdir, env, timeout, cap=MAX_OUTPUT_CHARS):
    """Pokreni argv sa bounded izlazom i kill cijele process grupe na timeout."""
    try:
        proc = subprocess.Popen(
            argv,
            cwd=workdir,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
    except FileNotFoundError as e:
        return {"rc": -1, "out": "", "err": "izvrsna datoteka nije pronadjena: %s" % e,
                "truncated": False, "timed_out": False}
    except OSError as e:
        return {"rc": -1, "out": "", "err": "proces se ne moze pokrenuti: %s" % e,
                "truncated": False, "timed_out": False}

    box = {}

    def _reader(name, stream):
        try:
            box[name] = _read_bounded(stream, cap)
        except Exception:
            box[name] = (b"", False)

    t_out = threading.Thread(target=_reader, args=("out", proc.stdout), daemon=True)
    t_err = threading.Thread(target=_reader, args=("err", proc.stderr), daemon=True)
    t_out.start()
    t_err.start()

    timed_out = False
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill_group(proc)
        with contextlib.suppress(subprocess.TimeoutExpired):
            proc.wait(timeout=5)

    for t, stream in ((t_out, proc.stdout), (t_err, proc.stderr)):
        t.join(5)
        if t.is_alive():
            with contextlib.suppress(Exception):
                stream.close()
            t.join(1)

    out_b, tr_out = box.get("out", (b"", False))
    err_b, tr_err = box.get("err", (b"", False))
    out = _decode(out_b)
    err = _decode(err_b)
    if timed_out:
        err = "timeout after %ss" % timeout
        rc = -1
    else:
        rc = proc.returncode if proc.returncode is not None else -1
    return {"rc": rc, "out": out, "err": err,
            "truncated": bool(tr_out or tr_err), "timed_out": timed_out}


def wrap(cmd, workdir=None, timeout=60, mode="auto", env_allow=None):
    """Pokreni cmd kroz gama sandbox (offline/net) ili direct.

    Vraca dict: {ok, rc, out, err, wrapped, truncated}.
    """
    result = {"ok": False, "rc": -1, "out": "", "err": "",
              "wrapped": "direct", "truncated": False}
    mode = mode or "auto"
    warnings = []

    if mode not in MODES:
        result["err"] = "invalid mode: %s" % mode
        return result

    if not isinstance(cmd, str) or not cmd.strip():
        result["err"] = "prazna komanda (cmd je None ili prazan string)"
        return result

    if workdir is not None and (not isinstance(workdir, str) or not os.path.isdir(workdir)):
        result["err"] = "workdir ne postoji: %r" % (workdir,)
        return result

    if timeout is not None:
        try:
            timeout = float(timeout)
        except (TypeError, ValueError):
            result["err"] = "nevalidan timeout: %r" % (timeout,)
            return result
        if timeout <= 0:
            result["err"] = "nevalidan timeout: %r (mora biti > 0)" % (timeout,)
            return result

    env = _filter_env(env_allow)

    if mode == "direct":
        r = _run_bounded(["bash", "-c", cmd], workdir, env, timeout)
        result.update(ok=(r["rc"] == 0 and not r["timed_out"]), rc=r["rc"],
                      out=r["out"], err=r["err"], wrapped="direct",
                      truncated=r["truncated"])
        return result

    use_sandbox = True
    if shutil.which("gama") is None:
        if mode == "auto":
            use_sandbox = False
            warnings.append("WARNING: gama binarka ne postoji -> fallback na direct (neizolovano)")
        else:
            result["err"] = "gama binarka ne postoji, sandbox nije moguc (mode=%s)" % mode
            return result

    if use_sandbox:
        profile = "offline" if mode in ("auto", "offline") else "net"
        argv = ["gama", "sandbox", profile, "--", "bash", "-c", cmd]
        result["wrapped"] = "gama-sandbox"
        try:
            p = subprocess.run(
                argv,
                cwd=workdir,
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            out = p.stdout or ""
            if warnings:
                out = "\n".join(warnings) + ("\n" + out if out else "")
            out, tr_out = _truncate(out)
            err, tr_err = _truncate(p.stderr or "")
            result.update(ok=(p.returncode == 0), rc=p.returncode,
                          out=out, err=err, wrapped="gama-sandbox",
                          truncated=bool(tr_out or tr_err))
        except subprocess.TimeoutExpired:
            result["err"] = "timeout after %ss" % timeout
        except Exception as e:
            result["err"] = str(e)
        return result

    r = _run_bounded(["bash", "-c", cmd], workdir, env, timeout)
    out = r["out"]
    if warnings:
        out = "\n".join(warnings) + ("\n" + out if out else "")
    result.update(ok=(r["rc"] == 0 and not r["timed_out"]), rc=r["rc"],
                  out=out, err=r["err"], wrapped="direct",
                  truncated=r["truncated"])
    return result
