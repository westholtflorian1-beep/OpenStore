import tempfile
import unittest
from pathlib import Path
from core.desktop import read_desktop_file

class DesktopEntryTests(unittest.TestCase):
    def test_reads_application_and_removes_field_codes(self):
        content = "[Desktop Entry]\nType=Application\nName=Example App\nExec=example --open %U\n"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "example.desktop"
            path.write_text(content, encoding="utf-8")
            entry = read_desktop_file(path)
        self.assertIsNotNone(entry)
        self.assertEqual(entry["name"], "Example App")
        self.assertEqual(entry["argv"], ("example", "--open"))

    def test_ignores_hidden_entries(self):
        content = "[Desktop Entry]\nType=Application\nName=Hidden\nExec=hidden\nHidden=true\n"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "hidden.desktop"
            path.write_text(content, encoding="utf-8")
            self.assertIsNone(read_desktop_file(path))

if __name__ == "__main__":
    unittest.main()
