"""Application-focused Fedora and Arch catalogs, plus public Arch usage data."""
import concurrent.futures
import gzip
import hashlib
import io
import json
import platform
from functools import lru_cache
import tarfile
import time
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

CACHE = Path.home() / ".cache" / "openstore" / "repositories"
ARCH_BASE = "https://geo.mirror.pkgbuild.com"
FEDORA_RELEASE = "45"
FEDORA_APPSTREAM_RPM = (
    "https://kojipkgs.fedoraproject.org/packages/appstream-data/45/3.fc45/noarch/"
    "appstream-data-45-3.fc45.noarch.rpm"
)
PKGSTATS_API = "https://pkgstats.archlinux.de/api/packages"
USER_AGENT = "OpenStore/0.2 (+cross-distribution-catalog)"


def _arch_name():
    machine = platform.machine().lower()
    if machine not in {"x86_64", "aarch64"}:
        raise RuntimeError(f"Remote Fedora/Arch catalogs do not support CPU architecture: {machine}")
    return machine


def _fetch(url, cache_name, max_age=21600):
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / cache_name
    if path.exists() and time.time() - path.stat().st_mtime < max_age:
        return path.read_bytes()
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        if not response.geturl().startswith("https://"):
            raise RuntimeError("Repository redirected away from HTTPS.")
        data = response.read()
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_bytes(data)
    temporary.replace(path)
    return data


def _zstd_decompress(data):
    import zstandard
    return zstandard.ZstdDecompressor().decompress(data, max_output_size=1024 * 1024 * 1024)


def _arch_desc_records(database):
    records = []
    with tarfile.open(fileobj=io.BytesIO(database), mode="r:*") as archive:
        for member in archive:
            if not member.isfile() or not member.name.endswith("/desc"):
                continue
            stream = archive.extractfile(member)
            if stream is None:
                continue
            lines = stream.read().decode("utf-8", "replace").splitlines()
            fields, key = {}, None
            for line in lines:
                if line.startswith("%") and line.endswith("%"):
                    key = line.strip("%")
                    fields.setdefault(key, [])
                elif line and key:
                    fields[key].append(line)
            def value(name):
                return fields.get(name, [""])[0]
            name, filename = value("NAME"), value("FILENAME")
            if name and filename:
                records.append({
                    "name": name, "version": value("VERSION"),
                    "description": value("DESC"), "filename": filename,
                    "url": value("URL"), "sha256": value("SHA256SUM"),
                    "groups": fields.get("GROUPS", []),
                })
    return records


def _arch_desktop_directories(files_database):
    """Return package-version directories containing visible desktop launchers."""
    found = {}
    with tarfile.open(fileobj=io.BytesIO(files_database), mode="r:*") as archive:
        for member in archive:
            if not member.isfile() or not member.name.endswith("/files"):
                continue
            stream = archive.extractfile(member)
            if stream is None:
                continue
            paths = stream.read().decode("utf-8", "replace").splitlines()
            desktop_files = [
                path for path in paths
                if path.startswith("usr/share/applications/")
                and path.endswith(".desktop")
                and not path.rsplit("/", 1)[-1].startswith(".")
            ]
            metainfo_files = [
                path for path in paths
                if (path.startswith("usr/share/metainfo/") and
                    path.endswith((".metainfo.xml", ".appdata.xml")))
                or (path.startswith("usr/share/appdata/") and path.endswith(".appdata.xml"))
            ]
            if desktop_files:
                package_dir = member.name.rsplit("/", 1)[0]
                found[package_dir] = {
                    "desktop_files": desktop_files,
                    "has_metainfo": bool(metainfo_files),
                }
    return found


def _guess_category(name, description="", groups=()):
    text = " ".join((name, description, *groups)).casefold()
    rules = [
        ("Games", ("game", "chess", "steam", "lutris", "retroarch", "emulator")),
        ("Graphics", ("image", "photo", "paint", "drawing", "3d", "graphics", "gimp", "krita", "blender")),
        ("Internet", ("browser", "web", "mail", "email", "chat", "messenger", "torrent", "network")),
        ("Development", ("ide", "editor", "code", "programming", "debugger", "git", "compiler")),
        ("Multimedia", ("audio", "video", "music", "media", "sound", "player", "stream")),
        ("Office", ("office", "spreadsheet", "word processor", "presentation", "pdf")),
        ("Education", ("education", "learning", "dictionary", "language", "study")),
        ("Science", ("science", "chemistry", "physics", "astronomy", "mathematics")),
        ("Utilities", ("utility", "calculator", "archive", "file manager", "backup")),
        ("System", ("system", "settings", "control center", "disk", "partition")),
    ]
    for category, keywords in rules:
        if any(word in text for word in keywords):
            return category
    return "Other"


