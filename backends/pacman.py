"""Pacman application catalog backed by configured repositories and AppStream."""
import os
import shutil
import subprocess

from core.models import Application
from backends.apt import CATEGORIES, _records


def _run(args, timeout=90):
    return subprocess.run(args, text=True, capture_output=True, timeout=timeout,
                          check=False, env={**os.environ, "LC_ALL": "C.UTF-8"})


class PacmanBackend:
    name = "Pacman"

    def available(self):
        return bool(shutil.which("pacman") and shutil.which("appstreamcli"))

    def list_applications(self):
        components = {}
        for category, label in CATEGORIES.items():
            result = _run(["appstreamcli", "list-categories", category], 45)
            if result.returncode:
                continue
            for item in _records(result.stdout):
                package = item.get("Package", "").split(",")[0].strip()
                name = item.get("Name", "").strip()
                app_id = item.get("Identifier", "").split()[0]
                if package and name and app_id and not item.get("Bundle"):
                    components.setdefault(package, (app_id, name, item.get("Summary", "").strip(),
                                                     label, item.get("Homepage", "").strip()))
        if not components:
            return []
        result = _run(["pacman", "-Si", *components.keys()], 120)
        available = {}
        for block in result.stdout.split("\n\n"):
            fields = {}
            for line in block.splitlines():
                if " : " in line:
                    key, value = line.split(" : ", 1)
                    fields[key.strip()] = value.strip()
            if fields.get("Name"):
                available[fields["Name"]] = fields.get("Version", "")
        installed_result = _run(["pacman", "-Q"], 45)
        installed = {}
        for line in installed_result.stdout.splitlines():
            fields = line.split()
            if len(fields) >= 2:
                installed[fields[0]] = fields[1]
        return [
            Application(app_id=meta[0], name=meta[1], package_id=pkg, source="Pacman",
                        version=installed.get(pkg) or available.get(pkg, ""),
                        description=meta[2], category=meta[3], installed=pkg in installed,
                        install_scope="system" if pkg in installed else "",
                        homepage=meta[4], trust="Pacman configured repository")
            for pkg, meta in components.items() if pkg in available or pkg in installed
        ]
