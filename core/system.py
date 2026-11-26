"""Read-only host distribution and package-manager detection."""
from pathlib import Path
import platform
import shutil

def read_os_release() -> dict[str, str]:
    data: dict[str, str] = {}
    try:
        for line in Path("/etc/os-release").read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.startswith("#"):
                key, value = line.split("=", 1)
                data[key] = value.strip().strip('"')
    except OSError:
        pass
    return data

def system_summary() -> dict[str, object]:
    release = read_os_release()
    return {
        "name": release.get("PRETTY_NAME", platform.system()),
        "id": release.get("ID", "").lower(),
        "version": release.get("VERSION_ID", ""),
        "architecture": platform.machine(),
        "apt": bool(shutil.which("apt") and shutil.which("dpkg-query")),
        "flatpak": bool(shutil.which("flatpak")),
    }
