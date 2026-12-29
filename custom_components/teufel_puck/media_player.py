"""Expose only relative encoder steps. Bridge status is not receiver state."""

from datetime import timedelta

from homeassistant.components.media_player import (
    MediaPlayerDeviceClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo

from . import DOMAIN
from .bridge import BridgeError
from .matter import MatterBridge

SCAN_INTERVAL = timedelta(seconds=30)


async def async_setup_entry(hass, entry, async_add_entities):
    """Add one player."""
    bridge = entry.runtime_data
    if isinstance(bridge, MatterBridge):
        async_add_entities([ThreadPlayer(bridge)], update_before_add=True)
    else:
        async_add_entities([TeufelPlayer(bridge)])


class BasePlayer(MediaPlayerEntity):
    """A Puck with unknown receiver state."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_device_class = MediaPlayerDeviceClass.RECEIVER
    _attr_supported_features = MediaPlayerEntityFeature.VOLUME_STEP

    def __init__(self, bridge):
        self._bridge = bridge
        self.entity_id = "media_player.teufel_home_cinema"
        self._attr_unique_id = bridge.serial_number
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, bridge.serial_number)},
            name="Teufel Heimkino",
            manufacturer="Makerdiary",
            model="nRF52840 MDK USB Dongle",
        )


class ThreadPlayer(BasePlayer):
    """Expose the paired speaker without inferring amplifier state."""

    async def async_update(self):
        self._attr_available = self._bridge.available

    async def async_volume_up(self):
        await self._bridge.step(True)

    async def async_volume_down(self):
        await self._bridge.step(False)


class TeufelPlayer(BasePlayer):
    """Legacy USB transport."""

    def update(self):
        """Poll USB only and recover when the same dongle returns."""
        try:
            self._bridge.status()
        except BridgeError:
            self._attr_available = False
        else:
            self._attr_available = True

    def _step(self, direction):
        try:
            self._bridge.step(direction)
        except BridgeError as err:
            raise HomeAssistantError(str(err)) from err

    def volume_up(self):
        """Send one clockwise step."""
        self._step(1)

    def volume_down(self):
        """Send one counterclockwise step."""
        self._step(-1)
