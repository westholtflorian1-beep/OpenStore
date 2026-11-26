import unittest
from core.models import TrustLevel
from security.trust import assess_apt, assess_flatpak, is_visible

class TrustTests(unittest.TestCase):
    def test_apt_package_is_labeled_managed_not_safe(self):
        result = assess_apt("firefox")
        self.assertEqual(result.level, TrustLevel.MANAGED)
        self.assertIn("not independently", result.reason)

    def test_flathub_is_known_source_not_verified_publisher(self):
        result = assess_flatpak("flathub")
        self.assertEqual(result.level, TrustLevel.KNOWN_SOURCE)
        self.assertIn("publisher", result.reason)

    def test_unknown_source_hidden_by_default(self):
        result = assess_flatpak("random-remote")
        self.assertEqual(result.level, TrustLevel.UNVERIFIED)
        self.assertFalse(is_visible(result.level))
        self.assertTrue(is_visible(result.level, show_unverified=True))

    def test_security_warning_is_never_shown_by_override(self):
        self.assertFalse(is_visible(TrustLevel.WARNING, show_unverified=True))

if __name__ == "__main__":
    unittest.main()
