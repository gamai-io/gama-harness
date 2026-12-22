"""CODE_LOOP_V1 - deterministicka dijagnostika -> auto-fix petlja za Python.

Bez LLM poziva. Bez shell=True. Svaki subprocess ima timeout.

Javni API:
    diagnose(path)            -> {"ok", "errors":[{file,line,code,msg}], "tools":[...]}
    autofix(path, timeout=30) -> {"ok", "changed", "output"}
    loop(path, iters=2)       -> {"ok", "iterations":[...], "final_errors":[...]}
    check(paths, ruff_only=False, timeout_per_file=15)
                              -> batch dijagnostika fajla/direktorija (rekurzivno)

CLI:
    python3 gama_codeloop.py check <path> [--ruff-only] --json

Sigurnost: path mora biti .py i realpath pod /tmp, /opt/gama-harness/gama_repos ili
/opt/gama-harness; inace se podize PermissionError (status 403).
"""
from __future__ import annotations

import contextlib
import hashlib
import os
import py_compile
import re
import shutil
import subprocess
import tempfile
import time
from typing import Any

__all__ = ["VERSION", "PathForbidden", "autofix", "check", "diagnose", "loop"]

VERSION = "CODE_LOOP_V1"
ALLOWED_ROOTS = ("/tmp", "/opt/gama-harness/gama_repos", "/opt/gama-harness")
_LSP_ENV = "GAMA_CODELOOP_LSP"
_SKIP_DIRS = frozenset({"__pycache__", ".git", ".venv", "venv", "node_modules"})
_MAX_CHECK_FILES = 200

# ruff check --output-format concise:  /path/f.py:12:5: F401: 'os' imported but unused
_RUFF_LINE = re.compile(
    r"^(?P<file>.+?):(?P<line>\d+):(?P<col>\d+):\s*"
    r"(?P<code>[A-Za-z][\w-]*)(?:\s*\[\*\])?\s*:?\s*(?P<msg>.+?)\s*$"
)


class PathForbidden(PermissionError):
    """Putanja nije dozvoljena (status 403)."""

    status = 403


def _guard(path: str) -> str:
    """Vrati realpath ako je dozvoljen; inace PathForbidden (403) / FileNotFoundError."""
    real = os.path.realpath(os.path.abspath(str(path)))
    if not real.lower().endswith(".py"):
        raise PathForbidden(f"dozvoljeni su samo .py fajlovi: {path}")
    allowed = False
    for root in ALLOWED_ROOTS:
        root_real = os.path.realpath(root)
        try:
            if os.path.commonpath([real, root_real]) == root_real:
                allowed = True
                break
        except ValueError:
            continue
    if not allowed:
        raise PathForbidden(
            f"putanja {real} nije pod dozvoljenim root-ovima: {', '.join(ALLOWED_ROOTS)}"
        )
    if not os.path.isfile(real):
        raise FileNotFoundError(real)
    return real


def _which(name: str) -> str | None:
    return shutil.which(name)


def _run(cmd: list[str], timeout: float) -> tuple[int, str]:
    """Pokreni bez shell=True, sa timeoutom. Vrati (rc, stdout+stderr)."""
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            shell=False,
            check=False,
        )
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")
    except subprocess.TimeoutExpired:
        return 124, f"timeout poslije {timeout}s: {' '.join(cmd)}"
    except OSError as exc:
        return 127, f"izvrsavanje nije uspjelo: {exc}"


def _py_compile_errors(path: str) -> list[dict[str, Any]]:
    """py_compile UVIJEK; vrati strukturirane greske (bez zagadivanja __pycache__)."""
    fd, tmp = tempfile.mkstemp(suffix=".pyc")
    os.close(fd)
    try:
        py_compile.compile(path, cfile=tmp, doraise=True)
        return []
    except py_compile.PyCompileError as exc:
        raw = getattr(exc, "msg", None) or str(exc)
        lineno = int(getattr(exc, "lineno", 0) or 0)
        if not lineno:
            found = re.search(r"\bline (\d+)", raw)
            if found:
                lineno = int(found.group(1))
        clean = raw
        found = re.search(r"(SyntaxError|IndentationError|TabError):\s*(.+)", raw)
        if found:
            clean = found.group(2).strip()
        return [{
            "file": path,
            "line": lineno,
            "code": "syntax",
            "msg": clean.strip(),
        }]
    except (SyntaxError, ValueError) as exc:
        return [{
            "file": path,
            "line": int(getattr(exc, "lineno", 0) or 0),
            "code": "syntax",
            "msg": str(exc).strip(),
        }]
    finally:
        with contextlib.suppress(OSError):
            os.unlink(tmp)


