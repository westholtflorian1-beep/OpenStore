"""Safe command construction for native package managers."""
import re
import shutil
import sys
from pathlib import Path

PACKAGE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.+:_-]{0,254}$")

def _valid(value):
    if not PACKAGE_RE.fullmatch(value or ""):
        raise ValueError("The package identifier contains unsupported characters.")
    return value

def download_command(app):
    if not app.download_url or not app.package_filename:
        raise ValueError("This catalog entry has no direct package download.")
    if not app.download_url.startswith("https://"):
        raise ValueError("Package downloads must use HTTPS.")
    downloader = Path(__file__).resolve().with_name("downloads.py")
    return (sys.executable, [str(downloader), app.download_url,
                             app.checksum or "", app.package_filename])

def install_command(app):
    package = _valid(app.package_id)
    if app.source == "APT":
        return ("pkexec", ["/usr/bin/apt-get", "install", "-y", "--", package])
    if app.source == "Flatpak":
        remote = _valid(app.remote)
        return (shutil.which("flatpak") or "flatpak",
                ["install", "--user", "--noninteractive", remote, package])
    if app.source == "DNF":
        return ("pkexec", ["dnf", "install", "-y", "--", package])
    if app.source == "Pacman":
        return ("pkexec", ["pacman", "-S", "--needed", "--noconfirm", "--", package])
    raise ValueError("This package source is not supported for installation.")

def remove_command(app):
    package = _valid(app.package_id)
    if app.source == "APT":
        return ("pkexec", ["/usr/bin/apt-get", "remove", "-y", "--", package])
    if app.source == "Flatpak":
        if app.install_scope == "system":
            return ("pkexec", [shutil.which("flatpak") or "flatpak",
                               "uninstall", "--system", "--noninteractive", package])
        return (shutil.which("flatpak") or "flatpak",
                ["uninstall", "--user", "--noninteractive", package])
    if app.source == "DNF":
        return ("pkexec", ["dnf", "remove", "-y", "--", package])
    if app.source == "Pacman":
        return ("pkexec", ["pacman", "-R", "--noconfirm", "--", package])
    raise ValueError("This package source is not supported for removal.")

def update_command(app):
    package = _valid(app.package_id)
    if app.source == "APT":
        return ("pkexec", ["/usr/bin/apt-get", "install", "--only-upgrade", "-y", "--", package])
    if app.source == "Flatpak":
        if app.install_scope == "system":
            return ("pkexec", [shutil.which("flatpak") or "flatpak",
                               "update", "--system", "--noninteractive", package])
        return (shutil.which("flatpak") or "flatpak",
                ["update", "--user", "--noninteractive", package])
    if app.source == "DNF":
        return ("pkexec", ["dnf", "upgrade", "-y", "--", package])
    if app.source == "Pacman":
        return ("pkexec", ["pacman", "-S", "--needed", "--noconfirm", "--", package])
    raise ValueError("This package source is not supported for updating.")

def launch_command(app):
    package = _valid(app.package_id)
    if app.source == "Flatpak":
        return (shutil.which("flatpak") or "flatpak", ["run", package])
    desktop_id = app.app_id.removesuffix(".desktop")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", desktop_id):
        raise ValueError("No safe desktop launcher ID is available for this application.")
    return (shutil.which("gtk-launch") or "gtk-launch", [desktop_id])
