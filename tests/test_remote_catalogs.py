import io
import tarfile
import unittest

from backends.remote_repos import (
    _arch_desc_records, _arch_desktop_directories, _application,
    _parse_fedora_appstream, enrich_appstream_icons, enrich_popularity,
)
from core.models import Application
from core.operations import download_command
from core.downloads import download_package


class RemoteCatalogTests(unittest.TestCase):
    def test_arch_sync_database_desc_parser(self):
        content = ("%NAME%\nfirefox\n\n%VERSION%\n145.0-1\n\n%DESC%\nWeb browser\n\n"
                   "%FILENAME%\nfirefox-145.0-1-x86_64.pkg.tar.zst\n\n%SHA256SUM%\n" + "a" * 64 + "\n")
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
            info = tarfile.TarInfo("firefox-145.0-1/desc")
            raw = content.encode()
            info.size = len(raw)
            archive.addfile(info, io.BytesIO(raw))
        records = _arch_desc_records(buffer.getvalue())
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["name"], "firefox")
        self.assertEqual(records[0]["filename"], "firefox-145.0-1-x86_64.pkg.tar.zst")

    def test_arch_catalog_only_accepts_packages_with_desktop_launchers(self):
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
            raw = ("%FILES%\nusr/\nusr/share/applications/firefox.desktop\n"
                   "usr/share/metainfo/org.mozilla.firefox.metainfo.xml\n").encode()
            info = tarfile.TarInfo("firefox-145.0-1/files")
            info.size = len(raw)
            archive.addfile(info, io.BytesIO(raw))
            raw = ("%FILES%\nusr/bin/libfoo\n").encode()
            info = tarfile.TarInfo("libfoo-1.0-1/files")
            info.size = len(raw)
            archive.addfile(info, io.BytesIO(raw))
            raw = ("%FILES%\nusr/share/applications/terminal.desktop\n").encode()
            info = tarfile.TarInfo("terminal-1.0-1/files")
            info.size = len(raw)
            archive.addfile(info, io.BytesIO(raw))
        result = _arch_desktop_directories(buffer.getvalue())
        self.assertIn("firefox-145.0-1", result)
        self.assertTrue(result["firefox-145.0-1"]["has_metainfo"])
        self.assertFalse(result["terminal-1.0-1"]["has_metainfo"])
        self.assertNotIn("libfoo-1.0-1", result)

    def test_fedora_appstream_parser_only_returns_desktop_apps(self):
        xml = b"""<components>
          <component type="desktop"><id>org.mozilla.firefox.desktop</id>
            <pkgname>firefox</pkgname><name>Firefox</name><summary>Web Browser</summary>
            <categories><category>Network</category></categories>
            <icon type="cached">firefox.png</icon>
            <url type="homepage">https://www.mozilla.org</url>
          </component>
          <component type="generic"><id>libfoo</id><pkgname>libfoo</pkgname>
            <name>Library</name><summary>Shared library</summary>
          </component>
        </components>"""
        apps = _parse_fedora_appstream(xml)
        self.assertEqual(list(apps), ["firefox"])
        self.assertEqual(apps["firefox"]["name"], "Firefox")
        self.assertEqual(apps["firefox"]["category"], "Internet")
        self.assertEqual(apps["firefox"]["icon"], "firefox.png")

    def test_remote_application_has_download_metadata(self):
        app = _application({
            "name": "Firefox", "app_id": "org.mozilla.firefox.desktop",
            "version": "145", "filename": "firefox.rpm",
            "download_url": "https://example.invalid/firefox.rpm", "sha256": "b" * 64,
            "repo": "fedora",
        }, "Fedora", "firefox")
        self.assertEqual(app.source, "Fedora")
        self.assertEqual(app.package_id, "firefox")
        self.assertEqual(app.checksum, "b" * 64)
        self.assertEqual(app.package_filename, "firefox.rpm")

    def test_appstream_icon_enrichment_uses_package_metadata(self):
        app = Application(app_id="org.mozilla.firefox.desktop", name="Firefox",
                          package_id="firefox", source="Arch")
        enriched = enrich_appstream_icons([app], {
            "firefox": {
                "app_id": "org.mozilla.firefox.desktop", "name": "Mozilla Firefox",
                "description": "Browse the web", "category": "Internet",
                "homepage": "https://www.mozilla.org", "icon_path": "/cache/firefox.png",
            }
        })[0]
        self.assertEqual(enriched.icon_path, "/cache/firefox.png")
        self.assertEqual(enriched.name, "Mozilla Firefox")
        self.assertEqual(enriched.category, "Internet")

    def test_popularity_enrichment_matches_package_and_application_id(self):
        apps = [
            Application(app_id="org.mozilla.firefox", name="Firefox",
                        package_id="org.mozilla.firefox", source="Flatpak"),
            Application(app_id="firefox.desktop", name="Firefox",
                        package_id="firefox", source="APT"),
        ]
        enriched = enrich_popularity(apps, {"firefox": 69.78})
        self.assertEqual([app.popularity for app in enriched], [69.78, 69.78])
        self.assertTrue(all(app.popularity_source for app in enriched))

    def test_download_command_only_accepts_https_and_filename(self):
        app = Application(
            app_id="arch:firefox", name="firefox", package_id="firefox",
            source="Arch", download_url="https://example.invalid/firefox.pkg.tar.zst",
            package_filename="firefox.pkg.tar.zst", checksum="c" * 64,
        )
        program, args = download_command(app)
        self.assertTrue(args[0].endswith("/core/downloads.py"))
        self.assertEqual(args[-1], "firefox.pkg.tar.zst")
        with self.assertRaises(ValueError):
            download_command(Application(
                app_id="x", name="x", package_id="x", source="Arch",
                download_url="http://example.invalid/x", package_filename="x",
            ))
        with self.assertRaises(ValueError):
            download_package("https://example.invalid/x", "", "../escape")


if __name__ == "__main__":
    unittest.main()