def _ruff_errors(path: str, timeout: float) -> list[dict[str, Any]]:
    ruff = _which("ruff")
    if not ruff:
        return []
    _rc, out = _run(
        [ruff, "check", "--output-format", "concise", "--no-cache", path],
        timeout,
    )
    errors: list[dict[str, Any]] = []
    for line in out.splitlines():
        match = _RUFF_LINE.match(line.strip())
        if not match:
            continue
        errors.append({
            "file": path,
            "line": int(match.group("line")),
            "code": match.group("code"),
            "msg": match.group("msg"),
        })
    return errors


def _lsp_errors(path: str, timeout: float) -> list[dict[str, Any]] | None:
    """Defanzivno: gama_lsp_manager / lsp_diagnostics ako postoje.

    Vrati None kad alat nije dostupan (da se ne lazno prijavi u tools).
    """
    if os.environ.get(_LSP_ENV, "1") == "0":
        return None
    mod = None
    try:
        import gama_lsp_manager as mod  # type: ignore
    except Exception:
        mod = None
    if mod is None:
        try:
            import lsp_diagnostics as mod  # type: ignore
        except Exception:
            return None
    fn = getattr(mod, "diagnostics", None)
    if not callable(fn):
        return None
    try:
        res = fn(path, timeout=min(float(timeout), 8.0))
    except Exception:
        return None
    if not isinstance(res, dict) or not res.get("ok"):
        return None
    out: list[dict[str, Any]] = []
    for diag in res.get("diagnostics") or []:
        if not isinstance(diag, dict):
            continue
        sev = str(diag.get("severity", "")).lower()
        if sev and sev not in ("error", "warning"):
            continue
        out.append({
            "file": path,
            "line": int(diag.get("line", 0) or 0),
            "code": str(diag.get("code") or "lsp"),
            "msg": str(diag.get("message") or "").strip(),
        })
    return out


