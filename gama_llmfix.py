"""LLM_FIX_V1 - LLM-driven fix loop for Python files.

Uses gama_codeloop.diagnose (deterministic: py_compile + ruff + LSP)
for checking, and the LLM (via `llm_call` callable) for generating patches.

Public API:
    fix_file(path, errors, llm_call=None, max_iters=2)
        -> {ok, applied, before, after, iters, log:[...]}

Safety:
    - Does NOT send secrets in the prompt (only file content and diagnostics).
    - fail-closed: if any call returns something unexpected -> ok=False.
    - Patch is applied to a TEMP copy, and only if errors drop is an
      atomic write (tmp + os.replace) done to the original.
    - path must be .py and under ALLOWED_ROOTS (same guard as codeloop).
"""
from __future__ import annotations

import contextlib
import os
import re
import tempfile
from typing import Any

import gama_codeloop

__all__ = ["VERSION", "fix_file"]

VERSION = "LLM_FIX_V1"
MAX_PROMPT_CONTENT = 8000  # cap on file content in the prompt

# ---------------------------------------------------------------------------
# Secret guard — NIKAD ne slati tajne u prompt (fail-closed)
# ---------------------------------------------------------------------------
_SECRET_PATTERNS = (
    ("anthropic_key", re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}")),
    ("github_pat", re.compile(r"github_pat_[A-Za-z0-9_]{20,}")),
    ("github_token", re.compile(r"ghp_[A-Za-z0-9]{30,}")),
    ("aws_access_key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("slack_token", re.compile(r"xox[baprs]-[A-Za-z0-9\-]{10,}")),
    ("private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("password_assignment",
     re.compile(r"(?i)(password|passwd|secret|token)\s*[:=]\s*['\"][^'\"]{6,}")),
)


def _scan_secrets(text: str) -> list[str]:
    """Return the names of detected secret TYPES (never the values themselves)."""
    found: list[str] = []
    if not text:
        return found
    for name, rx in _SECRET_PATTERNS:
        if rx.search(text):
            found.append(name)
    return found


def _allow_secrets() -> bool:
    return os.environ.get("GAMA_LLMFIX_ALLOW_SECRETS", "").strip() == "1"


# ---------------------------------------------------------------------------
# Interni helperi
# ---------------------------------------------------------------------------

def _guard(path: str) -> str:
    """Same guard as gama_codeloop._guard (shared ALLOWED_ROOTS)."""
    return gama_codeloop._guard(path)


def _read(path: str) -> str:
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def _atomic_write(path: str, content: str) -> None:
    """Atomic write: tmp file in the same directory + os.replace."""
    dirname = os.path.dirname(path) or "."
    fd, tmp = tempfile.mkstemp(prefix=".llmfix_", suffix=".py", dir=dirname)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
        os.replace(tmp, path)
    except Exception:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def _build_prompt(path: str, content: str, errors: list[dict[str, Any]]) -> str:
    """Build the prompt: diagnostics + file content (cap 8000)."""
    err_lines = []
    for e in errors:
        line = e.get("line", 0)
        code = e.get("code", "?")
        msg = e.get("msg", "")
        err_lines.append(f"  line {line}: [{code}] {msg}")
    err_block = "\n".join(err_lines) if err_lines else "  (no errors)"

    capped = content[:MAX_PROMPT_CONTENT]
    if len(content) > MAX_PROMPT_CONTENT:
        capped += "\n... [TRUNCATED]"

    return (
        "You are fixing a Python file that has these errors:\n"
        f"{err_block}\n\n"
        "Current file content:\n"
        f"```\n{capped}\n```\n\n"
        "Reply with the COMPLETE fixed file in a single ```python code block. "
        "No explanations outside the block."
    )


# ---------------------------------------------------------------------------
# Ekstrakcija patcha iz LLM odgovora
# ---------------------------------------------------------------------------

_FENCE_RE = re.compile(
    r"```(?:python|py)?\s*\n(.*?)```",
    re.DOTALL | re.IGNORECASE,
)

_DIFF_HEADER_RE = re.compile(r"^diff --git ", re.MULTILINE)
_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+\d+(?:,\d+)? @@", re.MULTILINE)


def _extract_python_block(text: str) -> str | None:
    """Extract the content of the first ```python (or ```py) block. Return None if absent."""
    if not text or not isinstance(text, str):
        return None
    m = _FENCE_RE.search(text)
    if m:
        block = m.group(1)
        # Do NOT strip the trailing newline - it is part of the file content
        if block.strip():
            return block
    return None


_HEADER_PATH_RE = re.compile(r"^(?:---|\+\+\+)\s+(\S+)", re.MULTILINE)
_GIT_HEADER_RE = re.compile(r"^diff --git\s+(\S+)\s+(\S+)", re.MULTILINE)
_FENCE_LINE_RE = re.compile(r"^```\w*\s*$")


def _dominant_eol(text: str) -> str:
    """Return the dominant line ending in the text ('\\\\r\\\\n' or '\\\\n')."""
    crlf = text.count("\r\n")
    lf = text.count("\n") - crlf
    return "\r\n" if crlf > lf else "\n"


def _normalize_eol(text: str) -> str:
    """Normalize all line endings to '\\\\n' (no \\r)."""
    if not text:
        return text
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _diff_header_paths(diff_text: str) -> list[str]:
    """All paths from ---/+++ and 'diff --git' headers (excluding /dev/null)."""
    names: list[str] = []
    for m in _GIT_HEADER_RE.finditer(diff_text):
        names.extend([m.group(1), m.group(2)])
    for m in _HEADER_PATH_RE.finditer(diff_text):
        names.append(m.group(1))
    out: list[str] = []
    for name in names:
        name = name.split("\t", 1)[0].strip()
        if not name or name == "/dev/null":
            continue
        out.append(name)
    return out


def _slice_diff(diff_text: str) -> str:
    """Trim leading text/fence before the diff and fence lines inside it."""
    start = None
    for rx in (_GIT_HEADER_RE, _HEADER_PATH_RE):
        m = rx.search(diff_text)
        if m and (start is None or m.start() < start):
            start = m.start()
    text = diff_text[start:] if start is not None else diff_text
    lines = [ln for ln in text.splitlines() if not _FENCE_LINE_RE.match(ln.strip())]
    return "\n".join(lines) + "\n"


def _try_unified_diff(
    original: str, diff_text: str, target_path: str | None = None
) -> str | None:
    """Defensively: apply the unified diff to the original. Return None if it fails.

    We support only plain unified diff with ---/+++ headers and @@ hunks.
    Safety rules:
      - must have at least one @@ hunk and ---/+++ headers;
      - if target_path is given, all names in the headers must match
        its basename (prevent applying a diff for another file);
      - patch is applied without fuzz (-F0): context that doesn't exist -> reject;
      - CRLF is normalized before patching, then restored to the original EOL pattern.
    Anything suspicious -> None (fail-closed).
    """
    if not diff_text or not original:
        return None
    # must have at least one hunk
    if not _HUNK_RE.search(diff_text):
        return None
    # must have --- and +++ headers
    if not re.search(r"^---\s+\S+", diff_text, re.MULTILINE):
        return None
    if not re.search(r"^\+\+\+\s+\S+", diff_text, re.MULTILINE):
        return None
    if target_path:
        want = os.path.basename(target_path)
        for name in _diff_header_paths(diff_text):
            if os.path.basename(name) != want:
                return None

    diff_body = _slice_diff(diff_text)
    eol = _dominant_eol(original)
    original_norm = _normalize_eol(original)
    diff_norm = _normalize_eol(diff_body)

    try:
        import shutil
        import subprocess

        if not shutil.which("patch"):
            return None
        orig_path = None
        tmp_out = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", suffix=".orig", delete=False, encoding="utf-8",
                newline="",
            ) as fo:
                fo.write(original_norm)
                orig_path = fo.name
            fd, tmp_out = tempfile.mkstemp(suffix=".py")
            os.close(fd)
            # patch without fuzz; rejected hunks are not written to disk
            proc = subprocess.run(
                [
                    "patch",
                    "-F0",
                    "--batch",
                    "--no-backup-if-mismatch",
                    "--reject-file=-",
                    "-o",
                    tmp_out,
                    orig_path,
                ],
                input=diff_norm,
                capture_output=True,
                text=True,
                timeout=15,
                shell=False,
                check=False,
            )
            if proc.returncode != 0 or not os.path.isfile(tmp_out):
                return None
            with open(
                tmp_out, encoding="utf-8", errors="replace", newline=""
            ) as fh:
                patched = fh.read()
            if not patched:
                return None
            patched = _normalize_eol(patched)
            if eol == "\r\n":
                patched = patched.replace("\n", "\r\n")
            return patched
        finally:
            for p in (orig_path, tmp_out):
                if p:
                    with contextlib.suppress(OSError):
                        os.unlink(p)
    except Exception:
        return None


