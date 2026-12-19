"""Tests for the historical_stats sensor platform."""

import logging
from datetime import timedelta

import pytest
from homeassistant.components.recorder.statistics import (
    StatisticMeanType,
    async_import_statistics,
)
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.util import dt as dt_util

from custom_components.historical_stats.const import (
    STAT_TYPES,
    STATE_ERROR,
    STATE_NO_DATA,
    STATE_OK,
)
from custom_components.historical_stats.sensor import HistoricalStatsSensor

SOURCE_ENTITY = "sensor.source"


def _sensor_state(hass):
    """Return the state of the single historical_stats sensor."""
    states = [
        state
        for state in hass.states.async_all("sensor")
        if state.entity_id.startswith("sensor.historical_stats_")
    ]
    assert len(states) == 1
    return states[0]


async def _setup(hass, entry):
    """Add and set up a config entry, returning the sensor state."""
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return _sensor_state(hass)


async def _record_states(hass, recorder, *values):
    """Record one state per value for the source entity."""
    for value in values:
        hass.states.async_set(SOURCE_ENTITY, value)
        await hass.async_block_till_done()
    await recorder.async_block_till_done()


async def test_empty_history_reports_no_data(
    recorder_mock, enable_custom_integrations, hass, make_entry
):
    """An entity without history is NO_DATA, not ERROR."""
    entry = make_entry(
        points=[{"stat_type": "min", "time_unit": "days", "time_value": 1}]
    )
    state = await _setup(hass, entry)
    assert state.state == STATE_NO_DATA
    assert state.attributes["days_1_min"] == STATE_UNKNOWN


async def test_stats_fallback_for_entity_statistics(
    recorder_mock, enable_custom_integrations, hass, make_entry
):
    """Long-term statistics are used when no states are left."""
    start = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    async_import_statistics(
        hass,
        {
            "mean_type": StatisticMeanType.ARITHMETIC,
            "has_sum": True,
            "name": "Source",
            "source": "recorder",
            "statistic_id": SOURCE_ENTITY,
            "unit_class": None,
            "unit_of_measurement": None,
        },
        [{"start": start, "mean": 5.0, "min": 2.0, "max": 9.0, "sum": 5.0}],
    )
    await hass.async_block_till_done()
    await recorder_mock.async_block_till_done()

    entry = make_entry(
        points=[
            {"stat_type": "min", "time_unit": "days", "time_value": 1},
            {"stat_type": "max", "time_unit": "days", "time_value": 1},
            {"stat_type": "mean", "time_unit": "days", "time_value": 1},
        ]
    )
    state = await _setup(hass, entry)
    assert state.state == STATE_OK
    assert state.attributes["days_1_min"] == 2.0
    assert state.attributes["days_1_max"] == 9.0
    assert state.attributes["days_1_mean"] == 5.0


async def test_history_statistics(
    recorder_mock, enable_custom_integrations, hass, make_entry
):
    """Regular history gives the expected statistics."""
    await _record_states(hass, recorder_mock, "10", "20", "30")
    entry = make_entry(
        points=[
            {"stat_type": "min", "time_unit": "minutes", "time_value": 10},
            {"stat_type": "max", "time_unit": "minutes", "time_value": 10},
            {"stat_type": "mean", "time_unit": "minutes", "time_value": 10},
            {"stat_type": "total", "time_unit": "minutes", "time_value": 10},
            {"stat_type": "sum", "time_unit": "minutes", "time_value": 10},
        ]
    )
    state = await _setup(hass, entry)
    assert state.state == STATE_OK
    assert state.attributes["minutes_10_min"] == 10.0
    assert state.attributes["minutes_10_max"] == 30.0
    assert state.attributes["minutes_10_mean"] == 20.0
    assert state.attributes["minutes_10_total"] == 20.0
    assert state.attributes["minutes_10_sum"] == 60.0


