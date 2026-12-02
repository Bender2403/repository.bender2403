#!/usr/bin/env python3
"""Decide whether a main-branch change requires rebuilding the Kodi repository."""
from __future__ import annotations

import argparse
import subprocess
from pathlib import PurePosixPath
from typing import Iterable


PUBLISH_SCRIPT_PATHS = {
    "scripts/build_repo.py",
    "scripts/remove_processed_addons.py",
    "scripts/zip_intake.py",
    "scripts/zip_safety.py",
    ".github/scripts/check_kodi_versions.py",
}
REPOSITORY_ADDON_FILES = {
    "repository.bender2403/addon.xml",
    "repository.bender2403/icon.png",
}


def should_publish_changes(changes: Iterable[tuple[str, str]]) -> bool:
    """Return whether Git name-status/path pairs contain publish-relevant input.

    Processed ZIP additions are created by the publish workflow itself and are
    intentionally ignored. Deleting or modifying a retained archive is relevant.
    """
    for status, path in changes:
        status = status.strip()
        candidate = PurePosixPath(path)

        if path.startswith("addons/"):
            return True

        # Removing a published top-level repository package also requires a fresh Pages build.
        if path.startswith("repository.xvault/"):
            return True

        if path in PUBLISH_SCRIPT_PATHS or path in REPOSITORY_ADDON_FILES:
            return True

        if (
            candidate.parent == PurePosixPath("repository.bender2403")
            and candidate.name.startswith("changelog-")
            and candidate.suffix.lower() == ".txt"
        ):
            return True

        if (
            candidate.parent == PurePosixPath("arbeitsordner/eingang")
            and candidate.suffix.lower() == ".zip"
            and status in {"A", "M", "T"}
        ):
            return True

        if (
            candidate.parent == PurePosixPath("arbeitsordner/verarbeitet")
            and candidate.suffix.lower() == ".zip"
            and status in {"M", "D", "T"}
        ):
            return True

    return False


def changes_between(root: str, before: str, after: str) -> list[tuple[str, str]]:
    result = subprocess.run(
        ["git", "diff", "--no-renames", "--name-status", "-z", before, after, "--"],
        cwd=root,
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    fields = result.stdout.decode("utf-8", errors="strict").split("\0")
    if fields and fields[-1] == "":
        fields.pop()
    if len(fields) % 2:
        raise ValueError("Unerwartete Ausgabe von git diff --name-status")
    return list(zip(fields[0::2], fields[1::2]))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--event-name", required=True)
    parser.add_argument("--before", default="")
    parser.add_argument("--after", default="")
    parser.add_argument("--repo-root", default=".")
    args = parser.parse_args()

    # Manual and repository dispatches are intentional requests to publish.
    if args.event_name != "push":
        publish = True
        reason = "expliziter Workflow-Dispatch"
    elif not args.before or set(args.before) == {"0"} or not args.after:
        # If Git cannot provide a reliable comparison base, fail safe by publishing.
        publish = True
        reason = "kein verlässlicher Vergleichs-Commit"
    else:
        changes = changes_between(args.repo_root, args.before, args.after)
        publish = should_publish_changes(changes)
        reason = "relevante Eingabeänderung" if publish else "nur generierte oder nicht relevante Änderungen"

    print(f"should_publish={'true' if publish else 'false'}")
    print(f"reason={reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