def _parse_fedora_appstream(xml_data):
    """Extract desktop applications from a Fedora AppStream catalog."""
    root = ET.fromstring(xml_data)
    apps = {}
    category_map = {
        "Game": "Games", "Graphics": "Graphics", "Network": "Internet",
        "Office": "Office", "AudioVideo": "Multimedia", "Audio": "Multimedia",
        "Video": "Multimedia", "Development": "Development",
        "Education": "Education", "Science": "Science", "Utility": "Utilities",
        "System": "System", "Settings": "Settings",
    }
    for component in root.findall("component"):
        if component.attrib.get("type") != "desktop":
            continue
        package = (component.findtext("pkgname") or "").strip()
        app_id = (component.findtext("id") or "").strip()
        name = (component.findtext("name") or "").strip()
        summary = (component.findtext("summary") or "").strip()
        if not package or not app_id or not name:
            continue
        categories = [node.text for node in component.findall("./categories/category") if node.text]
        category = next((category_map[value] for value in categories if value in category_map),
                        _guess_category(name, summary, categories))
        icon = next((node.text.strip() for node in component.findall("icon")
                     if node.attrib.get("type") == "cached" and node.text), "")
        homepage = next((node.text.strip() for node in component.findall("url")
                         if node.attrib.get("type") == "homepage" and node.text), "")
        apps.setdefault(package, {
            "app_id": app_id, "name": name, "description": summary,
            "category": category, "icon": Path(icon).name if icon else "",
            "homepage": homepage,
        })
    return apps


@lru_cache(maxsize=1)
def fedora_appstream():
    """Load Fedora's published application catalog and its cached icons."""
    import rpmfile
    rpm_path = CACHE / "appstream-data-45-3.fc45.noarch.rpm"
    rpm_data = _fetch(FEDORA_APPSTREAM_RPM, rpm_path.name, max_age=7 * 86400)
    rpm_path.write_bytes(rpm_data)
    icon_dir = CACHE / "fedora-icons"
    icon_dir.mkdir(parents=True, exist_ok=True)
    with rpmfile.open(str(rpm_path)) as rpm:
        members = rpm.getmembers()
        xml_member = next((member for member in members if member.name.endswith("/fedora.xml.gz")), None)
        if xml_member is None:
            raise RuntimeError("Fedora AppStream RPM does not contain fedora.xml.gz.")
        xml_bytes = gzip.decompress(rpm.extractfile(xml_member).read())
        apps = _parse_fedora_appstream(xml_bytes)
        wanted = {item["icon"] for item in apps.values() if item["icon"]}
        extracted = set()
        for member in members:
            if not member.name.endswith(".png"):
                continue
            filename = Path(member.name).name
            if filename not in wanted or filename in extracted:
                continue
            target = icon_dir / filename
            if not target.exists():
                stream = rpm.extractfile(member)
                if stream is not None:
                    target.write_bytes(stream.read())
            if target.exists():
                extracted.add(filename)
        for item in apps.values():
            icon = icon_dir / item["icon"] if item["icon"] else None
            item["icon_path"] = str(icon) if icon and icon.exists() else ""
    return apps


def _fedora_mirrorlist():
    arch = "aarch64" if _arch_name() == "aarch64" else "x86_64"
    url = (f"https://mirrors.fedoraproject.org/metalink?repo=fedora-"
           f"{FEDORA_RELEASE}&arch={arch}")
    data = _fetch(url, f"fedora-{FEDORA_RELEASE}-{arch}.metalink", max_age=3600)
    root = ET.fromstring(data)
    ns = {"m": "http://www.metalinker.org/"}
    mirrors = [node.text for node in root.findall(".//m:url", ns)
               if node.text and node.text.startswith("https://")]
    if not mirrors:
        raise RuntimeError("Fedora returned no HTTPS repository mirrors.")
    mirror = mirrors[0].rstrip("/")
    suffix = "/repodata/repomd.xml"
    return mirror[:-len(suffix)] + "/" if mirror.endswith(suffix) else mirror + "/"