def _dedupe(errors: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen = set()
    out: list[dict[str, Any]] = []
    for err in errors:
        key = (err.get("file"), err.get("line"), err.get("code"), err.get("msg"))
        if key in seen:
            continue
        seen.add(key)
        out.append(err)
    return out


def diagnose(path: str, timeout: float = 15.0) -> dict[str, Any]:
    """Dijagnostika: py_compile UVIJEK + ruff (ako postoji) + LSP (ako postoji)."""
    real = _guard(path)
    errors: list[dict[str, Any]] = []
    tools: list[str] = []

    errors.extend(_py_compile_errors(real))
    tools.append("py_compile")

    if _which("ruff"):
        errors.extend(_ruff_errors(real, timeout))
        tools.append("ruff")

    lsp = _lsp_errors(real, timeout)
    if lsp is not None:
        errors.extend(lsp)
        tools.append("lsp")

    errors = _dedupe(errors)
    errors.sort(key=lambda e: (e.get("line") or 0, e.get("code") or ""))
    return {"ok": len(errors) == 0, "errors": errors, "tools": tools}


def _expand_paths(paths: Any) -> list[str]:
    """Normalizuj ulaz (str | PathLike | lista) i rekurzivno skupi *.py (max 200)."""
    if isinstance(paths, (str, bytes, os.PathLike)):
        items: list[Any] = [paths]
    elif isinstance(paths, (list, tuple, set)):
        items = list(paths)
    elif paths is None:
        items = []
    else:
        items = [paths]

    out: list[str] = []
    seen: set[str] = set()
    for item in items:
        try:
            raw = os.fspath(item)
        except TypeError:
            continue
        real = os.path.realpath(os.path.abspath(str(raw)))
        if os.path.isdir(real):
            for base, dirs, files in os.walk(real):
                dirs[:] = sorted(d for d in dirs if d not in _SKIP_DIRS)
                for name in sorted(files):
                    if not name.lower().endswith(".py"):
                        continue
                    candidate = os.path.join(base, name)
                    if candidate in seen:
                        continue
                    seen.add(candidate)
                    out.append(candidate)
                    if len(out) >= _MAX_CHECK_FILES:
                        return out
        else:
            if real in seen:
                continue
            seen.add(real)
            out.append(real)
            if len(out) >= _MAX_CHECK_FILES:
                return out
    return out


def _check_one(path: str, ruff_only: bool, timeout: float) -> list[dict[str, Any]]:
    """Dijagnostika jednog fajla; greske umjesto izuzetka (fail-open po fajlu)."""
    try:
        real = _guard(path)
    except FileNotFoundError:
        return [{
            "file": path,
            "line": 0,
            "code": "not-found",
            "msg": "fajl ne postoji",
        }]
    except PathForbidden as exc:
        return [{
            "file": path,
            "line": 0,
            "code": "forbidden",
            "msg": str(exc)[:240],
        }]
    try:
        found: list[dict[str, Any]] = []
        if not ruff_only:
            found.extend(_py_compile_errors(real))
        if _which("ruff"):
            found.extend(_ruff_errors(real, timeout))
        return _dedupe(found)
    except Exception as exc:
        return [{
            "file": real,
            "line": 0,
            "code": "internal",
            "msg": str(exc)[:240],
        }]


def check(paths: Any, ruff_only: bool = False, timeout_per_file: float = 15) -> dict[str, Any]:
    """Batch dijagnostika: py_compile (osim ruff_only) + ruff po fajlu, agregirano.

    `paths` moze biti jedan fajl/direktorij ili lista; direktorij se cita
    rekurzivno (*.py, bez __pycache__/.git/.venv, max 200 fajlova).
    Fajl koji ne postoji ili padne dobija error zapis - petlja se nastavlja.
    """
    started = time.perf_counter()
    files = _expand_paths(paths)
    errors: list[dict[str, Any]] = []
    for path in files:
        errors.extend(_check_one(path, bool(ruff_only), float(timeout_per_file)))

    errors = _dedupe(errors)
    errors.sort(key=lambda e: (
        str(e.get("file") or ""),
        int(e.get("line") or 0),
        str(e.get("code") or ""),
    ))
    by_code: dict[str, int] = {}
    for err in errors:
        code = str(err.get("code") or "unknown")
        by_code[code] = by_code.get(code, 0) + 1
    elapsed_ms = round((time.perf_counter() - started) * 1000)
    return {
        "ok": len(errors) == 0,
        "files": len(files),
        "errors": errors,
        "errors_count": len(errors),
        "by_code": by_code,
        "duration_ms": elapsed_ms,
    }


def _sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def autofix(path: str, timeout: float = 30) -> dict[str, Any]:
    """ruff check --fix + ruff format (ili black). Ne dira fajl ako nema alata."""
    real = _guard(path)
    before = _sha256(real)

    have_ruff = bool(_which("ruff"))
    have_black = bool(_which("black"))
    if not have_ruff and not have_black:
        return {
            "ok": False,
            "changed": False,
            "output": "",
            "reason": "nema ruff ni black",
        }

    commands: list[list[str]] = []
    if have_ruff:
        ruff = _which("ruff")
        commands.append([ruff, "check", "--fix", "--no-cache", real])
        commands.append([ruff, "format", "--no-cache", real])
    else:
        commands.append([_which("black"), "--quiet", real])

    ok = True
    outputs: list[str] = []
    for cmd in commands:
        rc, out = _run(cmd, timeout)
        outputs.append(out.strip())
        if len(cmd) > 2 and cmd[1] == "check" and cmd[2] == "--fix":
            # ruff check --fix: rc 0 = sve popravljeno, rc 1 = ostalo nepopravljivo
            if rc not in (0, 1):
                ok = False
        elif rc != 0:
            ok = False

    changed = _sha256(real) != before
    text = "\n".join(part for part in outputs if part)
    return {"ok": ok, "changed": changed, "output": text[:4000]}


def loop(path: str, iters: int = 2) -> dict[str, Any]:
    """diagnose -> autofix -> diagnose; najvise `iters` iteracija, stani na 0 gresaka."""
    real = _guard(path)
    iters = max(1, int(iters))
    current = diagnose(real)
    iterations: list[dict[str, Any]] = []

    for index in range(1, iters + 1):
        if current["ok"]:
            break
        before_n = len(current["errors"])
        fix = autofix(real)
        current = diagnose(real)
        after_n = len(current["errors"])
        iterations.append({
            "iter": index,
            "errors_before": before_n,
            "errors_after": after_n,
            "changed": bool(fix.get("changed")),
            "autofix_ok": bool(fix.get("ok")),
        })
        if current["ok"]:
            break
        if not fix.get("changed") and after_n >= before_n:
            break

    return {
        "ok": bool(current["ok"]),
        "iterations": iterations,
        "final_errors": current["errors"],
    }


def main(argv: list[str] | None = None) -> int:
    """CLI: check <path...> [--ruff-only] [--json]."""
    import argparse
    import json

    parser = argparse.ArgumentParser(prog="gama_codeloop.py")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_check = sub.add_parser("check", help="batch dijagnostika fajla/direktorija")
    p_check.add_argument("path", nargs="+")
    p_check.add_argument("--ruff-only", action="store_true", dest="ruff_only")
    p_check.add_argument("--timeout", type=float, default=15.0)
    p_check.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    result = check(args.path, ruff_only=args.ruff_only, timeout_per_file=args.timeout)
    if args.json:
        print(json.dumps(result, ensure_ascii=False))
    else:
        status = "OK" if result["ok"] else "GRESKE"
        print(f"{status}: {result['files']} fajlova, "
              f"{result['errors_count']} gresaka, {result['duration_ms']} ms")
        for err in result["errors"]:
            print(f"  {err['file']}:{err['line']}: {err['code']}: {err['msg']}")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
