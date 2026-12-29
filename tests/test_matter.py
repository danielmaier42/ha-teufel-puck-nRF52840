"""Use the real Matter command encoder and a simulated client."""

import asyncio
from time import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from chip.clusters.Objects import BasicInformation
from homeassistant.exceptions import HomeAssistantError

from custom_components.teufel_puck.matter import MatterBridge, setup_status, speakers
from custom_components.teufel_puck.media_player import ThreadPlayer

SERIAL = "0123456789abcdef"
KEY = f"matter:{SERIAL}"


def fixture_client():
    node = SimpleNamespace(
        available=True,
        node_id=42,
        node_data=SimpleNamespace(
            attributes={
                "0/40/2": 65521,
                "0/40/4": 32773,
                f"0/40/{BasicInformation.Attributes.ProductName.attribute_id}": "Teufel Puck Thread",
                f"0/40/{BasicInformation.Attributes.NodeLabel.attribute_id}": "",
                "0/40/15": SERIAL,
                "1/29/0": [{"0": 34, "1": 1}],
            }
        ),
    )
    client = MagicMock()
    client.get_nodes.return_value = [node]
    client.read_attribute = AsyncMock(return_value={"0/40/15": SERIAL})
    client.send_device_command = AsyncMock()
    hass = MagicMock()
    entry = MagicMock()
    entry.runtime_data.adapter.matter_client = client
    hass.config_entries.async_loaded_entries.return_value = [entry]
    return hass, client, node


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("0/40/2", 1),
        ("0/40/4", 0),
        ("0/40/3", "Puck Radio Probe"),
        ("0/40/15", None),
        ("1/29/0", [{"0": 257}]),
    ],
)
def test_unrelated_node(path, value):
    hass, client, node = fixture_client()
    node.node_data.attributes[path] = value
    assert not speakers(hass)
    client.read_attribute.assert_not_called()


@pytest.mark.parametrize("up", [True, False])
def test_single_step(up):
    hass, client, _node = fixture_client()
    player = ThreadPlayer(MatterBridge(hass, KEY))
    step = player.async_volume_up if up else player.async_volume_down
    asyncio.run(step())
    args = client.send_device_command.await_args.kwargs
    assert (args["node_id"], args["endpoint_id"]) == (42, 1)
    cmd = args["command"]
    assert (
        cmd.cluster_id,
        cmd.command_id,
        cmd.stepMode,
        cmd.stepSize,
        cmd.transitionTime,
    ) == (8, 2, 0 if up else 1, 1, 0)
    with pytest.raises(HomeAssistantError):
        asyncio.run(step())
    client.send_device_command.assert_awaited_once()


def test_reconnect_and_ambiguity():
    hass, client, node = fixture_client()
    bridge = MatterBridge(hass, KEY)
    client.get_nodes.return_value = []
    assert not bridge.available
    client.get_nodes.return_value = [node, node]
    assert not bridge.available
    client.get_nodes.return_value = [node]
    node.available = False
    assert not bridge.available
    node.available = True
    assert bridge.available
    client.read_attribute.return_value = {"0/40/15": "other"}
    with pytest.raises(HomeAssistantError):
        asyncio.run(bridge.step(True))
    client.send_device_command.assert_not_called()


def test_no_retry():
    hass, client, _node = fixture_client()
    client.send_device_command.side_effect = TimeoutError
    with pytest.raises(HomeAssistantError):
        asyncio.run(MatterBridge(hass, KEY).step(False))
    client.send_device_command.assert_awaited_once()


def test_label_does_not_determine_product():
    hass, _client, node = fixture_client()
    attrs = node.node_data.attributes
    attrs["0/40/5"] = "Living room"
    assert KEY in speakers(hass)
    attrs["0/40/5"] = "Teufel Puck Thread"
    del attrs["0/40/3"]
    assert not speakers(hass)


def test_setup_status_never_sends_or_pairs():
    hass, client, node = fixture_client()
    assert "Connected" in setup_status(hass, KEY)
    node.available = False
    assert "offline" in setup_status(hass, KEY)
    client.get_nodes.return_value = [node, node]
    assert "blocked" in setup_status(hass, KEY)
    client.get_nodes.return_value = []
    assert "Waiting" in setup_status(hass, KEY)
    hass.config_entries.async_loaded_entries.return_value = []
    assert "not loaded" in setup_status(hass, KEY)
    assert all(call[0] == "get_nodes" for call in client.method_calls)


@pytest.mark.parametrize("version", [0, 300])
@pytest.mark.parametrize("hold", [True, False])
def test_center_requires_matching_version(version, hold):
    hass, client, _node = fixture_client()
    client.read_attribute.side_effect = [{"0/40/15": SERIAL}, {"0/40/9": version}]
    bridge = MatterBridge(hass, KEY)
    if version == 300:
        asyncio.run(bridge.press(hold=hold))
        command = client.send_device_command.await_args.kwargs["command"]
        assert command.transitionTime == 0x5450 and command.stepMode == int(hold)
    else:
        with pytest.raises(HomeAssistantError):
            asyncio.run(bridge.press(hold=hold))
        client.send_device_command.assert_not_called()


@pytest.mark.parametrize("mute", [True, False])
@pytest.mark.parametrize("fail_at", ["serial", "version", "command"])
def test_failed_read_preserves_player_state(mute, fail_at):
    hass, client, _node = fixture_client()
    entry = SimpleNamespace(
        data={"power": "on", "power_time": time(), "muted": False},
        options={"power_control": True},
    )
    player = ThreadPlayer(MatterBridge(hass, KEY), entry)
    player.hass = hass
    player.async_write_ha_state = MagicMock()
    hass.config_entries.async_update_entry.side_effect = lambda e, data: setattr(
        e, "data", data
    )
    client.read_attribute.side_effect = [
        TimeoutError if fail_at == "serial" else {"0/40/15": SERIAL},
        TimeoutError if fail_at == "version" else {"0/40/9": 300},
    ]
    client.send_device_command.side_effect = TimeoutError
    with pytest.raises(
        HomeAssistantError,
        match="unconfirmed" if fail_at == "command" else "No command was sent",
    ):
        asyncio.run(player.async_mute_volume(True) if mute else player.async_turn_off())
    if fail_at == "command":
        client.send_device_command.assert_awaited_once()
        assert (player.is_volume_muted if mute else player.state) is None
    else:
        client.send_device_command.assert_not_called()
        assert player.state == "on" and player.is_volume_muted is False
        hass.config_entries.async_update_entry.assert_not_called()
