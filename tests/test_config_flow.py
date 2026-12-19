"""Tests for the historical_stats config and options flows."""

import pytest
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType


@pytest.fixture
def legacy_config_entry_setter(monkeypatch):
    """Restore the pre-2025.12 OptionsFlow.config_entry setter.

    Home Assistant removed the setter in 2025.12. With it patched back in, a
    flow that still assigns ``self.config_entry`` in ``__init__`` gets past
    that first defect and reaches the next one, so each bug can be proven on
    its own line.
    """
    real = config_entries.OptionsFlow.config_entry

    def _get(self):
        try:
            return real.fget(self)
        except ValueError:
            # Not initialised yet: fall back to the legacy assignment.
            return self.__dict__["_legacy_config_entry"]

    def _set(self, value):
        self.__dict__["_legacy_config_entry"] = value

    monkeypatch.setattr(
        config_entries.OptionsFlow, "config_entry", property(_get, _set)
    )


def _fields(schema):
    """Return the field names of a voluptuous schema."""
    return {key.schema for key in schema.schema}


async def _open_options(hass, entry):
    """Add the entry and open its options flow."""
    entry.add_to_hass(hass)
    return await hass.config_entries.options.async_init(entry.entry_id)


async def _save(hass, result):
    """Submit the init form unchanged and return the finished result."""
    return await hass.config_entries.options.async_configure(
        result["flow_id"], {"finish": True, "add_point": False}
    )


async def test_options_flow_opens(
    recorder_mock, enable_custom_integrations, hass, make_entry
):
    """Opening Configure works (issue #27, bug 1, then bug 2)."""
    entry = make_entry(
        points=[{"stat_type": "min", "time_unit": "days", "time_value": 1}]
    )
    result = await _open_options(hass, entry)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"


async def test_options_flow_does_not_need_config_entry_setter(
    recorder_mock,
    enable_custom_integrations,
    hass,
    make_entry,
    legacy_config_entry_setter,
):
    """Bug 2: translations must not read config_entry.hass."""
    entry = make_entry(
        points=[{"stat_type": "min", "time_unit": "days", "time_value": 1}]
    )
    result = await _open_options(hass, entry)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"


async def test_remove_multiple_points(
    recorder_mock, enable_custom_integrations, hass, make_entry
):
    """Bug 5: removing "9" and "10" removes indices 9 and 10, not 9 and 11."""
    points = [
        {"stat_type": "min", "time_unit": "days", "time_value": i} for i in range(12)
    ]
    entry = make_entry(points=points)
    result = await _open_options(hass, entry)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"remove_indices": ["9", "10"], "add_point": False},
    )
    assert result["type"] is FlowResultType.FORM
    result = await _save(hass, result)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["points"] == [
        point for index, point in enumerate(points) if index not in (9, 10)
    ]


async def test_no_points_omits_point_selectors(
    recorder_mock, enable_custom_integrations, hass, make_entry
):
    """Bug 6: with no points there is nothing to select from."""
    entry = make_entry(points=[])
    result = await _open_options(hass, entry)
    assert result["type"] is FlowResultType.FORM
    fields = _fields(result["data_schema"])
    assert "remove_indices" not in fields
    assert "edit_index" not in fields


async def test_edit_point_suggests_saved_end(
    recorder_mock, enable_custom_integrations, hass, make_entry
):
    """Bug 7: editing a point must show its saved time_unit_to/time_value_to."""
    point = {
        "stat_type": "min",
        "time_unit": "days",
        "time_value": 2,
        "time_unit_to": "hours",
        "time_value_to": 5,
    }
    entry = make_entry(points=[point])
    result = await _open_options(hass, entry)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"edit_index": "0", "add_point": False}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "edit_point"
    schema = result["data_schema"]
    markers = {key.schema: key for key in schema.schema}
    assert markers["time_unit_to"].description.get("suggested_value") == "hours"
    assert markers["time_value_to"].description.get("suggested_value") == 5

    # Submitting the form as the frontend renders it keeps the saved point.
    user_input = schema(
        {
            "stat_type": "min",
            "time_unit": "days",
            "time_value": 2,
            "time_unit_to": "hours",
            "time_value_to": 5,
        }
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input
    )
    result = await _save(hass, result)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["points"] == [point]
