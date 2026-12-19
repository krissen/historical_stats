#!/usr/bin/env python3
"""Update the manifest version for release packaging.

This script sets the ``version`` key in ``manifest.json`` to the value
provided on the command line. The manifest is written back in the order
Home Assistant requires: ``domain`` and ``name`` first, then every other
key alphabetically (so ``version`` comes after ``requirements``).
"""

import json
import sys
from pathlib import Path

MANIFEST_PATH = (
    Path(__file__).parent.parent
    / "custom_components"
    / "historical_stats"
    / "manifest.json"
)


def sort_manifest(data: dict) -> dict:
    """Return the manifest with domain/name first and the rest alphabetical."""
    ordered = {key: data[key] for key in ("domain", "name") if key in data}
    for key in sorted(data):
        if key not in ordered:
            ordered[key] = data[key]
    return ordered


def set_version(data: dict, version: str) -> dict:
    """Return the manifest with version set and all keys sorted."""
    data = {key: value for key, value in data.items() if key != "version"}
    data["version"] = version
    return sort_manifest(data)


def main() -> None:
    if len(sys.argv) != 2:
        print("Usage: update_version.py <version>")
        sys.exit(1)

    version = sys.argv[1]

    # Load manifest JSON preserving key order
    data = json.loads(MANIFEST_PATH.read_text())

    # Write back with 2-space indentation and trailing newline
    MANIFEST_PATH.write_text(json.dumps(set_version(data, version), indent=2) + "\n")


if __name__ == "__main__":
    main()
