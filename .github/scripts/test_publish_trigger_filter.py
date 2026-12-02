from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from should_publish import should_publish_changes  # noqa: E402


class PublishTriggerFilterTests(unittest.TestCase):
    def test_new_or_modified_inbox_zip_triggers_publish(self):
        self.assertTrue(should_publish_changes([
            ("A", "arbeitsordner/eingang/addon.zip"),
        ]))
        self.assertTrue(should_publish_changes([
            ("M", "arbeitsordner/eingang/addon.zip"),
        ]))

    def test_deleted_inbox_zip_does_not_trigger_publish(self):
        self.assertFalse(should_publish_changes([
            ("D", "arbeitsordner/eingang/addon.zip"),
        ]))

    def test_workflow_generated_processed_zip_addition_is_ignored(self):
        self.assertFalse(should_publish_changes([
            ("A", "arbeitsordner/verarbeitet/addon.zip"),
        ]))

    def test_modified_or_deleted_processed_zip_triggers_publish(self):
        self.assertTrue(should_publish_changes([
            ("M", "arbeitsordner/verarbeitet/addon.zip"),
        ]))
        self.assertTrue(should_publish_changes([
            ("D", "arbeitsordner/verarbeitet/addon.zip"),
        ]))

    def test_only_direct_zip_files_in_processed_are_relevant(self):
        self.assertFalse(should_publish_changes([
            ("D", "arbeitsordner/verarbeitet/unterordner/addon.zip"),
        ]))

    def test_published_xvault_package_removal_triggers_publish(self):
        self.assertTrue(should_publish_changes([
            ("D", "repository.xvault/addon.xml"),
            ("D", "repository.xvault/icon.png"),
            ("D", "repository.xvault/repository.xvault-1.0.3.zip"),
        ]))

    def test_addon_source_changes_trigger_publish(self):
        self.assertTrue(should_publish_changes([
            ("M", "addons/example/addon.xml"),
        ]))
        self.assertTrue(should_publish_changes([
            ("D", "addons/example/addon.xml"),
        ]))

    def test_build_inputs_and_repository_addon_metadata_trigger_publish(self):
        for path in (
            "scripts/build_repo.py",
            "scripts/remove_processed_addons.py",
            "scripts/zip_intake.py",
            "scripts/zip_safety.py",
            ".github/scripts/check_kodi_versions.py",
            "repository.bender2403/addon.xml",
            "repository.bender2403/icon.png",
            "repository.bender2403/changelog-1.0.4.txt",
        ):
            with self.subTest(path=path):
                self.assertTrue(should_publish_changes([("M", path)]))

    def test_generated_outputs_and_workflow_only_changes_do_not_trigger_publish(self):
        for path in (
            "addons.xml",
            "addons.xml.md5",
            "repository.bender2403/repository.bender2403-1.0.3.zip",
            ".github/workflows/validate-kodi-addon.yml",
            ".github/workflows/publish.yml",
            "arbeitsordner/quarantaene/report.txt",
        ):
            with self.subTest(path=path):
                self.assertFalse(should_publish_changes([("M", path)]))


if __name__ == "__main__":
    unittest.main()
