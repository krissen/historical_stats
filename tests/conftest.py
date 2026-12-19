"""Shared fixtures for the historical_stats tests."""

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

# Import the integration before Home Assistant's loader looks it up.
import custom_components.historical_stats  # noqa: F401
from custom_components.historical_stats.const import DOMAIN

SOURCE_ENTITY = "sensor.source"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(request):
    """Enable custom integrations in all tests.

    Recorder-backed tests request ``enable_custom_integrations`` themselves,
    after ``recorder_mock``: the recorder fixtures must be initialized before
    the hass fixture is created (pytest-homeassistant-custom-component #132).
    """
    if "recorder_mock" in request.fixturenames:
        yield
        return
    request.getfixturevalue("enable_custom_integrations")
    yield


@pytest.fixture
def make_entry():
    """Return a factory for historical_stats config entries."""

    def _make(points=None, data=None, options=None):
        return MockConfigEntry(
            domain=DOMAIN,
            title="Historical statistics: Source",
            data=(
                data
                if data is not None
                else {
                    "entity_id": SOURCE_ENTITY,
                    "update_interval": 30,
                    "friendly_name": "Source",
                }
            ),
            options=(
                options if options is not None else {"points": list(points or [])}
            ),
        )

    return _make
