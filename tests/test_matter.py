"""Use the real Matter command encoder and a simulated client."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.exceptions import HomeAssistantError

from custom_components.teufel_puck.matter import MatterBridge, speakers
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
                "0/40/5": "Teufel Puck Thread",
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
        ("0/40/5", "Puck Radio Probe"),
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
