"""Tests for the historical_stats config and options flows."""

import pytest
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType

from custom_components.historical_stats.config_flow import STAT_TYPES
from custom_components.historical_stats.const import DOMAIN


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


# --- Matrix: point count x action -----------------------------------------


def _points(count, with_to):
    """Build count measurement points, with or without an end time."""
    points = []
    for i in range(count):
        point = {
            "stat_type": STAT_TYPES[i % len(STAT_TYPES)],
            "time_unit": "days",
            "time_value": i + 1,
        }
        if with_to:
            point["time_unit_to"] = "hours"
            point["time_value_to"] = i + 2
        points.append(point)
    return points


def _form_input(schema, **overrides):
    """Fill a form the way the frontend does: defaults and suggested values."""
    data = {}
    for marker in schema.schema:
        if marker.default is not vol.UNDEFINED:
            default = marker.default
            data[marker.schema] = default() if callable(default) else default
        elif (
            isinstance(marker.description, dict)
            and "suggested_value" in marker.description
        ):
            data[marker.schema] = marker.description["suggested_value"]
    data.update(overrides)
    return data


@pytest.mark.parametrize("count", [0, 1, 12])
@pytest.mark.parametrize("with_to", [False, True])
async def test_options_flow_matrix(
    recorder_mock, enable_custom_integrations, hass, make_entry, count, with_to
):
    """Open, add, edit, remove one, remove many and save unchanged."""
    points = _points(count, with_to)
    entry = make_entry(points=points)
    entry.add_to_hass(hass)
    current = points

    async def open_flow():
        result = await hass.config_entries.options.async_init(entry.entry_id)
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "init"
        return result

    async def submit(result, data):
        return await hass.config_entries.options.async_configure(
            result["flow_id"], data
        )

    async def save(result):
        result = await submit(result, {"finish": True, "add_point": False})
        assert result["type"] is FlowResultType.CREATE_ENTRY
        return entry.options["points"]

    # Save without change.
    assert await save(await open_flow()) == current

    # Add a point.
    result = await open_flow()
    result = await submit(result, {"add_point": True})
    assert result["step_id"] == "add_point"
    add = {"stat_type": "sum", "time_unit": "weeks", "time_value": 3}
    if with_to:
        add["time_unit_to"] = "days"
        add["time_value_to"] = 4
    add_input = _form_input(result["data_schema"], **add)
    expected = result["data_schema"](add_input)
    result = await submit(result, add_input)
    assert result["step_id"] == "init"
    current = [*current, expected]
    assert await save(result) == current

    # Edit the first point.
    if count:
        result = await open_flow()
        result = await submit(result, {"edit_index": "0"})
        assert result["step_id"] == "edit_point"
        edit_input = _form_input(result["data_schema"], stat_type="max", time_value=7)
        expected = result["data_schema"](edit_input)
        result = await submit(result, edit_input)
        assert result["step_id"] == "init"
        current = [expected, *current[1:]]
        assert await save(result) == current

        # Remove one point.
        result = await open_flow()
        result = await submit(result, {"remove_indices": ["0"]})
        assert result["step_id"] == "init"
        current = current[1:]
        assert await save(result) == current

    # Remove several points (the >10 case where string sorting was wrong).
    if len(current) > 10:
        result = await open_flow()
        result = await submit(result, {"remove_indices": ["9", "10"]})
        assert result["step_id"] == "init"
        current = [point for index, point in enumerate(current) if index not in (9, 10)]
        assert await save(result) == current


async def test_config_flow_creates_entry(
    recorder_mock, enable_custom_integrations, hass
):
    """The user flow creates an entry and supports add_another."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "entity_id": "sensor.source",
            "update_interval": 30,
            "friendly_name": "Source",
        },
    )
    assert result["step_id"] == "add_point"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "stat_types": ["min", "max"],
            "time_unit": "days",
            "time_value": 1,
            "add_another": True,
        },
    )
    assert result["step_id"] == "add_point"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "stat_types": ["mean"],
            "time_unit": "weeks",
            "time_value": 2,
            "time_unit_to": "days",
            "time_value_to": 3,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = result["result"]
    assert entry.data == {
        "entity_id": "sensor.source",
        "update_interval": 30,
        "friendly_name": "Source",
    }
    assert entry.options == {
        "points": [
            {
                "stat_type": "min",
                "time_unit": "days",
                "time_value": 1,
                "time_unit_to": None,
                "time_value_to": 0,
            },
            {
                "stat_type": "max",
                "time_unit": "days",
                "time_value": 1,
                "time_unit_to": None,
                "time_value_to": 0,
            },
            {
                "stat_type": "mean",
                "time_unit": "weeks",
                "time_value": 2,
                "time_unit_to": "days",
                "time_value_to": 3,
            },
        ]
    }
