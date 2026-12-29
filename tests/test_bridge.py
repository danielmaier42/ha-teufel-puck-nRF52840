"""Simulate the USB device. Never access a physical radio in tests."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from homeassistant.components.media_player import MediaPlayerEntityFeature
from homeassistant.exceptions import HomeAssistantError

from custom_components.teufel_puck import bridge
from custom_components.teufel_puck.media_player import TeufelPlayer

IDLE = b"usb=ready radio=idle address=01:E6:29:48:0E channels=2,26,42,59,79\r\n"


@pytest.fixture
def usb(monkeypatch):
    device = SimpleNamespace(
        vid=0xCAFE,
        pid=0x4011,
        product="Teufel PUK USB Bridge",
        serial_number="fixture",
        device="/dev/fixture",
    )
    monkeypatch.setattr(bridge, "comports", lambda: [device])
    factory = MagicMock()
    monkeypatch.setattr(bridge.serial, "Serial", factory)
    return device, factory, factory.return_value.__enter__.return_value


def test_reconnect_and_state(usb):
    device, factory, port = usb
    player = TeufelPlayer(bridge.Bridge("fixture"))
    device.product = "Unrelated CDC device"
    player.update()
    assert not player.available
    factory.assert_not_called()
    device.product = "Teufel PUK USB Bridge"
    device.device = "/dev/changed"
    port.read_until.side_effect = [b"READY banner\n", IDLE[:15], IDLE[15:]]
    player.update()
    assert player.available
    assert factory.call_args.args[0] == device.device
    assert player.state is player.source is player.volume_level is None
    assert player.supported_features == MediaPlayerEntityFeature.VOLUME_STEP
    port.write.assert_called_once_with(b"status\r\n")


@pytest.mark.parametrize(("direction", "code"), [(1, "0A"), (-1, "0b")])
def test_one_step(usb, direction, code):
    port = usb[2]
    port.read_until.side_effect = [
        b"usb=ready radio=ready\n",
        f"VALID_RESPONSE command=0x{code} value=1 link_ack=1\r\n".encode(),
    ]
    player = TeufelPlayer(bridge.Bridge("fixture"))
    (player.volume_up if direction > 0 else player.volume_down)()
    assert [c.args[0] for c in port.write.call_args_list] == [
        b"status\r\n",
        f"rotate {direction}\r\n".encode(),
    ]


@pytest.mark.parametrize(
    "reply",
    [
        b"NO_VALID_RESPONSE\n",
        b"ERR radio\n",
        b"VALID_RESPONSE command=0x0b value=1\n",
        b"VALID_RESPONSE command=0x0a value=2\n",
    ],
)
def test_no_retry(usb, reply):
    port = usb[2]
    port.read_until.side_effect = [IDLE, reply]
    with pytest.raises(HomeAssistantError):
        TeufelPlayer(bridge.Bridge("fixture")).volume_up()
    assert port.write.call_count == 2


def test_timeout(monkeypatch, usb):
    ticks = iter([0, 1, 2, 15])
    monkeypatch.setattr(bridge, "monotonic", lambda: next(ticks))
    usb[2].read_until.side_effect = [IDLE]
    with pytest.raises(bridge.BridgeError, match="timed out"):
        bridge.Bridge("fixture").step(1)
    assert usb[2].write.call_count == 2


def test_bad_status(usb):
    usb[2].read_until.return_value = b"usb=ready radio=error\n"
    with pytest.raises(bridge.BridgeError):
        bridge.Bridge("fixture").step(-1)
    usb[2].write.assert_called_once_with(b"status\r\n")


@pytest.mark.parametrize("thread", [False, True])
def test_lifecycle(usb, tmp_path, thread, monkeypatch):
    import asyncio
    from pathlib import Path

    from homeassistant import auth, bootstrap, config_entries, loader
    from homeassistant.core import CoreState, HomeAssistant
    from homeassistant.setup import async_setup_component

    usb[2].read_until.return_value = IDLE
    (tmp_path / "custom_components").symlink_to(
        Path(__file__).resolve().parents[1] / "custom_components"
    )

    async def run():
        hass = HomeAssistant(str(tmp_path))
        try:
            loader.async_setup(hass)
            hass.config_entries = config_entries.ConfigEntries(hass, {})
            await bootstrap.async_load_base_functionality(hass)
            hass.auth = await auth.auth_manager_from_config(hass, [], [])
            for component in (
                "homeassistant",
                "persistent_notification",
                "media_player",
            ):
                assert await async_setup_component(hass, component, {})
            hass.state = CoreState.running
            if thread:
                original = hass.config_entries.async_loaded_entries
                adapter = MagicMock()
                adapter.matter_client.get_nodes.return_value = []
                matter_entry = SimpleNamespace(
                    runtime_data=SimpleNamespace(adapter=adapter)
                )
                monkeypatch.setattr(
                    config_entries.ConfigEntries,
                    "async_loaded_entries",
                    lambda self, domain: (
                        [matter_entry] if domain == "matter" else original(domain)
                    ),
                )
                monkeypatch.setattr(bridge, "comports", list)
            flow = hass.config_entries.flow
            form = await flow.async_init("teufel_puck", context={"source": "user"})
            data = {
                "serial_number": "manual" if thread else "fixture",
                "experimental": False,
            }
            rejected = await flow.async_configure(form["flow_id"], data)
            assert rejected["errors"] == {"experimental": "confirm"}
            data["experimental"] = True
            result = await flow.async_configure(form["flow_id"], data)
            await hass.async_block_till_done()
            if thread:
                assert result["step_id"] == "thread"
                result = await flow.async_configure(
                    result["flow_id"], {"serial_number": "bad"}
                )
                assert result["errors"] == {"serial_number": "invalid_serial"}
                result = await flow.async_configure(
                    result["flow_id"], {"serial_number": "0123456789abcdef"}
                )
                await hass.async_block_till_done()
            entry = result["result"]
            assert entry.state == config_entries.ConfigEntryState.LOADED
            player = hass.states.get("media_player.teufel_home_cinema")
            assert player is not None, hass.states.async_entity_ids("media_player")
            assert player.state == ("unavailable" if thread else "unknown")
            assert player.attributes["friendly_name"] == "Teufel Heimkino"
            if thread:
                options = hass.config_entries.options
                form = await options.async_init(entry.entry_id)
                assert form["step_id"] == "init"
                code = "MT:" + "A" * 19
                rejected = await options.async_configure(
                    form["flow_id"], {"pairing": "f" * 16 + ":" + code}
                )
                assert rejected["errors"] == {"pairing": "invalid_pairing"}
                scan = await options.async_configure(
                    form["flow_id"], {"pairing": "0123456789abcdef:" + code}
                )
                assert scan["step_id"] == "scan"
                assert "Waiting" in scan["description_placeholders"]["status"]
                scan = await options.async_configure(scan["flow_id"], {"refresh": True})
                assert scan["step_id"] == "scan"
                assert scan["data_schema"].schema["qr_code"].config["data"] == code
                await options.async_configure(scan["flow_id"], {})
                assert code not in str(player.attributes)
                scan = await options.async_init(entry.entry_id)
                assert scan["step_id"] == "scan"
                calibration = await options.async_configure(
                    scan["flow_id"], {"receiver": True}
                )
                assert calibration["step_id"] == "receiver"
                result = await options.async_configure(
                    calibration["flow_id"],
                    {
                        "source": "Optical In",
                        "power": "off",
                        "power_control": True,
                        "order": "Line In 5.1, AUX, Coaxial In, Optical In, Bluetooth, USB",
                    },
                )
                assert result["type"] == "create_entry"
                assert entry.data["source"] == "Optical In"
                assert entry.options["power_control"]
                scan = await options.async_init(entry.entry_id)
                await options.async_configure(scan["flow_id"], {"forget": True})
                assert "pairing_code" not in entry.data
            assert await hass.config_entries.async_reload(entry.entry_id)
            await hass.async_block_till_done()
            assert entry.state == config_entries.ConfigEntryState.LOADED
            await hass.config_entries.async_remove(entry.entry_id)
            await hass.async_block_till_done()
            assert not hass.states.async_entity_ids("media_player")
            if thread:
                start = await flow.async_init("teufel_puck", context={"source": "user"})
                setup = await flow.async_configure(start["flow_id"], data)
                scan = await flow.async_configure(
                    setup["flow_id"], {"pairing": "0123456789abcdef:" + code}
                )
                assert scan["step_id"] == "scan"
                created = await flow.async_configure(scan["flow_id"], {})
                assert created["result"].data["pairing_code"] == code
                await hass.async_block_till_done()
                await hass.config_entries.async_remove(created["result"].entry_id)
        finally:
            await hass.async_stop(force=True)

    asyncio.run(run())
    assert all(call.args == (b"status\r\n",) for call in usb[2].write.call_args_list)
