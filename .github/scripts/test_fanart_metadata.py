from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from fanart_metadata import apply_fanart_metadata_override


class FanartMetadataTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def make_package(self, addon_id: str, version: str, fanart: str | None) -> Path:
        package = self.root / addon_id
        package.mkdir()
        assets = '<assets><icon>icon.png</icon>'
        if fanart is not None:
            assets += f'<fanart>{fanart}</fanart>'
        assets += '</assets>'
        (package / "addon.xml").write_text(
            f'<addon id="{addon_id}" version="{version}">'
            f'<extension point="xbmc.addon.metadata">{assets}<news /></extension></addon>',
            encoding="utf-8",
        )
        (package / "icon.png").write_bytes(b"icon")
        if addon_id == "repository.kus.allinone":
            (package / "resources").mkdir()
            (package / "resources" / "fanart.jpg").write_bytes(b"fanart-jpeg")
        with zipfile.ZipFile(package / f"{addon_id}-{version}.zip", "w") as archive:
            archive.write(package / "addon.xml", f"{addon_id}/addon.xml")
            archive.write(package / "icon.png", f"{addon_id}/icon.png")
            if fanart is not None and (package / fanart).is_file():
                archive.write(package / fanart, f"{addon_id}/{fanart}")
        return package

    def test_kus_points_to_existing_jpeg_and_bumps_version_in_package_zip(self) -> None:
        addon_id = "repository.kus.allinone"
        package = self.make_package(addon_id, "3.8", "resources/fanart.png")
        version, xml = apply_fanart_metadata_override(addon_id, package, "3.8")
        root = ET.fromstring(xml)
        self.assertEqual(version, "3.9")
        self.assertEqual(root.attrib["version"], "3.9")
        self.assertEqual(root.findtext("./extension[@point='xbmc.addon.metadata']/assets/fanart"),
                         "resources/fanart.jpg")
        self.assertTrue((package / "resources" / "fanart.jpg").is_file())
        self.assertFalse((package / f"{addon_id}-3.8.zip").exists())
        with zipfile.ZipFile(package / f"{addon_id}-3.9.zip") as archive:
            packed_xml = ET.fromstring(archive.read(f"{addon_id}/addon.xml"))
            self.assertEqual(packed_xml.attrib["version"], "3.9")
            self.assertEqual(
                packed_xml.findtext("./extension[@point='xbmc.addon.metadata']/assets/fanart"),
                "resources/fanart.jpg",
            )
            self.assertIn(f"{addon_id}/resources/fanart.jpg", archive.namelist())

    def test_slyguy_removes_missing_fanart_reference_and_bumps_version(self) -> None:
        addon_id = "repository.slyguy"
        package = self.make_package(addon_id, "0.0.9", "fanart.jpg")
        version, xml = apply_fanart_metadata_override(addon_id, package, "0.0.9")
        root = ET.fromstring(xml)
        self.assertEqual(version, "0.0.10")
        self.assertIsNone(root.find("./extension[@point='xbmc.addon.metadata']/assets/fanart"))
        self.assertFalse((package / "fanart.jpg").exists())
        with zipfile.ZipFile(package / f"{addon_id}-0.0.10.zip") as archive:
            packed_xml = ET.fromstring(archive.read(f"{addon_id}/addon.xml"))
            self.assertIsNone(
                packed_xml.find("./extension[@point='xbmc.addon.metadata']/assets/fanart")
            )

    def test_unexpected_source_version_fails_closed(self) -> None:
        addon_id = "repository.kus.allinone"
        package = self.make_package(addon_id, "3.8", "resources/fanart.png")
        with self.assertRaisesRegex(ValueError, "Unerwartete Quellversion"):
            apply_fanart_metadata_override(addon_id, package, "3.9")

    def test_missing_kus_fanart_fails_without_replacing_archive(self) -> None:
        addon_id = "repository.kus.allinone"
        package = self.make_package(addon_id, "3.8", "resources/fanart.png")
        (package / "resources" / "fanart.jpg").unlink()
        old_archive = package / f"{addon_id}-3.8.zip"
        with self.assertRaisesRegex(ValueError, "Fanart-Datei fehlt"):
            apply_fanart_metadata_override(addon_id, package, "3.8")
        self.assertTrue(old_archive.is_file())


if __name__ == "__main__":
    unittest.main()
