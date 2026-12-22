#!/usr/bin/env python3
"""Build a self-contained GAMACODE desktop bundle with PyInstaller.

Usage:
  python packaging/build_desktop.py [--outdir dist] [--name GAMACODE]

Output:
  <outdir>/GAMACODE/   (onedir app containing gamacode[.exe], UI assets, runtime)
  <outdir>/GAMACODE.zip (portable archive)
"""
import argparse
import os
import shutil
import subprocess
import sys
import zipfile


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

EXCLUDE_DIRS = {
    ".git", ".github", ".venv", "venv", "__pycache__", "dist", "build",
    "out", "reports", "checkpoints", "snapshots", "_rewind", "_changes",
    "_checkpoints", "packaging", "node_modules", ".pytest_cache",
    ".ruff_cache", ".mypy_cache", ".idea", ".vscode", "tests",
}
EXCLUDE_FILES = {
    "providers.json", "harness.json", "config.env", "tokens.json",
    "hosts.json", "stop.txt", "harness.log", "gamacode.pid",
}
EXCLUDE_SUFFIXES = (".pyc", ".pyo", ".log", ".bak", ".db", ".sqlite", ".sqlite3", ".tmp")
INCLUDE_ROOT_FILES = {
    "VERSION", "LICENSE", "README.md", "CHANGELOG.md", "SECURITY.md",
    "CONTRIBUTING.md", "requirements.txt", "pyproject.toml", ".env.example",
    "manifest.json", "sw.js",
}


def collect_datas():
    datas = []
    # Core Python sources as data so dynamic os.path.join(WORKDIR, "*.py") loads work in the bundle.
    for name in os.listdir(ROOT):
        p = os.path.join(ROOT, name)
        if os.path.isfile(p):
            if name.endswith(".py") or name in INCLUDE_ROOT_FILES or name.startswith(("icon-", "apple-touch-icon", "favicon.")):
                if name not in EXCLUDE_FILES and not name.startswith("_sessions"):
                    datas.append((p, "."))
    for d in ("ui", "config", "docs", "commands", "scripts", "gama_agent", "gama_tools", "gama_dsc", "hooks"):
        base = os.path.join(ROOT, d)
        if not os.path.isdir(base):
            continue
        for dp, dn, fn in os.walk(base):
            dn[:] = [x for x in dn if x not in EXCLUDE_DIRS and not x.startswith(".git")]
            rel = os.path.relpath(dp, ROOT)
            for f in fn:
                if f in EXCLUDE_FILES or f.endswith(EXCLUDE_SUFFIXES) or f.startswith("."):
                    continue
                if ".bak" in f:
                    continue
                datas.append((os.path.join(dp, f), rel.replace(os.sep, "/")))
    # Small runtime data/cache files used by the harness.
    for f in ("gama_registry_cache.json", "gama_skills_scan_cache.json", "providers.example.json"):
        p = os.path.join(ROOT, f)
        if os.path.isfile(p):
            datas.append((p, "."))
    return datas


def build(outdir, name):
    try:
        import PyInstaller  # noqa: F401
    except Exception:
        print("PyInstaller is not installed. Run: pip install pyinstaller requests", file=sys.stderr)
        return 2
    datas = collect_datas()
    build_root = os.path.join(ROOT, "build", "pyinstaller")
    os.makedirs(build_root, exist_ok=True)
    spec_path = os.path.join(build_root, "gamacode.spec")
    workpath = os.path.join(build_root, "work")
    outdir = os.path.abspath(outdir)
    os.makedirs(outdir, exist_ok=True)
    entries = ",\n    ".join(repr((src, dst)) for src, dst in datas)
    spec = f'''# -*- mode: python ; coding: utf-8 -*-
import os
from PyInstaller.utils.hooks import collect_submodules
ROOT = {ROOT!r}
datas = [
    {entries}
]
hiddenimports = []
for _mod in ("gama_providers", "gama_harness", "requests", "urllib3", "certifi", "idna", "charset_normalizer"):
    hiddenimports.append(_mod)
a = Analysis(
    [{os.path.join(ROOT, "gama_harness.py")!r}],
    pathex=[ROOT],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={{}},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "numpy", "pandas", "torch", "PyQt5", "PyQt6", "PySide6"],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="gamacode",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    contents_directory=".",
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name={name!r},
)
'''
    with open(spec_path, "w", encoding="utf-8") as f:
        f.write(spec)
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
           "--distpath", outdir, "--workpath", workpath, spec_path]
    print("Running:", " ".join(cmd))
    rc = subprocess.call(cmd)
    if rc != 0:
        return rc
    bundled = os.path.join(outdir, name)
    if not os.path.isdir(bundled):
        print("Build output missing:", bundled, file=sys.stderr)
        return 1
    # Portable zip (without build caches).
    zpath = os.path.join(outdir, name + ".zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as zf:
        for dp, dn, fn in os.walk(bundled):
            for f in fn:
                fp = os.path.join(dp, f)
                arc = name + "/" + os.path.relpath(fp, bundled).replace(os.sep, "/")
                zf.write(fp, arc)
    print("Built:", bundled)
    print("Zip:  ", zpath)
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--outdir", default=os.path.join(ROOT, "dist"))
    ap.add_argument("--name", default="GAMACODE")
    args = ap.parse_args()
    raise SystemExit(build(args.outdir, args.name))


if __name__ == "__main__":
    main()
