"""Teufel Puck integration."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .bridge import Bridge, BridgeError
from .matter import MatterBridge

DOMAIN = "teufel_puck"
PLATFORMS = [Platform.MEDIA_PLAYER]
type PuckEntry = ConfigEntry[Bridge | MatterBridge]


async def async_setup_entry(hass: HomeAssistant, entry: PuckEntry) -> bool:
    """Prepare the transport without transmitting radio commands."""
    number = entry.data["serial_number"]
    if number.startswith("matter:"):
        entry.runtime_data = MatterBridge(hass, number)
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        return True
    bridge = Bridge(number)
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
