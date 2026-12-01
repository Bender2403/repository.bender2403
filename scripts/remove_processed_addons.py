#!/usr/bin/env python3
"""Remove published Kodi add-ons when their archived intake ZIP is deleted."""
from __future__ import annotations

import argparse
from io import BytesIO
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path, PurePosixPath
from xml.etree import ElementTree as ET

from zip_safety import MAX_ARCHIVE_SIZE, UnsafeAddonZip, inspect_addon_zip

ROOT = Path(__file__).resolve().parents[1]
PROCESSED_RELATIVE = PurePosixPath("arbeitsordner/verarbeitet")
PROTECTED_ADDON_IDS = {"repository.bender2403"}
RESERVED_ROOT_NAMES = {
    ".", "..", ".git", "addons", ".github", "arbeitsordner", "scripts", "_site", "_quarantine"
}
ADDON_ID_RE = re.compile(r"[A-Za-z0-9._-]+$")
VERSION_RE = re.compile(r"[0-9A-Za-z.+_-]+$")


def _git(root: Path, *args: str) -> bytes:
    result = subprocess.run(
        ["git", *args],
        cwd=root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if result.returncode:
        message = result.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"Git-Befehl fehlgeschlagen ({' '.join(args)}): {message}")
    return result.stdout


def _deleted_processed_zip_paths(root: Path, before: str, after: str) -> list[str]:
    output = _git(
        root, "diff", "--no-renames", "--name-only", "--diff-filter=D", "-z",
        before, after, "--", PROCESSED_RELATIVE.as_posix()
    )
    paths = []
    for raw_path in output.split(bytes([0])):
        if not raw_path:
            continue
        path = raw_path.decode("utf-8", errors="strict")
        candidate = PurePosixPath(path)
        if (
            candidate.parent == PROCESSED_RELATIVE
            and candidate.suffix.lower() == ".zip"
            and len(candidate.parts) == 3
        ):
            paths.append(path)
    return sorted(set(paths))


def _addon_id_from_archive(archive_bytes: bytes) -> str:
    if len(archive_bytes) > MAX_ARCHIVE_SIZE:
        raise UnsafeAddonZip("Archiv überschreitet die maximale ZIP-Größe")
    try:
        with zipfile.ZipFile(BytesIO(archive_bytes)) as archive:
            addon_xml = [
                info for info in archive.infolist()
                if not info.is_dir()
                and PurePosixPath(info.filename).name.lower() == "addon.xml"
            ]
            if len(addon_xml) != 1:
                raise UnsafeAddonZip("Archiv muss genau eine addon.xml enthalten")
            root = ET.fromstring(archive.read(addon_xml[0]))
            if root.tag != "addon":
                raise UnsafeAddonZip("addon.xml hat kein <addon>-Wurzelelement")
            addon_id = root.attrib.get("id", "")
            version = root.attrib.get("version", "")
            if not ADDON_ID_RE.fullmatch(addon_id):
                raise UnsafeAddonZip(f"Ungültige Add-on-ID in Archiv: {addon_id!r}")
            if not VERSION_RE.fullmatch(version):
                raise UnsafeAddonZip(f"Ungültige Add-on-Version in Archiv: {version!r}")
            if addon_id in RESERVED_ROOT_NAMES:
                raise UnsafeAddonZip(f"Geschützter Repository-Pfad als Add-on-ID: {addon_id}")
            if addon_id in PROTECTED_ADDON_IDS:
                raise UnsafeAddonZip(f"Das Repository-Add-on {addon_id} darf nicht entfernt werden")
            inspect_addon_zip(archive, addon_id, version)
            return addon_id
    except (zipfile.BadZipFile, ET.ParseError, OSError, RuntimeError) as exc:
        if isinstance(exc, UnsafeAddonZip):
            raise
        raise UnsafeAddonZip(f"Archiv kann nicht sicher geprüft werden: {exc}") from exc


def _verify_addon_directory(path: Path, addon_id: str) -> bool:
    if path.is_symlink():
        raise RuntimeError(f"Symlink wird nicht gelöscht: {path}")
    if not path.exists():
        return False
    if not path.is_dir():
        raise RuntimeError(f"Add-on-Ziel ist kein Verzeichnis: {path}")
    addon_xml = path / "addon.xml"
    if addon_xml.is_symlink() or not addon_xml.is_file():
        raise RuntimeError(f"Add-on-Verzeichnis besitzt keine sichere addon.xml: {path}")
    try:
        root = ET.parse(addon_xml).getroot()
    except (ET.ParseError, OSError) as exc:
        raise RuntimeError(f"addon.xml kann nicht geprüft werden: {addon_xml}: {exc}") from exc
    if root.tag != "addon" or root.attrib.get("id") != addon_id:
        raise RuntimeError(f"Add-on-ID im Verzeichnis stimmt nicht mit Archiv überein: {path}")
    return True


def process_deleted_archives(
    root: Path,
    before: str,
    after: str,
    output_file: Path | None = None,
) -> list[str]:
    """Apply deletions found between two commits; fail closed on ambiguity."""
    root = Path(root).resolve()
    if not before or set(before) == {"0"}:
        removed: list[str] = []
    else:
        deleted_paths = _deleted_processed_zip_paths(root, before, after)
        removed = []
        for relative_path in deleted_paths:
            archive_bytes = _git(root, "show", f"{before}:{relative_path}")
            addon_id = _addon_id_from_archive(archive_bytes)
            if addon_id in removed:
                continue

            source = root / "addons" / addon_id
            published = root / addon_id
            source_exists = _verify_addon_directory(source, addon_id)
            published_exists = _verify_addon_directory(published, addon_id)
            if not source_exists and not published_exists:
                print(f"Keine vorhandene Veröffentlichung für {addon_id}; nichts zu entfernen.")
                continue

            # Remove only the two exact, ID-verified directories.
            if source_exists:
                shutil.rmtree(source)
            if published_exists:
                shutil.rmtree(published)
            removed.append(addon_id)
            print(f"Add-on entfernt: {addon_id} (Archiv gelöscht: {relative_path})")

    destination = Path(output_file) if output_file else root / "removed-addon-dirs.txt"
    if not destination.is_absolute():
        destination = root / destination
    destination.write_text("".join(addon_id + chr(10) for addon_id in removed), encoding="utf-8")
    return removed


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Entfernt Add-ons, deren Archiv-ZIP aus arbeitsordner/verarbeitet/ gelöscht wurde."
    )
    parser.add_argument("--before", default="", help="Vorheriger Commit des Push-Events")
    parser.add_argument("--after", default="", help="Aktueller Commit des Push-Events")
    parser.add_argument("--output", default="removed-addon-dirs.txt")
    args = parser.parse_args()
    try:
        removed = process_deleted_archives(ROOT, args.before, args.after, Path(args.output))
        print(f"Entfernte Add-ons: {len(removed)}")
        return 0
    except Exception as exc:
        print(f"FEHLER bei der Verarbeitung gelöschter Archive: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
