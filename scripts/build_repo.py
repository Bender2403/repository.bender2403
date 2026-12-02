#!/usr/bin/env python3
"""Build the Kodi repository in the root and a compatibility GitHub Pages site."""
from pathlib import Path
from xml.etree import ElementTree as ET
import hashlib
import os
import base64
import json
import urllib.parse
import shutil
import tempfile
import uuid
import urllib.request
import zipfile

from zip_safety import UnsafeAddonZip, extract_addon_zip
from zip_intake import quarantine_and_report

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "addons"
SITE = ROOT / "_site"
RESERVED_ROOT_NAMES = {
    ".", "..", ".git", "addons", ".github", "arbeitsordner", "scripts", "_site", "_quarantine"
}

# ZIP intake is handled from arbeitsordner/eingang/ below.

if SITE.exists():
    shutil.rmtree(SITE)
SITE.mkdir(parents=True)

all_addons = []
generated_dirs = []


def validate_existing_package_target(addon_id: str) -> None:
    target = ROOT / addon_id
    if target.is_symlink() or (target.exists() and not target.is_dir()):
        raise UnsafeAddonZip(f"Ungültiges Veröffentlichungsziel: {target}")
    if not target.exists():
        return
    existing_xml = target / "addon.xml"
    if existing_xml.is_symlink() or not existing_xml.is_file():
        raise UnsafeAddonZip(f"Vorhandener Ausgabeordner ist kein passendes Add-on-Paket: {target}")
    try:
        existing_id = ET.parse(existing_xml).getroot().attrib.get("id")
    except (ET.ParseError, OSError) as exc:
        raise UnsafeAddonZip(f"Vorhandene Paket-Metadaten sind ungültig: {existing_xml}: {exc}") from exc
    if existing_id != addon_id:
        raise UnsafeAddonZip(f"Vorhandenes Paketverzeichnis gehört nicht zu {addon_id}: {target}")


for source in sorted(p for p in SOURCES.iterdir() if p.is_dir()):
    if source.is_symlink():
        raise SystemExit(f"Symlink als Add-on-Quellordner ist nicht erlaubt: {source}")
    addon_xml = source / "addon.xml"
    if addon_xml.is_symlink():
        raise SystemExit(f"Symlink als addon.xml ist nicht erlaubt: {addon_xml}")
    if not addon_xml.is_file():
        continue

    addon = ET.parse(addon_xml).getroot()
    addon_id = addon.attrib.get("id")
    version = addon.attrib.get("version")
    if not addon_id or not version:
        raise SystemExit(f"Ungültige addon.xml: {addon_xml}")
    if addon_id in RESERVED_ROOT_NAMES:
        raise SystemExit(f"Geschützter Repository-Pfad darf keine Add-on-ID sein: {addon_id}")
    if source.name != addon_id:
        raise SystemExit(f"Ordnername {source.name} stimmt nicht mit Add-on-ID {addon_id} überein")

    target = ROOT / addon_id
    try:
        validate_existing_package_target(addon_id)
    except UnsafeAddonZip as exc:
        raise SystemExit(str(exc)) from exc

    stage = Path(tempfile.mkdtemp(prefix=".addon-build-", dir=ROOT))
    backup = ROOT / f".{addon_id}.backup-{uuid.uuid4().hex}"
    moved_old = False
    try:
        files = []
        for file in sorted(source.rglob("*")):
            if file.is_symlink():
                raise SystemExit(f"Symlink im Add-on-Quellordner ist nicht erlaubt: {file}")
            if not file.is_file() or "__pycache__" in file.parts or file.suffix == ".pyc":
                continue
            relative = file.relative_to(source)
            destination = stage / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(file, destination)
            files.append((destination, Path(addon_id) / relative))

        archive = stage / f"{addon_id}-{version}.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
            for file, archive_name in files:
                zf.write(file, archive_name)

        if target.exists():
            os.replace(target, backup)
            moved_old = True
        try:
            os.replace(stage, target)
        except Exception:
            if moved_old and backup.exists():
                os.replace(backup, target)
                moved_old = False
            raise
        if moved_old:
            shutil.rmtree(backup)
            moved_old = False
        # The staging directory has been renamed to the final target.
        archive = target / archive.name
    finally:
        if stage.exists():
            shutil.rmtree(stage, ignore_errors=True)
        if moved_old and backup.exists() and not target.exists():
            os.replace(backup, target)
        elif backup.exists():
            shutil.rmtree(backup, ignore_errors=True)

    legacy_zip_dir = SITE / "zips" / addon_id
    legacy_zip_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(archive, legacy_zip_dir / archive.name)

    all_addons.append(ET.tostring(addon, encoding="unicode"))
    generated_dirs.append(addon_id)


