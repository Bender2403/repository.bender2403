from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
import sys

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(ROOT / "scripts"))

from remove_processed_addons import process_deleted_archives


def make_archive(path: Path, addon_id: str, version: str = "1.0.0") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            f"{addon_id}/addon.xml",
            f'<addon id="{addon_id}" version="{version}" name="Test"/>',
        )
        archive.writestr(f"{addon_id}/default.py", "pass")


def git(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=root, check=True, capture_output=True, text=True
    )
    return result.stdout.strip()


def write_addon_directory(path: Path, addon_id: str) -> None:
    path.mkdir(parents=True)
    (path / "addon.xml").write_text(
        f'<addon id="{addon_id}" version="1.0.0" name="Test"/>',
        encoding="utf-8",
    )


class ProcessedArchiveDeletionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        git(self.root, "init")
        git(self.root, "config", "user.name", "Test")
        git(self.root, "config", "user.email", "test@example.invalid")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def commit(self, message: str) -> str:
        git(self.root, "add", "-A")
        git(self.root, "commit", "-m", message)
        return git(self.root, "rev-parse", "HEAD")

    def test_deleting_processed_zip_removes_only_matching_addon(self) -> None:
        scripts = self.root / "scripts"
        scripts.mkdir()
        for name in ("build_repo.py", "zip_safety.py", "zip_intake.py"):
            shutil.copy2(SCRIPTS / name, scripts / name)

        addon_id = "plugin.video.sample"
        archive = self.root / "arbeitsordner" / "verarbeitet" / "sample.zip"
        make_archive(archive, addon_id)
        write_addon_directory(self.root / "addons" / addon_id, addon_id)
        write_addon_directory(self.root / addon_id, addon_id)
        write_addon_directory(self.root / "addons" / "repository.bender2403", "repository.bender2403")
        write_addon_directory(self.root / "repository.bender2403", "repository.bender2403")
        before = self.commit("initial")

        archive.unlink()
        after = self.commit("delete processed zip")
        output = self.root / "removed-addon-dirs.txt"

        removed = process_deleted_archives(self.root, before, after, output)

        self.assertEqual(removed, [addon_id])
        self.assertFalse((self.root / "addons" / addon_id).exists())
        self.assertFalse((self.root / addon_id).exists())
        self.assertTrue((self.root / "addons" / "repository.bender2403").is_dir())
        self.assertTrue((self.root / "repository.bender2403").is_dir())
        self.assertEqual(output.read_text(encoding="utf-8"), addon_id + chr(10))

        build = subprocess.run(
            [sys.executable, str(scripts / "build_repo.py")],
            cwd=self.root, capture_output=True, text=True, check=False,
        )
        self.assertEqual(build.returncode, 0, msg=build.stdout + build.stderr)
        addon_ids = [item.attrib["id"] for item in ET.parse(self.root / "addons.xml").getroot()]
        self.assertEqual(addon_ids, ["repository.bender2403"])

    def test_non_zip_deletion_does_not_remove_an_addon(self) -> None:
        addon_id = "plugin.video.sample"
        processed = self.root / "arbeitsordner" / "verarbeitet"
        processed.mkdir(parents=True)
        note = processed / "notes.txt"
        note.write_text("keep", encoding="utf-8")
        write_addon_directory(self.root / "addons" / addon_id, addon_id)
        before = self.commit("initial")
        note.unlink()
        after = self.commit("delete note")

        removed = process_deleted_archives(self.root, before, after)

        self.assertEqual(removed, [])
        self.assertTrue((self.root / "addons" / addon_id).is_dir())

    def test_invalid_deleted_zip_fails_closed(self) -> None:
        addon_id = "plugin.video.sample"
        archive = self.root / "arbeitsordner" / "verarbeitet" / "sample.zip"
        archive.parent.mkdir(parents=True)
        archive.write_bytes(b"not a zip")
        write_addon_directory(self.root / "addons" / addon_id, addon_id)
        before = self.commit("initial")
        archive.unlink()
        after = self.commit("delete invalid zip")

        with self.assertRaises(Exception):
            process_deleted_archives(self.root, before, after)

        self.assertTrue((self.root / "addons" / addon_id).is_dir())

    def test_dot_path_addon_id_is_rejected(self) -> None:
        archive = self.root / "arbeitsordner" / "verarbeitet" / "parent.zip"
        make_archive(archive, "..")
        addon = self.root / "addons" / "sample"
        write_addon_directory(addon, "sample")
        before = self.commit("initial")
        archive.unlink()
        after = self.commit("delete archive with dot ID")

        with self.assertRaises(Exception):
            process_deleted_archives(self.root, before, after)

        self.assertTrue(addon.is_dir())
        self.assertTrue((self.root / "arbeitsordner" / "verarbeitet").is_dir())

    def test_repository_addon_is_protected(self) -> None:
        addon_id = "repository.bender2403"
        archive = self.root / "arbeitsordner" / "verarbeitet" / "repo.zip"
        make_archive(archive, addon_id)
        write_addon_directory(self.root / "addons" / addon_id, addon_id)
        write_addon_directory(self.root / addon_id, addon_id)
        before = self.commit("initial")
        archive.unlink()
        after = self.commit("delete protected archive")

        with self.assertRaises(Exception):
            process_deleted_archives(self.root, before, after)

        self.assertTrue((self.root / "addons" / addon_id).is_dir())
        self.assertTrue((self.root / addon_id).is_dir())


if __name__ == "__main__":
    unittest.main()
