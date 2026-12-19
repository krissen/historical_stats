"""Tests for historical_stats entry setup and unload."""

from unittest.mock import AsyncMock, patch

from custom_components.historical_stats import async_unload_entry


async def test_unload_returns_platform_result(
    recorder_mock, enable_custom_integrations, hass, make_entry
):
    """Bug 9: a failed platform unload must not be reported as success."""
    entry = make_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)

    with patch.object(
        hass.config_entries,
        "async_unload_platforms",
        AsyncMock(return_value=False),
    ):
        assert await async_unload_entry(hass, entry) is False
