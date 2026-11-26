import unittest
from types import SimpleNamespace
from core.operations import install_command, remove_command, update_command

class NativeDistroOperationTests(unittest.TestCase):
    def setUp(self):
        self.dnf = SimpleNamespace(source="DNF", package_id="gimp")
        self.pacman = SimpleNamespace(source="Pacman", package_id="gimp")

    def test_fedora_install_uses_dnf_through_policykit(self):
        program, args = install_command(self.dnf)
        self.assertEqual(program, "pkexec")
        self.assertEqual(args, ["dnf", "install", "-y", "--", "gimp"])

    def test_arch_install_uses_pacman_through_policykit(self):
        program, args = install_command(self.pacman)
        self.assertEqual(program, "pkexec")
        self.assertEqual(args, ["pacman", "-S", "--needed", "--noconfirm", "--", "gimp"])

    def test_native_removal_commands_are_package_scoped(self):
        self.assertEqual(remove_command(self.dnf)[1][-1], "gimp")
        self.assertEqual(remove_command(self.pacman)[1][-1], "gimp")

    def test_native_updates_are_package_scoped(self):
        self.assertEqual(update_command(self.dnf)[1][-1], "gimp")
        self.assertEqual(update_command(self.pacman)[1][-1], "gimp")

if __name__ == "__main__":
    unittest.main()
