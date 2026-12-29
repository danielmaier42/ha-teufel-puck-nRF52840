"""Teufel Puck USB integration."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .bridge import Bridge, BridgeError

DOMAIN = "teufel_puck"
PLATFORMS = [Platform.MEDIA_PLAYER]
type PuckEntry = ConfigEntry[Bridge]


async def async_setup_entry(hass: HomeAssistant, entry: PuckEntry) -> bool:
    """Validate USB access without transmitting radio commands."""
    bridge = Bridge(entry.data["serial_number"])
    try:
        await hass.async_add_executor_job(bridge.status)
    except BridgeError as err:
        raise ConfigEntryNotReady(str(err)) from err
    entry.runtime_data = bridge
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: PuckEntry) -> bool:
    """Unload the player."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