# Process ZIP files supplied through the repository's inbox. Invalid archives
# are quarantined individually; one bad ZIP must not stop the remaining files.
INBOX = ROOT / "arbeitsordner" / "eingang"
QUARANTINE = ROOT / "arbeitsordner" / "quarantaene"
PROCESSED = ROOT / "arbeitsordner" / "verarbeitet"
INBOX.mkdir(parents=True, exist_ok=True)
QUARANTINE.mkdir(parents=True, exist_ok=True)
if PROCESSED.is_symlink():
    raise SystemExit(f"Symlink als Archivordner ist nicht erlaubt: {PROCESSED}")
PROCESSED.mkdir(parents=True, exist_ok=True)

source_ids = set(generated_dirs)


def inspect_archive_bytes(archive_bytes: bytes) -> tuple[str, str]:
    """Read and fully validate one Kodi add-on ZIP."""
    if len(archive_bytes) > 50 * 1024 * 1024:
        raise UnsafeAddonZip("Komprimierte ZIP-Datei überschreitet 50 MiB")
    from io import BytesIO
    from zip_safety import inspect_addon_zip

    with zipfile.ZipFile(BytesIO(archive_bytes)) as archive:
        addon_xml_files = [
            info for info in archive.infolist()
            if info.filename.rstrip("/").split("/")[-1].lower() == "addon.xml"
            and not info.is_dir()
        ]
        if len(addon_xml_files) != 1:
            raise UnsafeAddonZip("ZIP muss genau eine addon.xml enthalten")
        root = ET.fromstring(archive.read(addon_xml_files[0]))
        addon_id, version = root.attrib.get("id"), root.attrib.get("version")
        if not addon_id or not version:
            raise UnsafeAddonZip("addon.xml enthält keine Add-on-ID oder Version")
        if addon_id in RESERVED_ROOT_NAMES:
            raise UnsafeAddonZip(f"Geschützter Repository-Pfad darf keine Add-on-ID sein: {addon_id}")
        validate_existing_package_target(addon_id)
        inspect_addon_zip(archive, addon_id, version)
        return addon_id, version


# The processed archive folder is the persistent source of ZIP-imported add-ons.
# Validate all existing archives first so every build republishes them.
processed_archives = []
existing_processed_ids = {}
for processed_path in sorted(PROCESSED.glob("*.zip")):
    if processed_path.is_symlink():
        raise SystemExit(f"Symlink im Archivordner ist nicht erlaubt: {processed_path}")
    try:
        archive_bytes = processed_path.read_bytes()
        addon_id, version = inspect_archive_bytes(archive_bytes)
    except (OSError, ValueError, ET.ParseError, UnicodeError, zipfile.BadZipFile, RuntimeError) as exc:
        raise SystemExit(
            f"Archiv in verarbeitet/ ist ungültig und bleibt erhalten: {processed_path.name}: {exc}"
        ) from exc
    if addon_id in source_ids:
        raise SystemExit(
            f"Add-on-ID {addon_id} ist gleichzeitig in addons/ und verarbeitet/ vorhanden"
        )
    if addon_id in existing_processed_ids:
        raise SystemExit(
            f"Doppelte Add-on-ID {addon_id} in verarbeitet/: "
            f"{existing_processed_ids[addon_id].name} und {processed_path.name}"
        )
    existing_processed_ids[addon_id] = processed_path
    processed_archives.append((processed_path, archive_bytes, addon_id, version))


# Validate new ZIPs individually. Invalid input is quarantined; valid archives
# are moved to verarbeitet/ and then handled by the same persistent build path.
incoming = []
for zip_path in sorted(INBOX.glob("*.zip")):
    addon_id = None
    try:
        if zip_path.is_symlink():
            raise UnsafeAddonZip("Symlink als Eingangs-ZIP ist nicht erlaubt")
        archive_bytes = zip_path.read_bytes()
        addon_id, version = inspect_archive_bytes(archive_bytes)
        processed_target = PROCESSED / zip_path.name
        if processed_target.is_symlink() or processed_target.exists():
            raise UnsafeAddonZip(f"Archivname existiert bereits in verarbeitet/: {zip_path.name}")
        incoming.append((zip_path, archive_bytes, addon_id, version))
    except (OSError, ValueError, ET.ParseError, UnicodeError, zipfile.BadZipFile, RuntimeError) as exc:
        try:
            report = quarantine_and_report(zip_path, QUARANTINE, addon_id, exc)
            print(f"QUARANTÄNE: {zip_path.name}; Fehlerbericht: {report.name}")
        except OSError as report_error:
            print(f"QUARANTÄNE-FEHLER: {zip_path.name}: Fehlerbericht konnte nicht sicher erstellt werden: {report_error}")


