#!/usr/bin/env python3
"""Stage generated Kodi repository files, including tracked deletions safely."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ADDON_ID_RE = re.compile(r"[A-Za-z0-9._-]+")
RESERVED_ROOT_NAMES = {
    ".", "..", ".git", "addons", ".github", "arbeitsordner",
    "scripts", "_site", "_quarantine",
}
PROTECTED_ADDON_IDS = {"repository.bender2403"}


def _git(root: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        ["git", *args],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if check and result.returncode:
        raise RuntimeError(
            f"Git-Befehl fehlgeschlagen ({' '.join(args)}): {result.stderr.strip()}"
        )
    return result


def _read_ids(root: Path, filename: str) -> list[str]:
    path = root / filename
    if not path.is_file() or path.is_symlink():
        raise RuntimeError(f"Erwartete Build-Datei fehlt oder ist unsicher: {path}")
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _validate_addon_id(addon_id: str, *, allow_protected: bool = False) -> None:
    if (
        not ADDON_ID_RE.fullmatch(addon_id)
        or addon_id in RESERVED_ROOT_NAMES
        or (not allow_protected and addon_id in PROTECTED_ADDON_IDS)
    ):
        raise RuntimeError(f"Ungültige oder geschützte Add-on-ID: {addon_id!r}")


def _has_tracked_path(root: Path, path: str) -> bool:
    result = _git(root, "ls-files", "--error-unmatch", "--", path, check=False)
    return result.returncode == 0 and bool(result.stdout.strip())


def stage_repository_outputs(root: Path) -> None:
    """Stage build outputs and only those removed paths that Git tracks."""
    root = Path(root).resolve()

    _git(root, "add", "-A", "--", "addons.xml", "addons.xml.md5", "arbeitsordner")

    for addon_id in _read_ids(root, "removed-addon-dirs.txt"):
        _validate_addon_id(addon_id)
        for candidate in (f"addons/{addon_id}", addon_id):
            # A removed directory may no longer exist in the working tree.
            # Check the index so tracked deletions are staged, while paths that
            # never existed (for example addons/repository.xvault) are skipped.
            if _has_tracked_path(root, candidate):
                _git(root, "add", "-A", "--", candidate)

    for addon_id in _read_ids(root, "generated-addon-dirs.txt"):
        _validate_addon_id(addon_id, allow_protected=True)
        generated = root / addon_id
        if generated.is_symlink() or not generated.is_dir():
            raise RuntimeError(f"Generierter Add-on-Ordner fehlt oder ist unsicher: {generated}")
        _git(root, "add", "-A", "--", addon_id)


def main() -> int:
    try:
        stage_repository_outputs(Path.cwd())
        print("Generierte Repository-Dateien und vorhandene Add-on-Pfade wurden vorgemerkt.")
        return 0
    except Exception as exc:
        print(f"FEHLER beim Vormerken der Repository-Dateien: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
