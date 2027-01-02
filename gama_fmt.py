#!/usr/bin/env python3
"""GAMA format & lint helper (for fs_write / fs_edit wiring).

Rules:
  - never throws an exception; every error is returned as {ok: False, ...}
  - 10s timeout per call
  - if formatter is not installed -> skip (ok True, formatter "none")
  - does not modify files except when the formatter does (format --write)

CLI:
  python3 gama_fmt.py format <path>
  python3 gama_fmt.py lint   <path>
  python3 gama_fmt.py check-tools
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

TIMEOUT = 10
MAX_BYTES = 8 * 1024 * 1024

PY_EXT = {".py", ".pyi"}
JS_EXT = {
    ".js",
    ".mjs",
    ".cjs",
    ".ts",
    ".mts",
    ".cts",
    ".jsx",
    ".tsx",
    ".json",
    ".jsonc",
    ".css",
    ".scss",
    ".less",
    ".md",
    ".mdx",
    ".yaml",
    ".yml",
    ".html",
}
GO_EXT = {".go"}
SH_EXT = {".sh", ".bash"}
RS_EXT = {".rs"}
C_EXT = {".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp"}

_cache: dict[str, str | None] = {}


# ---------------------------------------------------------------- helpers
def _which(name: str) -> str | None:
    key = "w:" + name
    if key not in _cache:
        _cache[key] = shutil.which(name)
    return _cache[key]


def _module_cmd(mod: str, *args: str) -> list[str] | None:
    """Return the command for the python module (ruff/black) if available."""
    key = "m:" + mod
    if key not in _cache:
        exe = shutil.which(mod)
        if exe:
            _cache[key] = exe
        else:
            try:
                r = subprocess.run(
                    [sys.executable, "-m", mod, "--version"],
                    capture_output=True,
                    text=True,
                    timeout=TIMEOUT,
                )
                _cache[key] = sys.executable if r.returncode == 0 else None
            except Exception:
                _cache[key] = None
    exe = _cache[key]
    if not exe:
        return None
    if exe == sys.executable:
        return [sys.executable, "-m", mod, *args]
    return [exe, *args]


def _run(cmd: list[str], cwd: str | None = None, timeout: float = TIMEOUT):
    """(rc, stdout, stderr, timed_out) - nikad ne baca."""
    try:
        r = subprocess.run(
            cmd,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
            errors="replace",
        )
        return r.returncode, r.stdout or "", r.stderr or "", False
    except subprocess.TimeoutExpired:
        return 124, "", f"timeout posle {timeout}s", True
    except FileNotFoundError as e:
        return 127, "", f"nije instaliran: {e}", False
    except Exception as e:  # noqa: BLE001
        return 1, "", f"{type(e).__name__}: {e}", False


def _sha(path: Path) -> str | None:
    try:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return None


def _tail(text: str, n: int = 400) -> str:
    text = (text or "").strip()
    return text[-n:]


def _check_path(path: str) -> tuple[Path | None, str | None]:
    try:
        p = Path(os.path.expanduser(path)).resolve()
    except Exception as e:  # noqa: BLE001
        return None, f"nevalidna putanja: {e}"
    if not p.exists():
        return None, f"ne postoji: {p}"
    if not p.is_file():
        return None, f"nije fajl: {p}"
    try:
        if p.stat().st_size > MAX_BYTES:
            return None, f"prevelik ({p.stat().st_size} B > {MAX_BYTES} B)"
    except Exception as e:  # noqa: BLE001
        return None, f"stat greska: {e}"
    return p, None


def _tool_ruff() -> list[str] | None:
    return _module_cmd("ruff", "format")


def _tool_black() -> list[str] | None:
    return _module_cmd("black")


def _tool_prettier() -> list[str] | None:
    exe = _which("prettier")
    return [exe] if exe else None


def _tool_biome() -> list[str] | None:
    exe = _which("biome")
    return [exe] if exe else None


def _tool_gofmt() -> list[str] | None:
    exe = _which("gofmt")
    return [exe] if exe else None


def _tool_shfmt() -> list[str] | None:
    exe = _which("shfmt")
    return [exe] if exe else None


def _tool_rustfmt() -> list[str] | None:
    exe = _which("rustfmt")
    return [exe] if exe else None


def _tool_clang_format() -> list[str] | None:
    exe = _which("clang-format")
    return [exe] if exe else None


# ---------------------------------------------------------------- project autodetect
_ROOT_MARKERS = (".git", "pyproject.toml", "package.json", "Cargo.toml", "go.mod")
_IGNORED_PARTS = {"node_modules", "vendor", "dist", "build", ".venv"}
_PRETTIER_FILES = (
    ".prettierrc",
    ".prettierrc.json",
    ".prettierrc.js",
    ".prettierrc.cjs",
    ".prettierrc.mjs",
    ".prettierrc.yml",
    ".prettierrc.yaml",
    ".prettierrc.toml",
    ".prettierrc.json5",
    "prettier.config.js",
    "prettier.config.cjs",
    "prettier.config.mjs",
    "prettier.config.ts",
)


def _autodetect_on() -> bool:
    v = str(os.environ.get("GAMA_FMT_AUTODETECT", "1")).strip().lower()
    return v not in ("0", "false", "off", "no")


def _in_ignored_dir(p: Path) -> bool:
    try:
        return any(part in _IGNORED_PARTS for part in p.parts)
    except Exception:
        return False


def _config_dirs(p: Path) -> list[Path]:
    """Walk up from file dir, stopping at the first project-root marker."""
    dirs: list[Path] = []
    try:
        cur = p.parent
        for _ in range(64):
            dirs.append(cur)
            if any((cur / m).exists() for m in _ROOT_MARKERS):
                break
            if cur.parent == cur:
                break
            cur = cur.parent
    except Exception:
        pass
    return dirs


def _read_small(path: Path, limit: int = 262144) -> str:
    try:
        if path.stat().st_size > limit:
            return ""
        return path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return ""


def _detect_python_cfg(p: Path) -> dict:
    cfg = {"ruff": False, "black": False, "project": False}
    for d in _config_dirs(p):
        try:
            if (d / "ruff.toml").is_file() or (d / ".ruff.toml").is_file():
                cfg["ruff"] = True
            pp = d / "pyproject.toml"
            if pp.is_file():
                cfg["project"] = True
                txt = _read_small(pp)
                parsed = False
                try:
                    import tomllib as _tl

                    data = _tl.loads(txt)
                    tool = data.get("tool") if isinstance(data, dict) else None
                    if isinstance(tool, dict):
                        if "ruff" in tool:
                            cfg["ruff"] = True
                        if "black" in tool:
                            cfg["black"] = True
                    parsed = True
                except Exception:
                    parsed = False
                if not parsed:
                    import re as _re_cfg

                    if _re_cfg.search(r"(?m)^\s*\[tool\.ruff(?:\.|\])", txt):
                        cfg["ruff"] = True
                    if _re_cfg.search(r"(?m)^\s*\[tool\.black(?:\.|\])", txt):
                        cfg["black"] = True
        except Exception:
            continue
    return cfg


def _detect_js_cfg(p: Path) -> dict:
    cfg = {"prettier": False, "biome": False}
    for d in _config_dirs(p):
        try:
            if (d / "biome.json").is_file() or (d / "biome.jsonc").is_file():
                cfg["biome"] = True
            for name in _PRETTIER_FILES:
                if (d / name).is_file():
                    cfg["prettier"] = True
                    break
            try:
                for fp in d.glob(".prettierrc*"):
                    if fp.is_file():
                        cfg["prettier"] = True
                        break
            except Exception:
                pass
            pkg = d / "package.json"
            if pkg.is_file():
                txt = _read_small(pkg)
                try:
                    obj = json.loads(txt or "{}")
                    if isinstance(obj, dict) and "prettier" in obj:
                        cfg["prettier"] = True
                except Exception:
                    if '"prettier"' in txt:
                        cfg["prettier"] = True
        except Exception:
            continue
    return cfg


# ---------------------------------------------------------------- format
def format_file(path: str) -> dict:
    """Format the file. Returns {ok, formatter, changed, ms, ...}."""
    t0 = time.time()
    out = {
        "ok": False,
        "formatter": "none",
        "changed": False,
        "ms": 0,
        "path": str(path),
    }

    p, err = _check_path(path)
    if err:
        out.update(ok=False, error=err, ms=int((time.time() - t0) * 1000))
        return out
    if _in_ignored_dir(p):
        out.update(
            ok=True,
            formatter="none",
            changed=False,
            skipped=True,
            reason=f"ignored dir ({p.parent.name})",
            ms=int((time.time() - t0) * 1000),
        )
        return out

    ext = p.suffix.lower()
    cwd = str(p.parent)
    target = str(p)
    before = _sha(p)

    cmd: list[str] | None = None
    formatter = "none"
    auto = _autodetect_on()

    try:
        if ext in PY_EXT:
            py_order = ["ruff", "black"]
            if auto:
                pcfg = _detect_python_cfg(p)
                if pcfg["ruff"]:
                    py_order = ["ruff", "black"]
                elif pcfg["black"] or pcfg["project"]:
                    py_order = ["black", "ruff"]
            for _name in py_order:
                c = _tool_ruff() if _name == "ruff" else _tool_black()
                if c:
                    cmd, formatter = [*c, target], _name
                    break
        elif ext in JS_EXT:
            js_order = ["biome", "prettier"]
            if auto:
                jcfg = _detect_js_cfg(p)
                if jcfg["prettier"]:
                    js_order = ["prettier", "biome"]
                elif jcfg["biome"]:
                    js_order = ["biome", "prettier"]
            for _name in js_order:
                c = _tool_prettier() if _name == "prettier" else _tool_biome()
                if not c:
                    continue
                if _name == "prettier":
                    cmd, formatter = [*c, "--write", target], "prettier"
                else:
                    cmd, formatter = [*c, "format", "--write", target], "biome"
                break
        elif ext in GO_EXT:
            c = _tool_gofmt()
            if c:
                cmd, formatter = [*c, "-w", target], "gofmt"
        elif ext in SH_EXT:
            c = _tool_shfmt()
            if c:
                cmd, formatter = [*c, "-w", target], "shfmt"
        elif ext in RS_EXT:
            c = _tool_rustfmt()
            if c:
                cmd, formatter = [*c, target], "rustfmt"
        elif ext in C_EXT:
            c = _tool_clang_format()
            if c:
                cmd, formatter = [*c, "-i", target], "clang-format"
    except Exception as e:  # noqa: BLE001
        out.update(
            error=f"detekcija alata: {type(e).__name__}: {e}",
            ms=int((time.time() - t0) * 1000),
        )
        return out

    if cmd is None:
        out.update(
            ok=True,
            formatter="none",
            changed=False,
            skipped=True,
            reason=f"nema dostupnog formatera za '{ext or '?'}'",
            ms=int((time.time() - t0) * 1000),
        )
        return out

    rc, so, se, timed = _run(cmd, cwd=cwd)
    after = _sha(p)
    changed = bool(before and after and before != after)

    out.update(
        ok=(rc == 0),
        formatter=formatter,
        changed=changed,
        ms=int((time.time() - t0) * 1000),
        rc=rc,
    )
    if rc != 0:
        out["error"] = "timeout" if timed else _tail(se or so)
    return out


# ---------------------------------------------------------------- lint
def _lint_python(p: Path) -> list[dict]:
    c = _module_cmd("ruff", "check")
    if c:
        sel = os.environ.get("GAMA_FMT_RUFF_SELECT", "").strip()
        extra = ["--select", sel] if sel else []
        rc, so, se, timed = _run(
            [*c, "--output-format", "json", "--no-cache", *extra, str(p)],
            cwd=str(p.parent),
        )
        if timed:
            return [{"line": 0, "code": "TIMEOUT", "message": se}]
        try:
            data = json.loads(so or "[]")
        except Exception:
            data = None
        if isinstance(data, list):
            issues = []
            for it in data:
                loc = it.get("location") or {}
                issues.append(
                    {
                        "line": int(loc.get("row") or 0),
                        "col": int(loc.get("column") or 0),
                        "code": it.get("code") or "ruff",
                        "message": it.get("message") or "",
                    }
                )
            return issues
        if rc not in (0, 1):
            return [{"line": 0, "code": "RUFF_ERROR", "message": _tail(se or so)}]

    # fallback: py_compile
    rc, so, se, timed = _run(
        [sys.executable, "-m", "py_compile", str(p)], cwd=str(p.parent)
    )
    if timed:
        return [{"line": 0, "code": "TIMEOUT", "message": se}]
    if rc == 0:
        return []
    msg = _tail(se or so, 600)
    line = 0
    for tok in msg.replace(":", " ").split():
        if tok.isdigit():
            line = int(tok)
            break
    return [{"line": line, "code": "PY_COMPILE", "message": msg}]


def _lint_js(p: Path) -> list[dict]:
    c = _tool_biome()
    if c:
        rc, so, se, timed = _run(
            [*c, "check", "--reporter=json", str(p)], cwd=str(p.parent)
        )
        if timed:
            return [{"line": 0, "code": "TIMEOUT", "message": se}]
        try:
            data = json.loads(so or "{}")
        except Exception:
            data = None
        if isinstance(data, dict):
            issues = []
            for d in data.get("diagnostics") or []:
                loc = d.get("location") or {}
                span = loc.get("span") or [0, 0]
                start = span[0] if isinstance(span, list) and span else 0
                line = 1 + (loc.get("sourceCode") or "").count("\n", 0, start)
                issues.append(
                    {
                        "line": line,
                        "code": d.get("category") or "biome",
                        "message": d.get("message") or d.get("description") or "",
                    }
                )
            return issues
        if rc not in (0, 1):
            return [{"line": 0, "code": "BIOME_ERROR", "message": _tail(se or so)}]

    c = _tool_prettier()
    if c:
        rc, so, se, timed = _run([*c, "--check", str(p)], cwd=str(p.parent))
        if timed:
            return [{"line": 0, "code": "TIMEOUT", "message": se}]
        if rc == 0:
            return []
        if rc == 1:
            return [
                {
                    "line": 0,
                    "code": "PRETTIER_FORMAT",
                    "message": "nije formatiran (prettier --check)",
                }
            ]
        return [{"line": 0, "code": "PRETTIER_ERROR", "message": _tail(se or so)}]

    return []


def _lint_go(p: Path) -> list[dict]:
    c = _tool_gofmt()
    if not c:
        return []
    rc, so, se, timed = _run([*c, "-l", str(p)], cwd=str(p.parent))
    if timed:
        return [{"line": 0, "code": "TIMEOUT", "message": se}]
    if rc != 0:
        return [{"line": 0, "code": "GOFMT_ERROR", "message": _tail(se or so)}]
    if (so or "").strip():
        return [{"line": 0, "code": "GOFMT_FORMAT", "message": "nije formatiran"}]
    return []


def _lint_sh(p: Path) -> list[dict]:
    c = _tool_shfmt()
    if not c:
        return []
    rc, so, se, timed = _run([*c, "-d", str(p)], cwd=str(p.parent))
    if timed:
        return [{"line": 0, "code": "TIMEOUT", "message": se}]
    if rc != 0:
        return [{"line": 0, "code": "SHFMT_ERROR", "message": _tail(se or so)}]
    if (so or "").strip():
        return [{"line": 0, "code": "SHFMT_FORMAT", "message": "nije formatiran"}]
    return []


def lint_file(path: str) -> list[dict]:
    """Return a list of {line, code, message}. Empty list = clean."""
    p, err = _check_path(path)
    if err:
        return [{"line": 0, "code": "PATH", "message": err}]
    ext = p.suffix.lower()
    try:
        if ext in PY_EXT:
            return _lint_python(p)
        if ext in JS_EXT:
            return _lint_js(p)
        if ext in GO_EXT:
            return _lint_go(p)
        if ext in SH_EXT:
            return _lint_sh(p)
        return []
    except Exception as e:  # noqa: BLE001
        return [{"line": 0, "code": "INTERNAL", "message": f"{type(e).__name__}: {e}"}]


# ---------------------------------------------------------------- tools
def _version_of(cmd: list[str]) -> str:
    rc, so, se, _ = _run([*cmd, "--version"], timeout=5)
    txt = (so or se or "").strip().splitlines()
    return txt[0][:60] if txt else ("ok" if rc == 0 else "?")


def _ver(cmd: list[str] | None) -> dict:
    """{available, version}; cmd MUST include the version flag."""
    if not cmd:
        return {"available": False}
    rc, so, se, _ = _run(cmd, timeout=5)
    txt = (so or se or "").strip().splitlines()
    return {
        "available": True,
        "version": (txt[0][:80] if txt else ("ok" if rc == 0 else "?")),
    }


def _plus(cmd: list[str] | None, *extra: str) -> list[str] | None:
    return [*cmd, *extra] if cmd else None


def check_tools() -> dict:
    tools = {}
    tools["ruff"] = _ver(_module_cmd("ruff", "--version"))
    tools["black"] = _ver(_plus(_tool_black(), "--version"))
    tools["prettier"] = _ver(_plus(_tool_prettier(), "--version"))
    tools["biome"] = _ver(_plus(_tool_biome(), "--version"))
    tools["gofmt"] = _ver(_plus(_tool_gofmt(), "-h"))
    if tools["gofmt"].get("available"):
        tools["gofmt"]["version"] = "gofmt (go toolchain)"
    tools["shfmt"] = _ver(_plus(_tool_shfmt(), "--version"))
    tools["rustfmt"] = _ver(_plus(_tool_rustfmt(), "--version"))
    tools["clang-format"] = _ver(_plus(_tool_clang_format(), "--version"))
    tools["python3"] = {
        "available": True,
        "version": sys.version.split()[0],
        "py_compile": True,
    }
    return tools


# ---------------------------------------------------------------- CLI
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="GAMA format & lint")
    sub = ap.add_subparsers(dest="cmd", required=True)

    pf = sub.add_parser("format")
    pf.add_argument("path")

    pl = sub.add_parser("lint")
    pl.add_argument("path")

    sub.add_parser("check-tools")
    sub.add_parser("all")

    a = ap.parse_args(argv)

    if a.cmd == "check-tools":
        print(json.dumps(check_tools(), indent=2, ensure_ascii=False))
        return 0

    if a.cmd == "format":
        r = format_file(a.path)
        print(json.dumps(r, indent=2, ensure_ascii=False))
        return 0 if r.get("ok") else 2

    if a.cmd == "lint":
        t0 = time.time()
        issues = lint_file(a.path)
        print(
            json.dumps(
                {
                    "ok": not issues,
                    "count": len(issues),
                    "issues": issues,
                    "ms": int((time.time() - t0) * 1000),
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 0 if not issues else 2

    # all: format pa lint
    f = format_file(a.path)
    t0 = time.time()
    issues = lint_file(a.path)
    print(
        json.dumps(
            {
                "format": f,
                "lint": {
                    "ok": not issues,
                    "count": len(issues),
                    "issues": issues,
                    "ms": int((time.time() - t0) * 1000),
                },
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0 if f.get("ok") and not issues else 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
