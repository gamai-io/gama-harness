#!/usr/bin/env python3
"""VERSION_SYNC_CHECK_V1: keep public release numbers/notes aligned."""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
errors = []

def need(path, label, ok, detail=""):
    if not ok:
        errors.append(f"{label}: {detail or 'mismatch'}")

need("VERSION", "VERSION nonempty", bool(re.fullmatch(r"\d+\.\d+\.\d+", VERSION)), VERSION)

changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
m = re.search(r"(?m)^##\s+(\d+\.\d+\.\d+)\b", changelog)
need("CHANGELOG.md", "CHANGELOG top version", bool(m and m.group(1) == VERSION), m.group(1) if m else "missing")

citation = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
need("CITATION.cff", "CITATION version", bool(re.search(r'(?m)^version:\s*"?' + re.escape(VERSION) + r'"?\s*$', citation)), "not " + VERSION)
need("CITATION.cff", "CITATION title version", ("GAMACODE " + VERSION) in citation, "title not " + VERSION)

try:
    zen = json.loads((ROOT / ".zenodo.json").read_text(encoding="utf-8"))
    need(".zenodo.json", "Zenodo version", zen.get("version") == VERSION, str(zen.get("version")))
    need(".zenodo.json", "Zenodo title version", ("GAMACODE " + VERSION) in str(zen.get("title") or ""), str(zen.get("title"))[:80])
except Exception as exc:
    errors.append(f".zenodo.json: {exc}")

readme = (ROOT / "README.md").read_text(encoding="utf-8")
need("README.md", "README current release mention", ("`v" + VERSION + "`") in readme or (" " + VERSION + " ") in readme, "no current release mention")
need("README.md", "README stale version check", not re.search(r"`v1\.66\.1`", readme), "stale v1.66.1 still present")

# VS Code extension version (independent of the product VERSION).
ext_pkg_path = ROOT / "packaging" / "vscode-extension" / "package.json"
ext_version = ""
try:
    ext_pkg = json.loads(ext_pkg_path.read_text(encoding="utf-8"))
    ext_version = str(ext_pkg.get("version") or "").strip() if isinstance(ext_pkg, dict) else ""
except Exception as exc:
    errors.append(f"vscode-extension package.json: missing or invalid JSON ({type(exc).__name__}: {exc})")
ext_version_ok = bool(re.fullmatch(r"\d+\.\d+\.\d+", ext_version))
need("packaging/vscode-extension/package.json", "vscode-extension package.json version", ext_version_ok,
     ext_version or "missing version")
def _safe_read(rel, label):
    try:
        return (ROOT / rel).read_text(encoding="utf-8")
    except Exception as exc:
        errors.append(f"{label}: missing or unreadable ({type(exc).__name__}: {exc})")
        return ""

if ext_version_ok:
    ext_short = "v" + ".".join(ext_version.split(".")[:2])
    ext_readme = _safe_read("packaging/vscode-extension/README.md", "packaging/vscode-extension/README.md")
    if ext_readme:
        need("packaging/vscode-extension/README.md", "vscode-extension README short version",
             ext_short in ext_readme, "missing " + ext_short)
    cli_doc = _safe_read("docs/CLI.md", "docs/CLI.md")
    if cli_doc:
        need("docs/CLI.md", "CLI docs vscode-extension short version", ext_short in cli_doc, "missing " + ext_short)
    comparison = _safe_read("docs/COMPARISON.md", "docs/COMPARISON.md")
    if comparison:
        need("docs/COMPARISON.md", "comparison vscode-extension version", ext_version in comparison, "missing " + ext_version)
    need("README.md", "README vscode-extension feature set mention", "v0.3 feature set" in readme,
         "missing v0.3 feature set")

if errors:
    print("VERSION_SYNC_FAIL")
    for e in errors:
        print(" -", e)
    sys.exit(1)
print("VERSION_SYNC_OK:", VERSION)
