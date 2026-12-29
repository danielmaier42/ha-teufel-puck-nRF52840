"""Exercise receiver calibration and one-shot commands with simulated hardware."""

import asyncio
from time import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.exceptions import HomeAssistantError

from custom_components.teufel_puck.media_player import ThreadPlayer
from custom_components.teufel_puck.receiver import (
    INPUTS,
    UNKNOWN,
    forward_steps,
    parse_cycle,
)


def test_cycle():
    for i, current in enumerate(INPUTS):
        for j, target in enumerate(INPUTS):
            assert forward_steps(INPUTS, current, target) == (j - i) % 6
    assert parse_cycle(", ".join(reversed(INPUTS))) == tuple(reversed(INPUTS))
    with pytest.raises(ValueError):
        parse_cycle("USB, AUX, AUX")
    with pytest.raises(HomeAssistantError):
        forward_steps(INPUTS, UNKNOWN, "USB")


def player_fixture():
    entry = SimpleNamespace(
        data={"power": "off", "source": "Optical In"},
        options={"power_control": True, "next_input": "button.next_input"},
    )
    bridge = SimpleNamespace(serial_number="fixture", available=True, step=AsyncMock())
    player = ThreadPlayer(bridge, entry)
    player.hass = MagicMock()
    player.hass.services.async_call = AsyncMock()
    player.hass.config_entries.async_update_entry.side_effect = lambda e, data: setattr(
        e, "data", data
    )
    player.async_write_ha_state = MagicMock()
    return player, entry, bridge


def test_power_and_duplicate():
    player, entry, bridge = player_fixture()
    asyncio.run(player.async_turn_on())
    asyncio.run(player.async_turn_on())
    bridge.step.assert_awaited_once_with(True, power=True)
    assert entry.data["power"] == "on"
    asyncio.run(player.async_turn_off())
    bridge.step.assert_awaited_with(False, power=True)
    assert entry.data["power"] == "off"


def test_feedback_and_auto_standby():
    player, entry, bridge = player_fixture()
    entry.options["power_feedback"] = "binary_sensor.receiver"
    sensor = player.hass.states.get.return_value
    sensor.state = "on"
    asyncio.run(player.async_turn_on())
    bridge.step.assert_not_called()
    sensor.state = "off"
    asyncio.run(player.async_turn_on())
    bridge.step.assert_awaited_once_with(True, power=True)
    sensor.state = "unavailable"
    with pytest.raises(HomeAssistantError):
        asyncio.run(player.async_turn_off())
    assert bridge.step.await_count == 1


def test_no_retry_after_error():
    player, entry, bridge = player_fixture()
    bridge.step.side_effect = HomeAssistantError("timeout")
    for _ in range(2):
        with pytest.raises(HomeAssistantError):
            asyncio.run(player.async_turn_on())
    assert entry.data["power"] == UNKNOWN
    bridge.step.assert_awaited_once()


def test_input_steps(monkeypatch):
    player, entry, _bridge = player_fixture()
    entry.data.update(power="on", power_time=time())
    monkeypatch.setattr(asyncio, "sleep", AsyncMock())
    press = player.hass.services.async_call
    asyncio.run(player.async_select_source("USB"))
    assert press.await_count == 2
    assert entry.data["source"] == "USB"
    asyncio.run(player.async_select_source("USB"))
    assert press.await_count == 2
    press.side_effect = [None, HomeAssistantError("lost")]
    with pytest.raises(HomeAssistantError):
        asyncio.run(player.async_select_source("Optical In"))
    assert entry.data["source"] == UNKNOWN
    assert press.await_count == 4


def test_expired_power():
    player, entry, bridge = player_fixture()
    entry.data.update(power="on", power_time=time() - 601)
    asyncio.run(player.async_update())
    assert player.state is None
    with pytest.raises(HomeAssistantError):
        asyncio.run(player.async_turn_on())
    bridge.step.assert_not_called()
