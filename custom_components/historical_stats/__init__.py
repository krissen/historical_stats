"""Home Assistant custom integration for configurable historical statistics."""

from .const import PLATFORMS


async def async_setup_entry(hass, entry):
    """Set up the integration and reload when options change."""
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_reload_entry(hass, entry):
    """Reload the config entry when its options are updated."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass, entry):
    """Unload the integration."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
