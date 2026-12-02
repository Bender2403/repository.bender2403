"""Apply small, explicit metadata fixes to imported repository add-ons.

The retained third-party ZIPs remain untouched. Fixes are applied to the extracted
publication copy and its rebuilt installable ZIP on every repository build.
"""
from __future__ import annotations

import os
import tempfile
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET


FANART_METADATA_OVERRIDES = {
    "repository.kus.allinone": {
        "source_version": "3.8",
        "published_version": "3.9",
        "fanart": "resources/fanart.jpg",
        "news": "v3.9 - Corrected the fanart asset path.",
    },
    "repository.slyguy": {
        "source_version": "0.0.9",
        "published_version": "0.0.10",
        "fanart": None,
        "news": "v0.0.10 - Removed the reference to unavailable fanart artwork.",
    },
}


def apply_fanart_metadata_override(
    addon_id: str, package_dir: Path, source_version: str
) -> tuple[str, str]:
    """Fix fanart metadata, bump the published version and rebuild its ZIP.

    Returns (published_version, serialized_addon_xml). Unlisted add-ons are
    returned unchanged. The original archive in verarbeitet/ is never touched.
    """
    override = FANART_METADATA_OVERRIDES.get(addon_id)
    addon_xml_path = Path(package_dir) / "addon.xml"
    if override is None:
        root = ET.parse(addon_xml_path).getroot()
        return source_version, ET.tostring(root, encoding="unicode")

    if source_version != override["source_version"]:
        raise ValueError(
            f"Unerwartete Quellversion für {addon_id}: {source_version}; "
            f"erwartet {override['source_version']}. Metadatenkorrektur prüfen."
        )

    package_dir = Path(package_dir)
    root = ET.parse(addon_xml_path).getroot()
    if root.attrib.get("id") != addon_id or root.attrib.get("version") != source_version:
        raise ValueError(f"addon.xml passt nicht zur erwarteten Quelle {addon_id} {source_version}")

    metadata = root.find("./extension[@point='xbmc.addon.metadata']")
    if metadata is None:
        raise ValueError(f"Metadaten-Extension fehlt: {addon_id}")
    assets = metadata.find("assets")
    if assets is None:
        assets = ET.SubElement(metadata, "assets")

    fanart = assets.find("fanart")
    fanart_path = override["fanart"]
    if fanart_path:
        if not (package_dir / fanart_path).is_file():
            raise ValueError(f"Fanart-Datei fehlt für {addon_id}: {fanart_path}")
        if fanart is None:
            fanart = ET.SubElement(assets, "fanart")
        fanart.text = fanart_path
    elif fanart is not None:
        assets.remove(fanart)

    root.attrib["version"] = override["published_version"]
    news = metadata.find("news")
    if news is None:
        news = ET.SubElement(metadata, "news")
    news.text = override["news"]

    old_archive = package_dir / f"{addon_id}-{source_version}.zip"
    new_archive = package_dir / f"{addon_id}-{override['published_version']}.zip"
    if not old_archive.is_file():
        raise ValueError(f"Original-Paket-ZIP fehlt: {old_archive.name}")

    # Write the corrected manifest before rebuilding the installable package.
    ET.ElementTree(root).write(
        addon_xml_path, encoding="utf-8", xml_declaration=True
    )

    fd, temporary_name = tempfile.mkstemp(
        prefix=".fanart-fix-", suffix=".zip", dir=package_dir
    )
    os.close(fd)
    temporary_archive = Path(temporary_name)
    try:
        with zipfile.ZipFile(temporary_archive, "w", zipfile.ZIP_DEFLATED) as output:
            for file_path in sorted(package_dir.rglob("*")):
                if not file_path.is_file() or file_path in (old_archive, temporary_archive):
                    continue
                relative = file_path.relative_to(package_dir).as_posix()
                output.write(file_path, f"{addon_id}/{relative}")
        os.replace(temporary_archive, new_archive)
    finally:
        if temporary_archive.exists():
            temporary_archive.unlink()

    old_archive.unlink()
    return override["published_version"], ET.tostring(root, encoding="unicode")
