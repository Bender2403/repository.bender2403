from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from stage_repository_outputs import stage_repository_outputs  # noqa: E402


def git(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=root, check=True, capture_output=True, text=True
    )
    return result.stdout.strip()


class StageRepositoryOutputsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        git(self.root, "init")
        git(self.root, "config", "user.name", "Test")
        git(self.root, "config", "user.email", "test@example.invalid")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def commit_initial(self) -> None:
        git(self.root, "add", "-A")
        git(self.root, "commit", "-m", "initial")

    def write_markers(self, removed: str, generated: str = "") -> None:
        (self.root / "removed-addon-dirs.txt").write_text(removed, encoding="utf-8")
        (self.root / "generated-addon-dirs.txt").write_text(generated, encoding="utf-8")

    def test_missing_source_directory_does_not_break_staging_of_published_deletion(self) -> None:
        addon_id = "repository.xvault"
        (self.root / "addons").mkdir()
        (self.root / "addons" / ".gitkeep").write_text("", encoding="utf-8")
        published = self.root / addon_id
        published.mkdir()
        (published / "addon.xml").write_text(
            f'<addon id="{addon_id}" version="1.0.3"/>', encoding="utf-8"
        )
        (self.root / "addons.xml").write_text("<addons/>\n", encoding="utf-8")
        (self.root / "addons.xml.md5").write_text("old", encoding="ascii")
        (self.root / "arbeitsordner" / "verarbeitet").mkdir(parents=True)
        (self.root / "arbeitsordner" / "verarbeitet" / ".gitkeep").write_text("", encoding="utf-8")
        self.commit_initial()

        shutil.rmtree(published)
        self.write_markers(addon_id)

        stage_repository_outputs(self.root)

        staged = git(self.root, "diff", "--cached", "--name-status")
        self.assertIn(f"D\t{addon_id}/addon.xml", staged)
        self.assertNotIn(f"addons/{addon_id}", staged)
        self.assertEqual(git(self.root, "diff", "--cached", "--name-only").splitlines(), [
            f"{addon_id}/addon.xml"
        ])

    def test_existing_source_and_published_directories_are_both_staged_when_deleted(self) -> None:
        addon_id = "plugin.video.sample"
        for directory in (self.root / "addons" / addon_id, self.root / addon_id):
            directory.mkdir(parents=True)
            (directory / "addon.xml").write_text(
                f'<addon id="{addon_id}" version="1.0.0"/>', encoding="utf-8"
            )
        (self.root / "addons.xml").write_text("<addons/>\n", encoding="utf-8")
        (self.root / "addons.xml.md5").write_text("old", encoding="ascii")
        (self.root / "arbeitsordner").mkdir()
        self.commit_initial()

        shutil.rmtree(self.root / "addons" / addon_id)
        shutil.rmtree(self.root / addon_id)
        self.write_markers(addon_id)

        stage_repository_outputs(self.root)

        staged = git(self.root, "diff", "--cached", "--name-status")
        self.assertIn(f"D\taddons/{addon_id}/addon.xml", staged)
        self.assertIn(f"D\t{addon_id}/addon.xml", staged)

    def test_generated_directory_is_staged(self) -> None:
        addon_id = "plugin.video.new"
        (self.root / "addons.xml").write_text("<addons/>\n", encoding="utf-8")
        (self.root / "addons.xml.md5").write_text("new", encoding="ascii")
        (self.root / "arbeitsordner").mkdir()
        self.commit_initial()

        generated = self.root / addon_id
        generated.mkdir()
        (generated / "addon.xml").write_text(
            f'<addon id="{addon_id}" version="1.0.0"/>', encoding="utf-8"
        )
        self.write_markers("", addon_id)

        stage_repository_outputs(self.root)

        staged = git(self.root, "diff", "--cached", "--name-only")
        self.assertIn(f"{addon_id}/addon.xml", staged.splitlines())

    def test_invalid_removed_addon_id_fails_closed(self) -> None:
        (self.root / "addons.xml").write_text("<addons/>\n", encoding="utf-8")
        (self.root / "addons.xml.md5").write_text("old", encoding="ascii")
        (self.root / "arbeitsordner").mkdir()
        self.commit_initial()
        self.write_markers("../outside")

        with self.assertRaises(RuntimeError):
            stage_repository_outputs(self.root)


if __name__ == "__main__":
    unittest.main()
