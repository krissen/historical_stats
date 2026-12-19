"""Tests that every selectable value is translated in every language file."""

import json
from pathlib import Path

import pytest
from homeassistant.generated.languages import LANGUAGES

from custom_components.historical_stats.config_flow import STAT_TYPES
from custom_components.historical_stats.const import TIME_UNITS

TRANSLATIONS_DIR = (
    Path(__file__).parent.parent
    / "custom_components"
    / "historical_stats"
    / "translations"
)
TRANSLATION_FILES = sorted(TRANSLATIONS_DIR.glob("*.json"))


def test_translation_file_names_are_known_languages():
    """Home Assistant only reads translations for language codes it knows."""
    assert TRANSLATION_FILES
    for path in TRANSLATION_FILES:
        assert path.stem in LANGUAGES, path.name


@pytest.mark.parametrize("path", TRANSLATION_FILES, ids=lambda path: path.stem)
def test_selector_values_are_translated(path):
    """Every stat type and time unit has a translation in the language file."""
    selector = json.loads(path.read_text(encoding="utf-8"))["selector"]
    assert set(STAT_TYPES) <= set(selector["stat_type"]["options"])
    assert set(TIME_UNITS) <= set(selector["time_unit"]["options"])
