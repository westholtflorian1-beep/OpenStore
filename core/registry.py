"""Combine available application catalogs."""
from backends.apt import AptBackend
from backends.flatpak import FlatpakBackend
from backends.dnf import DnfBackend
from backends.pacman import PacmanBackend
from backends.remote_repos import RemoteFedoraBackend, RemoteArchBackend

class ApplicationRegistry:
    def __init__(self, enabled_sources=None):
        self.enabled_sources = None if enabled_sources is None else set(enabled_sources)
        self.backends = [AptBackend(), FlatpakBackend(), DnfBackend(), PacmanBackend(),
                         RemoteFedoraBackend(), RemoteArchBackend()]

    def discover(self):
        apps, errors = [], []
        for backend in self.backends:
            if self.enabled_sources is not None and backend.name not in self.enabled_sources:
                continue
            if not backend.available():
                continue
            try:
                apps.extend(backend.list_applications())
            except Exception as exc:
                errors.append(f"{backend.name}: {exc}")
        unique = {}
        for app in apps:
            key = (app.source, app.package_id, app.remote)
            previous = unique.get(key)
            if previous is None or (app.installed and not previous.installed):
                unique[key] = app
        return list(unique.values()), errors
