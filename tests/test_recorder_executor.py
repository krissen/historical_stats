"""Tests that the recorder is queried on its own database executor."""

import logging

import pytest

from custom_components.historical_stats.const import STATE_NO_DATA


@pytest.mark.parametrize("persistent_database", [True])
async def test_recorder_access_uses_recorder_executor(
    recorder_mock, enable_custom_integrations, hass, make_entry, caplog
):
    """Bug 4: no database access outside the recorder's executor."""
    caplog.set_level(logging.WARNING)
    entry = make_entry(
        points=[{"stat_type": "min", "time_unit": "days", "time_value": 1}]
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    messages = [record.getMessage() for record in caplog.records]
    assert not [message for message in messages if "database executor" in message], (
        messages
    )
    state = hass.states.get("sensor.historical_stats_sensor_source")
    assert state.state == STATE_NO_DATA