def _diff_header_present(text: str) -> bool:
    """Whether the text contains diff headers/hunks (even when malformed)."""
    return bool(
        _HUNK_RE.search(text)
        or _DIFF_HEADER_RE.search(text)
        or _HEADER_PATH_RE.search(text)
    )


def _compiles_python(code: str) -> bool:
    """True if the code passes py_compile (syntax only).

    Note: py_compile with cfile=os.devnull crashes on Python 3.12+
    (FileExistsError: /dev/null is not a regular file), so syntax is
    checked by compiling in memory (without writing .pyc).
    """
    if not code:
        return False
    try:
        compile(code, "<llmfix>", "exec")
        return True
    except Exception:
        return False


def _extract_patch(
    llm_response: Any, original: str, target_path: str | None = None
) -> str | None:
    """Extract the new file content from the LLM response.

    Priority:
      1) ```python block (full file replacement) -- only if it passes py_compile
      2) unified diff (if it contains @@ hunks, apply to the original)
      3) fallback: whole Python file without a fence (if it passes py_compile)

    Return None if nothing is valid (fail-closed).
    """
    if not isinstance(llm_response, str) or not llm_response.strip():
        return None

    block = _extract_python_block(llm_response)
    if block is not None and _compiles_python(block):
        return block

    if _diff_header_present(llm_response):
        return _try_unified_diff(original, llm_response, target_path)

    if block is not None:
        return None

    stripped = llm_response.strip()
    if (
        stripped
        and not stripped.startswith("```")
        and any(
            kw in stripped
            for kw in ("def ", "class ", "import ", "return ", "if ", "for ")
        )
        and _compiles_python(llm_response)
    ):
        return llm_response

    return None