async def test_value_at(
    recorder_mock, enable_custom_integrations, hass, make_entry, freezer
):
    """value_at returns the recorded state closest to the target time."""
    base = dt_util.utcnow().replace(microsecond=0) + timedelta(hours=1)
    freezer.move_to(base - timedelta(minutes=13))
    await _record_states(hass, recorder_mock, "old")
    freezer.move_to(base - timedelta(minutes=8))
    await _record_states(hass, recorder_mock, "new")
    freezer.move_to(base)

    entry = make_entry(
        points=[{"stat_type": "value_at", "time_unit": "minutes", "time_value": 10}]
    )
    state = await _setup(hass, entry)
    assert state.state == STATE_OK
    # Target is base - 10 min: "new" (-8) is closer than "old" (-13).
    assert state.attributes["minutes_10_value_at"] == "new"


@pytest.mark.parametrize("missing_state", [STATE_UNKNOWN, STATE_UNAVAILABLE])
async def test_value_at_with_missing_state_is_no_data(
    recorder_mock, enable_custom_integrations, hass, make_entry, freezer, missing_state
):
    """value_at treats unknown/unavailable as missing, keeping the value."""
    base = dt_util.utcnow().replace(microsecond=0) + timedelta(hours=1)
    freezer.move_to(base - timedelta(minutes=9))
    await _record_states(hass, recorder_mock, missing_state)
    freezer.move_to(base - timedelta(minutes=3))
    await _record_states(hass, recorder_mock, "10")
    freezer.move_to(base)

    entry = make_entry(
        points=[{"stat_type": "value_at", "time_unit": "minutes", "time_value": 10}]
    )
    state = await _setup(hass, entry)
    assert state.state == STATE_NO_DATA
    assert state.attributes["minutes_10_value_at"] == missing_state
    assert state.attributes["minutes_10_value_at_ts"]


async def test_none_time_value_to(
    recorder_mock, enable_custom_integrations, hass, make_entry, caplog
):
    """A stored None time_value_to must not kill the whole update."""
    caplog.set_level(logging.WARNING)
    entry = make_entry(
        points=[
            {
                "stat_type": "min",
                "time_unit": "days",
                "time_value": 1,
                "time_unit_to": "days",
                "time_value_to": None,
            }
        ]
    )
    state = await _setup(hass, entry)
    assert "Error on device update" not in caplog.text
    assert "days_1_to_days_0_min" in state.attributes