# Reject every incoming archive involved in an ID collision with another new
# ZIP, an existing processed archive, or a source add-on.
from collections import Counter
counts = Counter(item[2] for item in incoming)
colliding = {addon_id for addon_id, count in counts.items() if count > 1}
colliding.update(set(counts) & source_ids)
colliding.update(set(counts) & set(existing_processed_ids))

for zip_path, archive_bytes, addon_id, version in incoming:
    if addon_id in colliding:
        try:
            report = quarantine_and_report(
                zip_path, QUARANTINE, addon_id,
                f"Doppelte Add-on-ID {addon_id}: Konflikt mit anderem Eingangs-ZIP, "
                "einem Archiv unter verarbeitet/ oder einem Quellordner unter addons/"
            )
            print(f"QUARANTÄNE: {zip_path.name}; Fehlerbericht: {report.name}")
        except OSError as report_error:
            print(f"QUARANTÄNE-FEHLER: {zip_path.name}: Fehlerbericht konnte nicht sicher erstellt werden: {report_error}")
        continue

    processed_path = PROCESSED / zip_path.name
    try:
        shutil.move(str(zip_path), str(processed_path))
    except OSError as exc:
        raise SystemExit(
            f"Gültiges ZIP konnte nicht nach verarbeitet/ verschoben werden: {zip_path.name}: {exc}"
        ) from exc
    processed_archives.append((processed_path, archive_bytes, addon_id, version))
    existing_processed_ids[addon_id] = processed_path
    print(f"ZIP archiviert: {zip_path.name} -> verarbeitet/")


# Rebuild all ZIP-imported add-ons from the retained original archives on every
# run. This keeps them published until their archive is actually deleted.
processed_ids = set()
for processed_path, archive_bytes, addon_id, version in sorted(
    processed_archives, key=lambda item: item[0].name
):
    if addon_id in processed_ids or addon_id in source_ids:
        raise SystemExit(f"Doppelte Add-on-ID beim Repository-Build: {addon_id}")
    try:
        addon_xml = extract_addon_zip(archive_bytes, ROOT, addon_id, version)
        from fanart_metadata import apply_fanart_metadata_override
        version, addon_xml = apply_fanart_metadata_override(
            addon_id, ROOT / addon_id, version
        )
    except (ValueError, zipfile.BadZipFile, RuntimeError, OSError) as exc:
        raise SystemExit(
            f"Archiv in verarbeitet/ konnte nicht veröffentlicht werden: {processed_path.name}: {exc}"
        ) from exc

    archive_name = f"{addon_id}-{version}.zip"
    published_zip = ROOT / addon_id / archive_name
    legacy_zip_dir = SITE / "zips" / addon_id
    legacy_zip_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(published_zip, legacy_zip_dir / archive_name)

    all_addons.append(addon_xml)
    generated_dirs.append(addon_id)
    processed_ids.add(addon_id)
    print(f"ZIP veröffentlicht: {processed_path.name} -> {addon_id} {version}")


if not all_addons:
    raise SystemExit("Keine Add-ons in addons/ gefunden.")

xml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<addons>\n'
xml += "\n".join(all_addons) + "\n</addons>\n"
xml_bytes = xml.encode("utf-8")
digest = hashlib.md5(xml_bytes).hexdigest()

(ROOT / "addons.xml").write_bytes(xml_bytes)
(ROOT / "addons.xml.md5").write_text(digest, encoding="ascii")
(SITE / "addons.xml").write_bytes(xml_bytes)
(SITE / "addons.xml.md5").write_text(digest, encoding="ascii")
(SITE / "index.html").write_text(
    "<!doctype html><html lang='de'><meta charset='utf-8'>"
    "<title>Bender2403 Kodi-Repository</title>"
    "<h1>Bender2403 Kodi-Repository</h1>"
    "<p>Kodi-Repository-Metadaten und ZIP-Dateien.</p></html>",
    encoding="utf-8",
)

(ROOT / "generated-addon-dirs.txt").write_text("\n".join(generated_dirs) + "\n", encoding="utf-8")
print(f"Repository gebaut: {len(all_addons)} Add-on(s): {', '.join(generated_dirs)}")
