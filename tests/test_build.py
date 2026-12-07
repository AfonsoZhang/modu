from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from scripts.build import ROOT, build


class Assets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.references = []

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key in {"src", "href"}:
                self.references.append(value)


class BuildTests(unittest.TestCase):
    def test_runtime_bundle_matches_standalone_page(self):
        with TemporaryDirectory() as temp:
            output = Path(temp)
            build(output)
            html = (output / "Modu.html").read_bytes()
            inventory = Assets()
            inventory.feed(html.decode("utf-8"))
            self.assertTrue(all(ref.startswith("data:") for ref in inventory.references))
            with ZipFile(output / "Modu-Sync.zip") as archive:
                self.assertIsNone(archive.testzip())
                self.assertEqual(archive.read("Modu.html"), html)
                bridge = archive.read("modu_sync.py")
                self.assertIn(bridge, html)
                compile(bridge, "modu_sync.py", "exec")
                self.assertEqual(archive.read("LICENSE").decode(), (ROOT / "LICENSE").read_text(encoding="utf-8"))
                self.assertNotIn("modu-runtimes.json", archive.namelist())

    def test_release_is_reproducible(self):
        with TemporaryDirectory() as temp:
            first, second = Path(temp) / "a", Path(temp) / "b"
            build(first)
            build(second)
            self.assertEqual((first / "Modu-Sync.zip").read_bytes(), (second / "Modu-Sync.zip").read_bytes())


if __name__ == "__main__":
    unittest.main()
