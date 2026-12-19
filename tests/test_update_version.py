"""Tests for the release version script."""

import importlib.util
import json
from pathlib import Path

MANIFEST_PATH = (
    Path(__file__).parent.parent
    / "custom_components"
    / "historical_stats"
    / "manifest.json"
)
SCRIPT_PATH = Path(__file__).parent.parent / "scripts" / "update_version.py"


def _load_script():
    """Import scripts/update_version.py, which is not a package module."""
    spec = importlib.util.spec_from_file_location("update_version", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_set_version_keeps_manifest_sorted():
    """The version is inserted alphabetically, not after name."""
    manifest = {
        "domain": "historical_stats",
        "name": "Historical statistics",
        "version": "0.1.0",
        "codeowners": ["@krissen"],
        "requirements": [],
    }
    result = _load_script().set_version(manifest, "9.9.9")
    assert list(result) == [
        "domain",
        "name",
        "codeowners",
        "requirements",
        "version",
    ]
    assert result["version"] == "9.9.9"


def test_shipped_manifest_is_sorted():
    """The committed manifest already satisfies the required order."""
    module = _load_script()
    manifest = json.loads(MANIFEST_PATH.read_text())
    assert list(manifest) == list(module.sort_manifest(manifest))
    assert manifest["domain"] == "historical_stats"
    assert manifest["name"] == "Historical statistics"
