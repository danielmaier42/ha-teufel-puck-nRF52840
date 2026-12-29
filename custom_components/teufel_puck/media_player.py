"""Control the receiver without treating transport readiness as power."""

import asyncio
from datetime import timedelta
from time import time

from homeassistant.components.media_player import (
    MediaPlayerDeviceClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo

from . import DOMAIN
from .bridge import BridgeError
from .matter import MatterBridge
from .receiver import INPUTS, UNKNOWN, assumed_power, forward_steps

SCAN_INTERVAL = timedelta(seconds=30)


async def async_setup_entry(hass, entry, async_add_entities):
    """Add one player."""
    bridge = entry.runtime_data
    if isinstance(bridge, MatterBridge):
        async_add_entities([ThreadPlayer(bridge, entry)], update_before_add=True)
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

    def __init__(self, bridge, entry=None):
        super().__init__(bridge)
        self._entry = entry
        self._changing = False

    def _save(self, **changes):
        self.hass.config_entries.async_update_entry(
            self._entry, data={**self._entry.data, **changes}
        )

    def _power(self):
        feedback = self._entry.options.get("power_feedback")
        if feedback:
            state = self.hass.states.get(feedback)
            return state.state if state and state.state in ("on", "off") else UNKNOWN
        return assumed_power(self._entry.data)

    async def async_update(self):
        self._attr_available = self._bridge.available
        options = self._entry.options
        power = self._power()
        self._attr_state = MediaPlayerState(power) if power != UNKNOWN else None
        self._attr_assumed_state = not options.get("power_feedback")
        features = MediaPlayerEntityFeature.VOLUME_STEP
        if options.get("power_control") and power != UNKNOWN:
            features |= (
                MediaPlayerEntityFeature.TURN_ON | MediaPlayerEntityFeature.TURN_OFF
            )
        order = options.get("order", INPUTS)
        source = self._entry.data.get("source")
        self._attr_source = source if source in order else None
        self._attr_extra_state_attributes = {"assumed_input": self._attr_source}
        self._attr_source_list = None
        if options.get("next_input") and self._attr_source:
            self._attr_source_list = list(order)
            features |= MediaPlayerEntityFeature.SELECT_SOURCE
        self._attr_supported_features = features

    async def _set_power(self, on):
        current = self._power()
        target = "on" if on else "off"
        if not self._entry.options.get("power_control") or current == UNKNOWN:
            raise HomeAssistantError(
                "Confirm receiver power in Configure before using the center button."
            )
        if current == target:
            return
        if self._changing:
            raise HomeAssistantError("A receiver operation is in progress.")
        self._changing = True
        try:
            if not self._entry.options.get("power_feedback"):
                self._save(power=UNKNOWN)
            await self._bridge.step(on, power=True)
            if not self._entry.options.get("power_feedback"):
                self._save(power=target, power_time=time())
        finally:
            self._changing = False
            await self.async_update()
            self.async_write_ha_state()

    async def async_turn_on(self):
        await self._set_power(True)

    async def async_turn_off(self):
        await self._set_power(False)

    async def async_select_source(self, source):
        options = self._entry.options
        order = options.get("order", INPUTS)
        button = options.get("next_input")
        steps = forward_steps(order, self._entry.data.get("source"), source)
        if not steps:
            return
        if not button or self._changing or self._power() == "off":
            raise HomeAssistantError("Check receiver power and the next-input button.")
        self._changing = True
        try:
            self._save(source=UNKNOWN)
            for i in range(steps):
                if i:
                    await asyncio.sleep(0.7)
                state = self.hass.states.get(button)
                if (
                    state is None
                    or state.state == "unavailable"
                    or self._power() == "off"
                ):
                    raise HomeAssistantError(
                        "Input change interrupted. Confirm the current input."
                    )
                await self.hass.services.async_call(
                    button.partition(".")[0],
                    "press",
                    {"entity_id": button},
                    blocking=True,
                )
            self._save(source=source)
        finally:
            self._changing = False
            await self.async_update()
            self.async_write_ha_state()

    async def async_volume_up(self):
        if self._changing:
            raise HomeAssistantError("A receiver operation is in progress.")
        await self._bridge.step(True)

    async def async_volume_down(self):
        if self._changing:
            raise HomeAssistantError("A receiver operation is in progress.")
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