async def test_reload_and_remove_entry(
    recorder_mock, enable_custom_integrations, hass, make_entry
):
    """The entry can be reloaded and removed."""
    entry = make_entry(
        points=[{"stat_type": "min", "time_unit": "days", "time_value": 1}]
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert _sensor_state(hass)

    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert not [
        state
        for state in hass.states.async_all("sensor")
        if state.entity_id.startswith("sensor.historical_stats_")
    ]


# --- Matrix: statistic type x available data ------------------------------

STAT_LABELS = {stat_type: f"minutes_10_{stat_type}" for stat_type in STAT_TYPES}
STAT_POINTS = [
    {"stat_type": stat_type, "time_unit": "minutes", "time_value": 10}
    for stat_type in STAT_TYPES
]
ALL_UNKNOWN = {label: STATE_UNKNOWN for label in STAT_LABELS.values()}

MATRIX = {
    "no_history": {
        "recorded": [],
        "state": STATE_NO_DATA,
        "attributes": ALL_UNKNOWN,
    },
    "non_numeric": {
        "recorded": ["on"],
        "state": STATE_NO_DATA,
        "attributes": {
            **{
                label: STATE_UNKNOWN
                for stat_type, label in STAT_LABELS.items()
                if stat_type != "value_at"
            },
            "minutes_10_value_at": "on",
        },
    },
    "one_value": {
        "recorded": ["10"],
        "state": STATE_NO_DATA,
        "attributes": {
            "minutes_10_min": 10.0,
            "minutes_10_max": 10.0,
            "minutes_10_mean": 10.0,
            "minutes_10_sum": 10.0,
            "minutes_10_total": STATE_UNKNOWN,
            "minutes_10_value_at": "10",
        },
    },
    "several_values": {
        "recorded": ["10", "20", "30"],
        "state": STATE_OK,
        "attributes": {
            "minutes_10_min": 10.0,
            "minutes_10_max": 30.0,
            "minutes_10_mean": 20.0,
            "minutes_10_sum": 60.0,
            "minutes_10_total": 20.0,
            "minutes_10_value_at": "10",
        },
    },
    "unknown_state": {
        "recorded": [STATE_UNKNOWN],
        "state": STATE_NO_DATA,
        "attributes": ALL_UNKNOWN,
    },
    "unavailable_state": {
        "recorded": [STATE_UNAVAILABLE],
        "state": STATE_NO_DATA,
        "attributes": {
            **{
                label: STATE_UNKNOWN
                for stat_type, label in STAT_LABELS.items()
                if stat_type != "value_at"
            },
            "minutes_10_value_at": STATE_UNAVAILABLE,
        },
    },
}


@pytest.mark.parametrize("scenario", MATRIX, ids=list(MATRIX))
async def test_stat_type_matrix(
    recorder_mock, enable_custom_integrations, hass, make_entry, scenario
):
    """Every statistic type reports the expected state and attribute."""
    case = MATRIX[scenario]
    await _record_states(hass, recorder_mock, *case["recorded"])
    state = await _setup(hass, make_entry(points=STAT_POINTS))
    assert state.state == case["state"]
    for label, expected in case["attributes"].items():
        assert state.attributes[label] == expected, label


@pytest.mark.parametrize(
    ("stat_type", "recorded"),
    [("value_at", []), ("total", ["10"])],
)
async def test_unknown_attribute_is_no_data(
    recorder_mock, enable_custom_integrations, hass, make_entry, stat_type, recorded
):
    """A single point without usable data is NO_DATA, not OK."""
    await _record_states(hass, recorder_mock, *recorded)
    entry = make_entry(
        points=[{"stat_type": stat_type, "time_unit": "days", "time_value": 1}]
    )
    state = await _setup(hass, entry)
    assert state.state == STATE_NO_DATA
    assert state.attributes[f"days_1_{stat_type}"] == STATE_UNKNOWN


async def test_point_error_is_logged_and_others_computed(
    recorder_mock, enable_custom_integrations, hass, make_entry, monkeypatch, caplog
):
    """A failing point gives ERROR, is logged, and does not stop the others."""
    caplog.set_level(logging.ERROR)
    real = HistoricalStatsSensor._stats_fallback

    async def failing(self, stat_type, start, end):
        if stat_type == "max":
            raise RuntimeError("boom")
        return await real(self, stat_type, start, end)

    monkeypatch.setattr(HistoricalStatsSensor, "_stats_fallback", failing)
    entry = make_entry(
        points=[
            {"stat_type": "max", "time_unit": "days", "time_value": 1},
            {"stat_type": "min", "time_unit": "days", "time_value": 1},
        ]
    )
    state = await _setup(hass, entry)
    # The later NO_DATA point must not overwrite ERROR.
    assert state.state == STATE_ERROR
    assert state.attributes["days_1_min"] == STATE_UNKNOWN
    assert "days_1_max" in caplog.text
    assert SOURCE_ENTITY in caplog.text
    assert "boom" in caplog.text


async def test_one_query_per_point_at_startup(
    recorder_mock, enable_custom_integrations, hass, make_entry, monkeypatch
):
    """The sensor is updated once when it is added, not twice."""
    calls = []
    real = HistoricalStatsSensor._get_states_interval

    async def counting(self, start, end):
        calls.append(self._entity_id)
        return await real(self, start, end)

    monkeypatch.setattr(HistoricalStatsSensor, "_get_states_interval", counting)
    entry = make_entry(
        points=[{"stat_type": "min", "time_unit": "days", "time_value": 1}]
    )
    state = await _setup(hass, entry)
    assert len(calls) == 1
    assert state.state == STATE_NO_DATA