def fedora_packages():
    appstream = fedora_appstream()
    base = _fedora_mirrorlist()
    repomd = _fetch(base + "repodata/repomd.xml",
                    f"fedora-{FEDORA_RELEASE}-repomd.xml", max_age=3600)
    root = ET.fromstring(repomd)
    ns = {"r": "http://linux.duke.edu/metadata/repo"}
    primary_href = primary_checksum = primary_type = None
    for data in root.findall("r:data", ns):
        if data.attrib.get("type") == "primary":
            location = data.find("r:location", ns)
            checksum = data.find("r:checksum", ns)
            if location is not None:
                primary_href = location.attrib.get("href")
            if checksum is not None:
                primary_checksum = (checksum.text or "").strip()
                primary_type = checksum.attrib.get("type", "sha256")
            break
    if not primary_href:
        raise RuntimeError("Fedora repository has no primary package metadata.")
    compressed = _fetch(base + primary_href, f"fedora-{FEDORA_RELEASE}-primary")
    if primary_checksum and primary_type == "sha256":
        if hashlib.sha256(compressed).hexdigest() != primary_checksum:
            raise RuntimeError("Fedora primary metadata checksum verification failed.")
    if primary_href.endswith(".gz"):
        xml_data = gzip.decompress(compressed)
    elif primary_href.endswith(".zst"):
        xml_data = _zstd_decompress(compressed)
    elif primary_href.endswith(".xml"):
        xml_data = compressed
    else:
        raise RuntimeError(f"Unsupported Fedora primary metadata format: {primary_href}")

    wanted = set(appstream)
    packages = {}
    package_ns = {"c": "http://linux.duke.edu/metadata/common"}
    for _, package in ET.iterparse(io.BytesIO(xml_data), events=("end",)):
        if package.tag.rsplit("}", 1)[-1] != "package":
            continue
        name_node = package.find("c:name", package_ns)
        name = (name_node.text or "").strip() if name_node is not None else ""
        if name in wanted:
            version = package.find("c:version", package_ns)
            location = package.find("c:location", package_ns)
            checksum = package.find("c:checksum", package_ns)
            if location is not None and location.attrib.get("href"):
                ver = ""
                if version is not None:
                    ver = "-".join(version.attrib.get(k, "") for k in ("ver", "rel")).strip("-")
                href = location.attrib["href"]
                packages[name] = {
                    "version": ver, "filename": href.rsplit("/", 1)[-1],
                    "download_url": base + href,
                    "sha256": checksum.text.strip() if checksum is not None and checksum.text else "",
                }
        package.clear()

    result = []
    for package, meta in appstream.items():
        repository_package = packages.get(package)
        if not repository_package:
            continue
        result.append(_application({
            **meta, **repository_package, "repo": "fedora",
        }, "Fedora", package))
    return result


def arch_packages():
    arch = _arch_name()
    result = []
    for repo in ("core", "extra"):
        database = _fetch(f"{ARCH_BASE}/{repo}/os/{arch}/{repo}.db",
                          f"arch-{arch}-{repo}.db")
        files_database = _fetch(f"{ARCH_BASE}/{repo}/os/{arch}/{repo}.files",
                                f"arch-{arch}-{repo}.files")
        packages = _arch_desc_records(database)
        desktop_dirs = _arch_desktop_directories(files_database)
        for item in packages:
            package_dir = f"{item['name']}-{item['version']}"
            if package_dir not in desktop_dirs:
                continue
            package_files = desktop_dirs[package_dir]
            desktop_files = package_files["desktop_files"]
            desktop_id = Path(desktop_files[0]).name
            item["appstream_metadata"] = package_files["has_metainfo"]
            app_id = desktop_id[:-8] if desktop_id.endswith(".desktop") else desktop_id
            item["repo"] = repo
            item["download_url"] = f"{ARCH_BASE}/{repo}/os/{arch}/{item['filename']}"
            item["app_id"] = app_id
            item["app_name"] = item["name"].replace("-", " ").title()
            item["category"] = _guess_category(item["name"], item["description"], item["groups"])
            result.append(_application(item, "Arch", item["name"]))
    return result


