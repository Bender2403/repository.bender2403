from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET


ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"


def make_addon_zip(path: Path, addon_id: str, version: str = "1.0.0") -> None:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            f"{addon_id}/addon.xml",
            f'<addon id="{addon_id}" version="{version}" name="Test"/>',
        )
        archive.writestr(f"{addon_id}/default.py", "def run():\n    return True\n")


class BuildRepoZipIntakeIntegrationTests(unittest.TestCase):
    def test_processed_archive_name_collision_is_quarantined_without_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary)
            (project / "scripts").mkdir()
            (project / "addons" / "repository.test").mkdir(parents=True)
            inbox = project / "arbeitsordner" / "eingang"
            processed = project / "arbeitsordner" / "verarbeitet"
            inbox.mkdir(parents=True)
            processed.mkdir(parents=True)

            shutil.copy2(SCRIPTS / "build_repo.py", project / "scripts" / "build_repo.py")
            shutil.copy2(SCRIPTS / "zip_safety.py", project / "scripts" / "zip_safety.py")
            shutil.copy2(SCRIPTS / "zip_intake.py", project / "scripts" / "zip_intake.py")
            shutil.copy2(SCRIPTS / "fanart_metadata.py", project / "scripts" / "fanart_metadata.py")

            (project / "addons" / "repository.test" / "addon.xml").write_text(
                '<addon id="repository.test" version="1.0.0" name="Test repository"/>',
                encoding="utf-8",
            )
            make_addon_zip(processed / "same-name.zip", "plugin.video.archived")
            original_archive = (processed / "same-name.zip").read_bytes()
            make_addon_zip(inbox / "same-name.zip", "plugin.video.incoming")

            completed = subprocess.run(
                [sys.executable, str(project / "scripts" / "build_repo.py")],
                cwd=project, capture_output=True, text=True, check=False,
            )
            self.assertEqual(
                completed.returncode, 0,
                msg=f"Build fehlgeschlagen.\nSTDOUT:\n{completed.stdout}\nSTDERR:\n{completed.stderr}",
            )
            self.assertEqual((processed / "same-name.zip").read_bytes(), original_archive)
            self.assertFalse((project / "plugin.video.incoming").exists())
            self.assertFalse((project / "addons" / "plugin.video.incoming").exists())
            report = project / "arbeitsordner" / "quarantaene" / "plugin.video.incoming.txt"
            self.assertTrue(report.is_file())
            self.assertIn("Archivname existiert bereits", report.read_text(encoding="utf-8"))
            self.assertTrue((project / "plugin.video.archived" / "addon.xml").is_file())
            published_ids = {
                item.attrib["id"] for item in ET.parse(project / "addons.xml").getroot()
            }
            self.assertEqual(published_ids, {"repository.test", "plugin.video.archived"})

    def test_incoming_zip_cannot_replace_repository_scripts_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary)
            scripts = project / "scripts"
            scripts.mkdir()
            (project / "addons" / "repository.test").mkdir(parents=True)
            inbox = project / "arbeitsordner" / "eingang"
            inbox.mkdir(parents=True)

            shutil.copy2(SCRIPTS / "build_repo.py", scripts / "build_repo.py")
            shutil.copy2(SCRIPTS / "zip_safety.py", scripts / "zip_safety.py")
            shutil.copy2(SCRIPTS / "zip_intake.py", scripts / "zip_intake.py")
            shutil.copy2(SCRIPTS / "fanart_metadata.py", scripts / "fanart_metadata.py")
            (project / "addons" / "repository.test" / "addon.xml").write_text(
                '<addon id="repository.test" version="1.0.0" name="Test repository"/>',
                encoding="utf-8",
            )
            make_addon_zip(inbox / "reserved.zip", "scripts")

            completed = subprocess.run(
                [sys.executable, str(scripts / "build_repo.py")],
                cwd=project, capture_output=True, text=True, check=False,
            )
            self.assertEqual(completed.returncode, 0, msg=completed.stdout + completed.stderr)
            self.assertTrue((scripts / "build_repo.py").is_file())
            self.assertFalse((project / "scripts" / "addon.xml").exists())
            report = project / "arbeitsordner" / "quarantaene" / "reserved.txt"
            self.assertTrue(report.is_file())
            self.assertIn("Geschützter Repository-Pfad", report.read_text(encoding="utf-8"))

    def test_incoming_zip_cannot_replace_unrelated_root_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary)
            scripts = project / "scripts"
            scripts.mkdir()
            (project / "addons" / "repository.test").mkdir(parents=True)
            inbox = project / "arbeitsordner" / "eingang"
            inbox.mkdir(parents=True)
            unrelated = project / "docs"
            unrelated.mkdir()
            keep = unrelated / "keep.txt"
            keep.write_text("do not remove", encoding="utf-8")

            for name in ("build_repo.py", "zip_safety.py", "zip_intake.py", "fanart_metadata.py"):
                shutil.copy2(SCRIPTS / name, scripts / name)
            (project / "addons" / "repository.test" / "addon.xml").write_text(
                '<addon id="repository.test" version="1.0.0" name="Test repository"/>',
                encoding="utf-8",
            )
            make_addon_zip(inbox / "docs.zip", "docs")

            completed = subprocess.run(
                [sys.executable, str(scripts / "build_repo.py")],
                cwd=project, capture_output=True, text=True, check=False,
            )
            self.assertEqual(completed.returncode, 0, msg=completed.stdout + completed.stderr)
            self.assertEqual(keep.read_text(encoding="utf-8"), "do not remove")
            self.assertFalse((unrelated / "addon.xml").exists())
            report = project / "arbeitsordner" / "quarantaene" / "docs.txt"
            self.assertTrue(report.is_file())
            self.assertIn("Vorhandener Ausgabeordner", report.read_text(encoding="utf-8"))

    def test_source_addon_cannot_replace_repository_scripts_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary)
            scripts = project / "scripts"
            scripts.mkdir()
            (project / "addons" / "scripts").mkdir(parents=True)
            (project / "addons" / "scripts" / "addon.xml").write_text(
                '<addon id="scripts" version="1.0.0" name="Invalid reserved ID"/>',
                encoding="utf-8",
            )
            shutil.copy2(SCRIPTS / "build_repo.py", scripts / "build_repo.py")
            shutil.copy2(SCRIPTS / "zip_safety.py", scripts / "zip_safety.py")
            shutil.copy2(SCRIPTS / "zip_intake.py", scripts / "zip_intake.py")

            completed = subprocess.run(
                [sys.executable, str(scripts / "build_repo.py")],
                cwd=project, capture_output=True, text=True, check=False,
            )
            self.assertNotEqual(completed.returncode, 0)
            self.assertTrue((scripts / "build_repo.py").is_file())
            self.assertIn("Geschützter Repository-Pfad", completed.stderr)

    def test_build_processes_valid_zip_and_quarantines_bad_and_duplicate_zips(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary)
            (project / "scripts").mkdir()
            (project / "addons" / "repository.test").mkdir(parents=True)
            (project / "arbeitsordner" / "eingang").mkdir(parents=True)

            shutil.copy2(SCRIPTS / "build_repo.py", project / "scripts" / "build_repo.py")
            shutil.copy2(SCRIPTS / "zip_safety.py", project / "scripts" / "zip_safety.py")
            shutil.copy2(SCRIPTS / "zip_intake.py", project / "scripts" / "zip_intake.py")

            (project / "addons" / "repository.test" / "addon.xml").write_text(
                '<addon id="repository.test" version="1.0.0" name="Test repository"/>',
                encoding="utf-8",
            )

            inbox = project / "arbeitsordner" / "eingang"
            make_addon_zip(inbox / "valid.zip", "plugin.video.valid")
            (inbox / "broken-archive.zip").write_bytes(b"not a zip archive")
            make_addon_zip(inbox / "duplicate-one.zip", "plugin.video.duplicate")
            make_addon_zip(inbox / "duplicate-two.zip", "plugin.video.duplicate")

            completed = subprocess.run(
                [sys.executable, str(project / "scripts" / "build_repo.py")],
                cwd=project,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(
                completed.returncode,
                0,
                msg=f"Build fehlgeschlagen.\nSTDOUT:\n{completed.stdout}\nSTDERR:\n{completed.stderr}",
            )

            self.assertTrue((project / "plugin.video.valid" / "addon.xml").is_file())
            self.assertTrue(
                (project / "plugin.video.valid" / "plugin.video.valid-1.0.0.zip").is_file()
            )
            self.assertTrue((project / "repository.test" / "repository.test-1.0.0.zip").is_file())

            self.assertFalse(any(inbox.glob("*.zip")))
            processed = project / "arbeitsordner" / "verarbeitet"
            self.assertTrue((processed / "valid.zip").is_file())
            self.assertEqual([p.name for p in processed.glob("*.zip")], ["valid.zip"])
            quarantine = project / "arbeitsordner" / "quarantaene"
            self.assertFalse(any(quarantine.glob("*.zip")))

            broken_report = quarantine / "broken-archive.txt"
            duplicate_report = quarantine / "plugin.video.duplicate.txt"
            self.assertTrue(broken_report.is_file())
            self.assertIn("File is not a zip file", broken_report.read_text(encoding="utf-8"))
            self.assertTrue(duplicate_report.is_file())
            duplicate_content = duplicate_report.read_text(encoding="utf-8")
            self.assertIn("duplicate-one.zip", duplicate_content)
            self.assertIn("duplicate-two.zip", duplicate_content)
            self.assertEqual(duplicate_content.count("Fehler:"), 2)

            self.assertTrue((project / "addons.xml").is_file())
            self.assertTrue((project / "addons.xml.md5").is_file())
            self.assertTrue((project / "_site" / "addons.xml").is_file())

            # A later unrelated build must retain ZIP-imported add-ons from processed/.
            second_build = subprocess.run(
                [sys.executable, str(project / "scripts" / "build_repo.py")],
                cwd=project, capture_output=True, text=True, check=False,
            )
            self.assertEqual(
                second_build.returncode, 0,
                msg=f"Zweiter Build fehlgeschlagen.\nSTDOUT:\n{second_build.stdout}\nSTDERR:\n{second_build.stderr}",
            )
            published_ids = {
                item.attrib["id"] for item in ET.parse(project / "addons.xml").getroot()
            }
            self.assertEqual(published_ids, {"repository.test", "plugin.video.valid"})
            self.assertTrue((processed / "valid.zip").is_file())


if __name__ == "__main__":
    unittest.main()
