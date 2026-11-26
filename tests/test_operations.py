import unittest
from types import SimpleNamespace
from core.operations import install_command, remove_command, update_command, launch_command

class PackageOperationTests(unittest.TestCase):
    def test_apt_install_uses_pkexec_and_separate_arguments(self):
        app = SimpleNamespace(source="APT", package_id="gimp")
        program, args = install_command(app)
        self.assertEqual(program, "pkexec")
        self.assertEqual(args[-2:], ["--", "gimp"])

    def test_flatpak_install_is_per_user_and_uses_remote(self):
        app = SimpleNamespace(source="Flatpak", package_id="org.gimp.GIMP", remote="flathub")
        program, args = install_command(app)
        self.assertEqual(args, ["install", "--user", "--noninteractive", "flathub", "org.gimp.GIMP"])

    def test_package_id_cannot_inject_shell_arguments(self):
        app = SimpleNamespace(source="APT", package_id="gimp; rm -rf /")
        with self.assertRaises(ValueError):
            install_command(app)

    def test_system_flatpak_uninstall_requires_pkexec(self):
        app = SimpleNamespace(source="Flatpak", package_id="org.gimp.GIMP", install_scope="system")
        program, args = remove_command(app)
        self.assertEqual(program, "pkexec")
        self.assertIn("--system", args)

    def test_flatpak_update_targets_selected_app(self):
        app = SimpleNamespace(source="Flatpak", package_id="org.gimp.GIMP", install_scope="user")
        program, args = update_command(app)
        self.assertEqual(args[-1], "org.gimp.GIMP")
        self.assertIn("--user", args)

    def test_flatpak_launch_uses_flatpak_run(self):
        app = SimpleNamespace(source="Flatpak", package_id="org.gimp.GIMP", app_id="org.gimp.GIMP")
        program, args = launch_command(app)
        self.assertEqual(args, ["run", "org.gimp.GIMP"])

if __name__ == "__main__":
    unittest.main()
