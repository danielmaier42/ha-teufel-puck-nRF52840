"""Access only commissioned Teufel speakers through Home Assistant's Matter client."""

import asyncio
import re
from time import monotonic

from homeassistant.exceptions import HomeAssistantError

PRODUCT = "Teufel Puck Thread"
SERIAL = re.compile("[0-9a-f]{16}")


def _candidates(hass):
    """Keep duplicate identities blocked even if one of the nodes is offline."""
    found = {}
    for entry in hass.config_entries.async_loaded_entries("matter"):
        client = entry.runtime_data.adapter.matter_client
        for node in client.get_nodes():
            attrs = node.node_data.attributes
            serial = attrs.get("0/40/15")
            if (
                attrs.get("0/40/2") == 0xFFF1
                and attrs.get("0/40/4") == 0x8005
                and attrs.get("0/40/3") == PRODUCT
                and isinstance(serial, str)
                and SERIAL.fullmatch(serial)
                and isinstance(attrs.get("1/29/0"), (list, tuple))
                and any(
                    isinstance(item, dict) and item.get("0", item.get(0)) == 34
                    for item in attrs.get("1/29/0") or []
                )
            ):
                key = "matter:" + serial
                found[key] = None if key in found else (client, node)
    return found


def speakers(hass):
    """Offer only unambiguous endpoints."""
    return {key: pair for key, pair in _candidates(hass).items() if pair}


def setup_status(hass, number):
    """Check cached identity without starting another pairing attempt."""
    if not hass.config_entries.async_loaded_entries("matter"):
        return "Matter is not loaded. Wait for it to reconnect before pairing."
    candidates = _candidates(hass)
    if number not in candidates:
        return "Waiting for this bridge in Matter. For a new bridge, scan the QR code in the companion app. If setup stalls, check the Matter device list before retrying."
    pair = candidates[number]
    if pair is None:
        return "Multiple Matter speakers have this serial number. Control is blocked. Check the device list before changing a pairing."
    if not pair[1].available:
        return "Paired but offline. Check USB power and Thread connectivity. Do not pair again."
    return "Connected to Matter. No further pairing is needed."


class MatterBridge:
    """Resolve the current node again after every Matter reload or reconnect."""

    def __init__(self, hass, serial_number):
        self.hass = hass
        self.serial_number = serial_number
        self._busy = False
        self._ready_at = 0.0

    @property
    def available(self):
        pair = speakers(self.hass).get(self.serial_number)
        return bool(pair and pair[1].available)

    def check_ready(self):
        """Reject a local cooldown before changing optimistic state."""
        if self._busy or monotonic() < self._ready_at:
            raise HomeAssistantError("Wait for the bridge to rejoin Thread.")

    async def press(self, *, hold, before_send=None):
        """Firmware 300 maps Step up to click and Step down to hold."""
        await self.step(not hold, center=True, before_send=before_send)

    async def step(self, up, *, center=False, before_send=None):
        pair = speakers(self.hass).get(self.serial_number)
        if not pair or not pair[1].available:
            raise HomeAssistantError(
                "Pair the Thread bridge in Matter and check connectivity."
            )
        self.check_ready()

        from chip.clusters.Objects import LevelControl
        from matter_server.client.exceptions import MatterClientException
        from matter_server.common.errors import MatterError

        client, node = pair
        mode = LevelControl.Enums.StepModeEnum
        command = LevelControl.Commands.Step(
            stepMode=mode.kUp if up else mode.kDown,
            stepSize=1,
            transitionTime=0x5450 if center else 0,
        )
        dispatched = False
        self._busy = True
        try:
            async with asyncio.timeout(12):
                current = await client.read_attribute(node.node_id, "0/40/15")
                if current.get("0/40/15") != self.serial_number.removeprefix("matter:"):
                    raise HomeAssistantError("Unexpected Matter device identity.")
                if center:
                    version = await client.read_attribute(node.node_id, "0/40/9")
                    if version.get("0/40/9") != 300:
                        raise HomeAssistantError(
                            "The center button requires the matching 0.3.0 bridge firmware."
                        )
                if before_send is not None:
                    before_send()
                dispatched = True
                await client.send_device_command(
                    node_id=node.node_id,
                    endpoint_id=1,
                    command=command,
                    interaction_timeout_ms=4000,
                )
        except (MatterClientException, MatterError, TimeoutError, OSError) as err:
            if not dispatched:
                raise HomeAssistantError(
                    "Matter bridge check failed. No command was sent. Wait for Thread to reconnect."
                ) from err
            raise HomeAssistantError(
                "Matter step unconfirmed. Check the receiver before retrying."
            ) from err
        finally:
            self._busy = False
            if dispatched:
                self._ready_at = monotonic() + 8