def _application(item, source, package):
    from core.models import Application
    return Application(
        app_id=item.get("app_id") or f"{source.lower()}:{package}",
        name=item.get("app_name") or item.get("name") or package,
        package_id=package, source=source, version=item.get("version", ""),
        description=item.get("description", ""), category=item.get("category", "Other"),
        remote=item.get("repo", ""), homepage=item.get("homepage") or item.get("url", ""),
        installed=False, trust="HTTPS repository metadata; signature verification pending",
        download_url=item.get("download_url", ""), checksum=item.get("sha256", ""),
        package_filename=item.get("filename", ""), icon_path=item.get("icon_path", ""),
        appstream_metadata=item.get("appstream_metadata", source == "Fedora"),
    )


def enrich_appstream_icons(applications, appstream):
    """Attach shared AppStream artwork; adopt full metadata for exact Arch desktop-ID matches."""
    from dataclasses import replace
    enriched = []
    for app in applications:
        candidates = [
            app.package_id.casefold(),
            app.name.casefold().replace(" ", "-"),
            app.app_id.casefold().removesuffix(".desktop").split(".")[-1],
        ]
        metadata = next((appstream[key] for key in candidates if key in appstream), None)
        if not metadata or not metadata.get("icon_path"):
            enriched.append(app)
            continue
        if app.source == "Arch" and app.app_id != metadata.get("app_id"):
            enriched.append(app)
            continue
        changes = {"icon_path": metadata["icon_path"]}
        if app.source == "Arch":
            changes.update(
                name=metadata["name"],
                description=metadata["description"] or app.description,
                category=metadata["category"],
                homepage=metadata["homepage"] or app.homepage,
                appstream_metadata=True,
            )
        enriched.append(replace(app, **changes))
    return enriched


def enrich_popularity(applications, scores):
    """Attach matching Arch community usage percentages to package records."""
    from dataclasses import replace
    enriched = []
    for app in applications:
        candidates = [
            app.package_id.casefold(),
            app.name.casefold().replace(" ", "-"),
            app.app_id.casefold().removesuffix(".desktop").split(".")[-1],
        ]
        score = next((scores[key] for key in candidates if key in scores), 0.0)
        enriched.append(replace(
            app, popularity=score,
            popularity_source="Arch community usage reports" if score else "",
        ))
    return enriched


def arch_popularity():
    """Fetch Arch's voluntary package-usage percentages, cached for 24 hours."""
    CACHE.mkdir(parents=True, exist_ok=True)
    cache_path = CACHE / "arch-popularity.json"
    if cache_path.exists() and time.time() - cache_path.stat().st_mtime < 86400:
        try:
            return json.loads(cache_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass

    def get_page(offset, limit):
        url = f"{PKGSTATS_API}?limit={limit}&offset={offset}"
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = json.loads(response.read().decode("utf-8"))
        return payload.get("packagePopularities", [])

    stale = {}
    if cache_path.exists():
        try:
            stale = json.loads(cache_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    try:
        request = urllib.request.Request(f"{PKGSTATS_API}?limit=1&offset=0",
                                         headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=30) as response:
            total = int(json.loads(response.read().decode("utf-8")).get("total", 0))
        limit = 1000
        offsets = list(range(0, total, limit))
        scores = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            futures = {pool.submit(get_page, offset, limit): offset for offset in offsets}
            for future in concurrent.futures.as_completed(futures):
                for item in future.result():
                    scores[item["name"].casefold()] = float(item.get("popularity", 0.0))
        cache_path.write_text(json.dumps(scores, separators=(",", ":")), encoding="utf-8")
        return scores
    except Exception:
        if stale:
            return stale
        raise


class RemoteFedoraBackend:
    name = "Fedora"

    def available(self):
        return True

    def list_applications(self):
        return fedora_packages()


class RemoteArchBackend:
    name = "Arch"

    def available(self):
        return True

    def list_applications(self):
        return arch_packages()
