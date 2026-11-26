import unittest
from backends.apt import _records, CATEGORIES
from core.models import Application

class CatalogParsingTests(unittest.TestCase):
    def test_appstream_separator_creates_distinct_components(self):
        raw = "Identifier: one.desktop [desktop-application]\nName: One\nPackage: one\n---\nIdentifier: two.desktop [desktop-application]\nName: Two\nPackage: two"
        rows = _records(raw)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1]["Package"], "two")

    def test_standard_appstream_categories_are_mapped(self):
        self.assertEqual(CATEGORIES["Game"], "Games")
        self.assertEqual(CATEGORIES["Network"], "Internet")

    def test_common_model_has_real_package_fields(self):
        app = Application("org.example.App", "Example", "org.example.App", "Flatpak",
                          version="1.2", description="Example application",
                          category="Utilities", remote="flathub")
        self.assertEqual(app.key, "Flatpak:org.example.App")
        self.assertEqual(app.version, "1.2")
        self.assertEqual(app.category, "Utilities")

if __name__ == "__main__":
    unittest.main()