# ---------------------------------------------------------------------------
# Glavna funkcija
# ---------------------------------------------------------------------------

def fix_file(
    path: str,
    errors: list[dict[str, Any]] | None,
    llm_call: Any = None,
    max_iters: int = 2,
) -> dict[str, Any]:
    """LLM-driven fix loop.

    Args:
        path: path to the .py file (must pass _guard).
        errors: list of errors from codeloop.diagnose (or None -> rerun diagnose).
        llm_call: callable(prompt) -> str; None means plan only (no changes).
        max_iters: max iterations (default 2).

    Returns:
        {ok, applied, before, after, iters, log:[...]}
    """
    # --- fail-closed inicijalizacija ---
    result: dict[str, Any] = {
        "ok": False,
        "applied": False,
        "before": 0,
        "after": 0,
        "iters": 0,
        "log": [],
    }

    try:
        real = _guard(path)
    except Exception as exc:
        result["log"].append({"stage": "guard", "error": str(exc)})
        return result

    try:
        if errors is None:
            diag = gama_codeloop.diagnose(real)
            errors = diag.get("errors") or []
        before_n = len(errors)
    except Exception as exc:
        result["log"].append({"stage": "diagnose_before", "error": str(exc)})
        return result

    result["before"] = before_n

    if before_n == 0:
        result["ok"] = True
        result["after"] = 0
        result["log"].append({"stage": "noop", "msg": "nema gresaka"})
        return result

    if llm_call is None or not callable(llm_call):
        result["log"].append({
            "stage": "plan",
            "msg": "llm_call=None -> samo plan, fajl nepromijenjen",
            "errors_before": before_n,
        })
        return result

    try:
        current_content = _read(real)
    except Exception as exc:
        result["log"].append({"stage": "read", "error": str(exc)})
        return result

    if not _allow_secrets():
        secret_kinds = _scan_secrets(current_content)
        if secret_kinds:
            result["err"] = "SECRET_IN_FILE: " + ", ".join(sorted(secret_kinds))
            result["log"].append({
                "stage": "secret_scan",
                "found": sorted(secret_kinds),
                "blocked": True,
            })
            return result

    max_iters = max(1, int(max_iters))
    applied = False
    current_errors = list(errors)
    current_content = current_content

    for i in range(1, max_iters + 1):
        result["iters"] = i

        # sastavi prompt
        try:
            prompt = _build_prompt(real, current_content, current_errors)
        except Exception as exc:
            result["log"].append({"stage": "build_prompt", "iter": i, "error": str(exc)})
            return result  # fail-closed

        # pozovi LLM
        try:
            llm_response = llm_call(prompt)
        except Exception as exc:
            result["log"].append({"stage": "llm_call", "iter": i, "error": str(exc)})
            return result  # fail-closed

        # izvuci patch
        try:
            new_content = _extract_patch(llm_response, current_content, real)
        except Exception as exc:
            result["log"].append({"stage": "extract_patch", "iter": i, "error": str(exc)})
            return result  # fail-closed

        if new_content is None:
            result["log"].append({
                "stage": "extract_patch",
                "iter": i,
                "msg": "nije izvlacen validan patch (python blok ni unified diff)",
            })
            break

        # primijeni na TEMP kopiju
        tmp_path = None
        try:
            fd, tmp_path = tempfile.mkstemp(prefix=".llmfix_try_", suffix=".py")
            os.close(fd)
            with open(tmp_path, "w", encoding="utf-8") as fh:
                fh.write(new_content)

            # dijagnostika na kopiji
            tmp_diag = gama_codeloop.diagnose(tmp_path)
            tmp_errors = tmp_diag.get("errors") or []
            tmp_n = len(tmp_errors)
        except Exception as exc:
            result["log"].append({"stage": "diagnose_tmp", "iter": i, "error": str(exc)})
            if tmp_path:
                with contextlib.suppress(OSError):
                    os.unlink(tmp_path)
            return result  # fail-closed
        finally:
            pass

        before_iter = len(current_errors)

        result["log"].append({
            "stage": "iter",
            "iter": i,
            "errors_before": before_iter,
            "errors_after_tmp": tmp_n,
            "patched": new_content != current_content,
        })

        # da li errors padaju?
        if tmp_n < before_iter:
            # PRIHVATI: atomicki write na original
            try:
                _atomic_write(real, new_content)
                applied = True
                current_errors = tmp_errors
                current_content = new_content
                result["log"].append({"stage": "accept", "iter": i, "errors": tmp_n})
            except Exception as exc:
                result["log"].append({"stage": "atomic_write", "iter": i, "error": str(exc)})
                # ocisti tmp
                if tmp_path:
                    with contextlib.suppress(OSError):
                        os.unlink(tmp_path)
                return result  # fail-closed

            # ocisti tmp kopiju
            if tmp_path:
                with contextlib.suppress(OSError):
                    os.unlink(tmp_path)

            if tmp_n == 0:
                break
        else:
            # ODBACI: errors nisu pali
            result["log"].append({
                "stage": "reject",
                "iter": i,
                "msg": "errors nisu pali -> odbaceno",
                "errors_before": before_iter,
                "errors_after": tmp_n,
            })
            if tmp_path:
                with contextlib.suppress(OSError):
                    os.unlink(tmp_path)
            break

    # finalna dijagnostika na originalu
    try:
        final_diag = gama_codeloop.diagnose(real)
        final_errors = final_diag.get("errors") or []
        after_n = len(final_errors)
    except Exception as exc:
        result["log"].append({"stage": "diagnose_final", "error": str(exc)})
        return result

    result["applied"] = applied
    result["after"] = after_n
    if applied and after_n == 0:
        result["ok"] = True
    elif applied and after_n < before_n:
        result["ok"] = False

    return result
