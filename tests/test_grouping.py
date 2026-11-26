import unittest
from core.models import Application
from core.grouping import group_applications


class GroupingTests(unittest.TestCase):
    def test_same_application_id_from_different_sources_is_one_group(self):
        apt = Application(app_id="org.example.Editor", name="Editor",
                          package_id="editor", source="APT")
        flatpak = Application(app_id="org.example.Editor", name="Editor",
                              package_id="org.example.Editor", source="Flatpak",
                              remote="flathub")
        groups = group_applications([apt, flatpak])
        self.assertEqual(len(groups), 1)
        self.assertEqual({app.source for app in groups[0]}, {"APT", "Flatpak"})

    def test_installed_provider_is_preferred(self):
        available = Application(app_id="org.example.Editor", name="Editor",
                                package_id="org.example.Editor", source="Flatpak")
        installed = Application(app_id="org.example.Editor", name="Editor",
                                package_id="editor", source="APT", installed=True)
        groups = group_applications([available, installed])
        self.assertIs(groups[0][0], installed)

    def test_different_application_ids_are_not_merged_by_name(self):
        first = Application(app_id="org.example.One", name="Editor",
                            package_id="one", source="APT")
        second = Application(app_id="org.example.Two", name="Editor",
                             package_id="two", source="Flatpak")
        self.assertEqual(len(group_applications([first, second])), 2)


if __name__ == "__main__":
    unittest.main()
