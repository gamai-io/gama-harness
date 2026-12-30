#!/usr/bin/env python3
"""Build a minimal local VSIX from packaging/vscode-extension/ (pure stdlib).

Local sideloading only; this script does not publish anything.
"""
import argparse
import json
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape, quoteattr

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "packaging" / "vscode-extension"
REQUIRED = ["extension.js", "package.json", "README.md", "LICENSE", ".vscodeignore"]
FIXED_TIME = (2020, 1, 1, 0, 0, 0)
VSIX_NS = "http://schemas.microsoft.com/developer/vsx-schema/2011"

CONTENT_TYPES = (
    '<?xml version="1.0" encoding="utf-8"?>\n'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension=".js" ContentType="application/javascript"/>'
    '<Default Extension=".json" ContentType="application/json"/>'
    '<Default Extension=".md" ContentType="text/markdown"/>'
    '<Default Extension=".vsixmanifest" ContentType="text/xml"/>'
    '<Default Extension=".vscodeignore" ContentType="text/plain"/>'
    '<Default Extension="" ContentType="text/plain"/>'
    '</Types>\n'
)


def load_package(src: Path) -> dict:
    missing = [n for n in REQUIRED if not (src / n).is_file()]
    if missing:
        raise FileNotFoundError("missing required files in %s: %s" % (src, ", ".join(missing)))
    pkg = json.loads((src / "package.json").read_text(encoding="utf-8"))
    for k in ("name", "publisher", "version"):
        if not pkg.get(k):
            raise ValueError("package.json missing %r" % k)
    return pkg


def build_manifest(pkg: dict) -> str:
    engine = pkg.get("engines", {}).get("vscode", "*")
    cats = ",".join(pkg.get("categories", []))
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<PackageManifest Version="2.0.0" xmlns="%s">\n'
        '  <Metadata>\n'
        '    <Identity Language="en-US" Id=%s Version=%s Publisher=%s/>\n'
        '    <DisplayName>%s</DisplayName>\n'
        '    <Description xml:space="preserve">%s</Description>\n'
        '    <Categories>%s</Categories>\n'
        '    <License>extension/LICENSE</License>\n'
        '    <Properties>\n'
        '      <Property Id="Microsoft.VisualStudio.Code.Engine" Value=%s/>\n'
        '    </Properties>\n'
        '  </Metadata>\n'
        '  <Installation>\n'
        '    <InstallationTarget Id="Microsoft.VisualStudio.Code"/>\n'
        '  </Installation>\n'
        '  <Dependencies/>\n'
        '  <Assets>\n'
        '    <Asset Type="Microsoft.VisualStudio.Code.Manifest" Path="extension/package.json" Addressable="true"/>\n'
        '  </Assets>\n'
        '</PackageManifest>\n'
    ) % (
        VSIX_NS, quoteattr(pkg["name"]), quoteattr(pkg["version"]), quoteattr(pkg["publisher"]),
        escape(pkg.get("displayName", pkg["name"])), escape(pkg.get("description", "")),
        escape(cats), quoteattr(engine),
    )


def build(out: Path, src: Path = SRC) -> Path:
    pkg = load_package(src)
    manifest = build_manifest(pkg)
    ET.fromstring(manifest)  # validate
    out.parent.mkdir(parents=True, exist_ok=True)
    entries = [("[Content_Types].xml", CONTENT_TYPES.encode()),
               ("extension.vsixmanifest", manifest.encode())]
    for n in REQUIRED:
        entries.append(("extension/" + n, (src / n).read_bytes()))
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in entries:
            zi = zipfile.ZipInfo(name, FIXED_TIME)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            z.writestr(zi, data)
    return out


def check(path: Path) -> list:
    """Return a list of problems (empty if the VSIX looks valid)."""
    try:
        z = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as e:
        return ["not a readable zip: %s" % e]
    problems = []
    with z:
        names = set(z.namelist())
        for n in ["[Content_Types].xml", "extension.vsixmanifest"] + ["extension/" + r for r in REQUIRED]:
            if n not in names:
                problems.append("missing entry: " + n)
        if problems:
            return problems
        try:
            ET.fromstring(z.read("[Content_Types].xml"))
            root = ET.fromstring(z.read("extension.vsixmanifest"))
            pkg = json.loads(z.read("extension/package.json"))
        except (ET.ParseError, ValueError) as e:
            return ["parse error: %s" % e]
        ident = root.find(".//{%s}Identity" % VSIX_NS)
        if ident is None:
            return ["manifest has no Identity"]
        for attr, key in (("Id", "name"), ("Version", "version"), ("Publisher", "publisher")):
            if ident.get(attr) != pkg.get(key):
                problems.append("Identity %s %r != package.json %s %r" % (attr, ident.get(attr), key, pkg.get(key)))
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", help="output .vsix path (default dist/<name>-vscode-<version>.vsix)")
    ap.add_argument("--version", action="store_true", help="print extension version and exit")
    ap.add_argument("--check", metavar="VSIX", help="validate an existing .vsix and exit")
    a = ap.parse_args(argv)
    try:
        if a.check:
            probs = check(Path(a.check))
            for p in probs:
                print("FAIL:", p, file=sys.stderr)
            if not probs:
                print("OK: %s" % a.check)
            return 1 if probs else 0
        pkg = load_package(SRC)
        if a.version:
            print(pkg["version"])
            return 0
        out = Path(a.out) if a.out else ROOT / "dist" / ("%s-vscode-%s.vsix" % (pkg["name"], pkg["version"]))
        build(out)
        print("wrote %s (%s.%s %s)" % (out, pkg["publisher"], pkg["name"], pkg["version"]))
        return 0
    except (FileNotFoundError, ValueError) as e:
        print("error: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
