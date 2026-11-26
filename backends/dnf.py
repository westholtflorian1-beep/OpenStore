"""Fedora/RPM application catalog backed by DNF and AppStream metadata."""
import os
import shutil
import subprocess

from core.models import Application
from backends.apt import CATEGORIES, _records


def _run(args, timeout=90):
    return subprocess.run(args, text=True, capture_output=True, timeout=timeout,
                          check=False, env={**os.environ, "LC_ALL": "C.UTF-8"})


class DnfBackend:
    name = "DNF"

    def available(self):
        return bool(shutil.which("dnf") and shutil.which("appstreamcli") and shutil.which("rpm"))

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
        names = list(components)
        result = _run(["dnf", "repoquery", "--available", "--qf",
                       "%{name}\\t%{version}", "--", *names], 120)
        available = {}
        for line in result.stdout.splitlines():
            fields = line.split("\t")
            if len(fields) >= 2:
                available.setdefault(fields[0].strip(), fields[1].strip())
        installed_result = _run(
            ["rpm", "-qa", "--qf", "%{NAME}\t%{VERSION}-%{RELEASE}\n"], 45
        )
        installed = {}
        for line in installed_result.stdout.splitlines():
            fields = line.split("\t")
            if len(fields) >= 2:
                installed[fields[0]] = fields[1]
        return [
            Application(app_id=meta[0], name=meta[1], package_id=pkg, source="DNF",
                        version=installed.get(pkg) or available.get(pkg, ""),
                        description=meta[2], category=meta[3], installed=pkg in installed,
                        install_scope="system" if pkg in installed else "",
                        homepage=meta[4], trust="DNF configured repository")
            for pkg, meta in components.items() if pkg in available or pkg in installed
        ]
