"""Exercise receiver calibration and one-shot commands with simulated hardware."""

import asyncio
from time import time
from types import SimpleNamespace
from unittest.mock import ANY, AsyncMock, MagicMock

import pytest
from homeassistant.components.media_player import MediaPlayerEntityFeature as Feature
from homeassistant.exceptions import HomeAssistantError

from custom_components.teufel_puck.media_player import ThreadPlayer
from custom_components.teufel_puck.receiver import UNKNOWN


def player_fixture():
    entry = SimpleNamespace(
        data={"power": "off"},
        options={"power_control": True},
    )
    bridge = SimpleNamespace(
        serial_number="fixture",
        available=True,
        check_ready=MagicMock(),
        press=AsyncMock(),
    )
    bridge.press.side_effect = lambda **kwargs: kwargs["before_send"]()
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
    bridge.press.assert_awaited_once_with(hold=True, before_send=ANY)
    assert entry.data["power"] == "on"
    asyncio.run(player.async_turn_off())
    bridge.press.assert_awaited_with(hold=True, before_send=ANY)
    assert entry.data["power"] == "off"


def test_feedback_and_auto_standby():
    player, entry, bridge = player_fixture()
    entry.options["power_feedback"] = "binary_sensor.receiver"
    sensor = player.hass.states.get.return_value
    sensor.state = "on"
    asyncio.run(player.async_turn_on())
    bridge.press.assert_not_called()
    sensor.state = "off"
    asyncio.run(player.async_turn_on())
    bridge.press.assert_awaited_once_with(hold=True, before_send=ANY)
    sensor.state = "unavailable"
    with pytest.raises(HomeAssistantError):
        asyncio.run(player.async_turn_off())
    assert bridge.press.await_count == 1


def test_no_retry_after_error():
    player, entry, bridge = player_fixture()
    bridge.press.side_effect = ambiguous_send
    for _ in range(2):
        with pytest.raises(HomeAssistantError):
            asyncio.run(player.async_turn_on())
    assert entry.data["power"] == UNKNOWN
    bridge.press.assert_awaited_once()


def test_mute_and_unmute():
    player, _entry, bridge = player_fixture()
    asyncio.run(player.async_turn_on())
    assert (
        player.supported_features
        == Feature.TURN_ON
        | Feature.TURN_OFF
        | Feature.VOLUME_STEP
        | Feature.VOLUME_MUTE
    )
    assert player.source_list is None
    bridge.press.reset_mock()
    for target in (True, False):
        asyncio.run(player.async_mute_volume(target))
        asyncio.run(player.async_mute_volume(target))
        bridge.press.assert_awaited_once_with(hold=False, before_send=ANY)
        assert player.is_volume_muted is target
        bridge.press.reset_mock()


@pytest.mark.parametrize("power", ["off", UNKNOWN])
def test_no_mute_in_standby_or_unknown(power):
    player, entry, bridge = player_fixture()
    entry.data["power"] = power
    with pytest.raises(HomeAssistantError):
        asyncio.run(player.async_mute_volume(True))
    bridge.press.assert_not_called()


def test_ambiguous_mute():
    player, entry, bridge = player_fixture()
    entry.data.update(power="on", power_time=time())
    bridge.press.side_effect = ambiguous_send
    for _ in range(2):
        with pytest.raises(HomeAssistantError):
            asyncio.run(player.async_mute_volume(True))
    bridge.press.assert_awaited_once()
    assert player.is_volume_muted is None


def test_expired_power():
    player, entry, bridge = player_fixture()
    entry.data.update(power="on", power_time=time() - 601)
    asyncio.run(player.async_update())
    assert player.state is None
    with pytest.raises(HomeAssistantError):
        asyncio.run(player.async_turn_on())
    bridge.press.assert_not_called()


def test_rejoin_does_not_invalidate_power_or_mute():
    player, entry, bridge = player_fixture()
    entry.data.update(power="on", power_time=time(), muted=True)
    bridge.check_ready.side_effect = HomeAssistantError("rejoining")
    with pytest.raises(HomeAssistantError):
        asyncio.run(player.async_turn_off())
    with pytest.raises(HomeAssistantError):
        asyncio.run(player.async_mute_volume(False))
    assert entry.data["power"] == "on" and entry.data["muted"] is True
    bridge.press.assert_not_called()


def ambiguous_send(*, hold, before_send):
    before_send()
    raise HomeAssistantError("timeout")
