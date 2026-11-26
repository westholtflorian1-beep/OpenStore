"""APT application catalog from the system AppStream component cache."""
import re
import shutil
import subprocess
from functools import lru_cache
from core.models import Application

CATEGORIES = {
    "AudioVideo": "Multimedia", "Development": "Development", "Education": "Education",
    "Game": "Games", "Graphics": "Graphics", "Network": "Internet", "Office": "Office",
    "Science": "Science", "Settings": "Settings", "System": "System", "Utility": "Utilities",
}

def _run(args, timeout=60):
    return subprocess.run(args, text=True, capture_output=True, timeout=timeout, check=False,
                          env={**__import__("os").environ, "LC_ALL": "C.UTF-8"})

def _records(text):
    blocks = re.split(r"\n---\n", text.strip())
    parsed = []
    for block in blocks:
        data, current = {}, None
        for line in block.splitlines():
            if line.startswith(" ") and current:
                data[current] = data.get(current, "") + "\n" + line.strip()
            elif ": " in line:
                key, value = line.split(": ", 1)
                current, data[key] = key, value.strip()
        if data:
            parsed.append(data)
    return parsed

@lru_cache(maxsize=1)
def appstream_category_index():
    index = {}
    for appstream_category, label in CATEGORIES.items():
        result = _run(["appstreamcli", "list-categories", appstream_category], 45)
        if result.returncode:
            continue
        for item in _records(result.stdout):
            identifier = item.get("Identifier", "").split()[0]
            if identifier:
                index[identifier] = label
    return index

class AptBackend:
    name = "APT"

    def available(self):
        return bool(shutil.which("appstreamcli") and shutil.which("apt-cache"))

    def list_applications(self):
        if not self.available():
            return []
        components = {}
        for appstream_category, label in CATEGORIES.items():
            result = _run(["appstreamcli", "list-categories", appstream_category], 45)
            if result.returncode:
                continue
            for item in _records(result.stdout):
                package = item.get("Package", "").split(",")[0].strip()
                name = item.get("Name", "").strip()
                identifier = item.get("Identifier", "").split()[0]
                if not package or not name or not identifier or item.get("Bundle"):
                    continue
                components.setdefault(package, {
                    "id": identifier, "name": name, "summary": item.get("Summary", "").strip(),
                    "category": label, "homepage": item.get("Homepage", "").strip(),
                })
        if not components:
            return []
        packages = list(components)
        installed_result = _run([
            "dpkg-query", "-W", "-f=${Package}\t${Version}\t${db:Status-Status}\n"
        ], 30)
        installed = {}
        if installed_result.returncode == 0:
            for line in installed_result.stdout.splitlines():
                fields = line.split("\t")
                if len(fields) >= 3 and fields[2] == "installed":
                    installed[fields[0]] = fields[1]
        versions_result = _run(["apt-cache", "show", *packages], 60)
        available = {}
        current = ""
        for line in versions_result.stdout.splitlines():
            if line.startswith("Package: "):
                current = line[9:].strip()
            elif line.startswith("Version: ") and current and current not in available:
                available[current] = line[9:].strip()
        return [Application(
            app_id=item["id"], name=item["name"], package_id=package, source="APT",
            version=installed.get(package) or available.get(package, ""),
            description=item["summary"], category=item["category"],
            installed=package in installed, install_scope="system" if package in installed else "",
            homepage=item["homepage"], trust="APT repository",
        ) for package, item in components.items()]
