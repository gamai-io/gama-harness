import importlib.util
import json
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("package_vscode", ROOT / "scripts" / "package_vscode.py")
pv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pv)
NS = "{%s}" % pv.VSIX_NS


class TestVscodePackage(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.pkg = json.loads((pv.SRC / "package.json").read_text())

    def build(self):
        return pv.build(self.tmp / "x.vsix")

    def test_structure_and_files(self):
        with zipfile.ZipFile(self.build()) as z:
            self.assertIsNone(z.testzip())
            names = z.namelist()
            self.assertEqual(names[:2], ["[Content_Types].xml", "extension.vsixmanifest"])
            for n in pv.REQUIRED:
                self.assertIn("extension/" + n, names)
                self.assertEqual(z.read("extension/" + n), (pv.SRC / n).read_bytes())

    def test_xml_and_manifest(self):
        with zipfile.ZipFile(self.build()) as z:
            ET.fromstring(z.read("[Content_Types].xml"))
            root = ET.fromstring(z.read("extension.vsixmanifest"))
        ident = root.find(".//%sIdentity" % NS)
        self.assertEqual(ident.get("Id"), self.pkg["name"])
        self.assertEqual(ident.get("Publisher"), self.pkg["publisher"])
        self.assertEqual(ident.get("Version"), self.pkg["version"])
        self.assertEqual(root.find(".//%sDisplayName" % NS).text, self.pkg["displayName"])
        self.assertEqual(root.find(".//%sDescription" % NS).text, self.pkg["description"])
        self.assertEqual(root.find(".//%sInstallationTarget" % NS).get("Id"), "Microsoft.VisualStudio.Code")
        types = [a.get("Type") for a in root.iter(NS + "Asset")]
        self.assertIn("Microsoft.VisualStudio.Code.Manifest", types)

    def test_package_json_consistency_and_check(self):
        out = self.build()
        with zipfile.ZipFile(out) as z:
            self.assertEqual(json.loads(z.read("extension/package.json")), self.pkg)
        self.assertEqual(pv.check(out), [])

    def test_deterministic(self):
        a = pv.build(self.tmp / "a.vsix").read_bytes()
        b = pv.build(self.tmp / "b.vsix").read_bytes()
        self.assertEqual(a, b)

    def test_refuses_missing_required(self):
        src = self.tmp / "src"
        shutil.copytree(pv.SRC, src)
        (src / "LICENSE").unlink()
        with self.assertRaises(FileNotFoundError):
            pv.build(self.tmp / "y.vsix", src)
        self.assertFalse((self.tmp / "y.vsix").exists())

    def test_check_detects_bad(self):
        bad = self.tmp / "bad.vsix"
        with zipfile.ZipFile(bad, "w") as z:
            z.writestr("foo", "x")
        self.assertTrue(pv.check(bad))
        bad.write_bytes(b"nope")
        self.assertTrue(pv.check(bad))

    def test_cli(self):
        self.assertEqual(pv.main(["--out", str(self.tmp / "c.vsix")]), 0)
        self.assertEqual(pv.main(["--check", str(self.tmp / "c.vsix")]), 0)
        self.assertEqual(pv.main(["--version"]), 0)


if __name__ == "__main__":
    unittest.main()
