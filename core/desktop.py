"""Safe-enough parsing of installed .desktop launchers (never uses a shell)."""
import configparser
import shlex
from pathlib import Path

FIELD_CODES = {"%f", "%F", "%u", "%U", "%i", "%c", "%k", "%d", "%D", "%n", "%N", "%v", "%m"}

def read_desktop_file(path: Path) -> dict[str, object] | None:
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.optionxform = str
    try:
        parser.read(path, encoding="utf-8")
        entry = parser["Desktop Entry"]
        if entry.get("Type", "Application") != "Application":
            return None
        if entry.getboolean("Hidden", fallback=False) or entry.getboolean("NoDisplay", fallback=False):
            return None
        name = entry.get("Name", path.stem).strip()
        raw_exec = entry.get("Exec", "").strip()
        if not name or not raw_exec:
            return None
        argv = tuple(token for token in shlex.split(raw_exec) if token not in FIELD_CODES)
        argv = tuple(token for token in argv if not token.startswith("%"))
        if not argv:
            return None
        return {"name": name, "argv": argv, "path": str(path)}
    except (OSError, KeyError, ValueError):
        return None
