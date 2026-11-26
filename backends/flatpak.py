"""Catalog and installed-state access for configured Flatpak remotes."""
import os
import shutil
import subprocess
from core.models import Application
from backends.apt import appstream_category_index

def _run(args, timeout=45):
    return subprocess.run(args, text=True, capture_output=True, timeout=timeout, check=False,
                          env={**os.environ, "LC_ALL": "C.UTF-8"})

class FlatpakBackend:
    name = "Flatpak"

    def available(self):
        return bool(shutil.which("flatpak"))

    def list_applications(self):
        if not self.available():
            return []
        remotes = _run(["flatpak", "remotes", "--columns=name,url"], 15)
        if remotes.returncode:
            return []
        remote_rows = [line.split("\t", 1) for line in remotes.stdout.splitlines() if line.strip()]
        installed = {}
        for scope, flag in (("user", "--user"), ("system", "--system")):
            result = _run(["flatpak", "list", flag, "--app",
                           "--columns=application,name,version,origin"], 20)
            if result.returncode == 0:
                for line in result.stdout.splitlines():
                    fields = line.split("\t")
                    if len(fields) >= 2:
                        installed[(fields[0], scope)] = fields
        categories = appstream_category_index()
        catalog = []
        for remote in remote_rows:
            name = remote[0].strip()
            if not name:
                continue
            result = _run(["flatpak", "remote-ls", "--app", name,
                           "--columns=application,name,description,version,branch,origin"], 90)
            if result.returncode:
                continue
            for line in result.stdout.splitlines():
                fields = line.split("\t")
                if len(fields) < 2:
                    continue
                app_id, app_name = fields[0].strip(), fields[1].strip()
                if not app_id or not app_name:
                    continue
                description = fields[2].strip() if len(fields) > 2 else ""
                version = fields[3].strip() if len(fields) > 3 else ""
                origin = fields[5].strip() if len(fields) > 5 else name
                user_item = installed.get((app_id, "user"))
                system_item = installed.get((app_id, "system"))
                # Flatpak may expose the same app ID from multiple remotes.
                # Only mark the entry installed when its installed origin matches.
                if user_item and len(user_item) > 3 and user_item[3] and origin and user_item[3] != origin:
                    user_item = None
                if system_item and len(system_item) > 3 and system_item[3] and origin and system_item[3] != origin:
                    system_item = None
                matching = user_item or system_item
                scope = "user" if user_item else ("system" if system_item else "")
                if matching:
                    version = matching[2] if len(matching) > 2 and matching[2] else version
                catalog.append(Application(
                    app_id=app_id, name=app_name, package_id=app_id,
                    source="Flatpak", version=version, description=description,
                    category=categories.get(app_id, "Other"), remote=origin or name,
                    installed=bool(matching), install_scope=scope,
                    trust="Configured Flatpak remote",
                ))
        unique = {}
        for app in catalog:
            unique[(app.package_id, app.remote)] = app
        return list(unique.values())
