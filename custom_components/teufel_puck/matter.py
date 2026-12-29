"""Access only commissioned Teufel speakers through Home Assistant's Matter client."""

import asyncio
import re
from time import monotonic

from homeassistant.exceptions import HomeAssistantError

PRODUCT = "Teufel Puck Thread"
SERIAL = re.compile("[0-9a-f]{16}")


def speakers(hass):
    """Exclude test lights, unrelated devices and duplicate serial numbers."""
    found = {}
    for entry in hass.config_entries.async_loaded_entries("matter"):
        client = entry.runtime_data.adapter.matter_client
        for node in client.get_nodes():
            attrs = node.node_data.attributes
            serial = attrs.get("0/40/15")
            if (
                attrs.get("0/40/2") == 0xFFF1
                and attrs.get("0/40/4") == 0x8005
                and attrs.get("0/40/5") == PRODUCT
                and isinstance(serial, str)
                and SERIAL.fullmatch(serial)
                and any(
                    isinstance(item, dict) and item.get("0", item.get(0)) == 34
                    for item in attrs.get("1/29/0") or []
                )
            ):
                key = "matter:" + serial
                found[key] = None if key in found else (client, node)
    return {key: pair for key, pair in found.items() if pair}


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

    async def step(self, up):
        pair = speakers(self.hass).get(self.serial_number)
        if not pair or not pair[1].available:
            raise HomeAssistantError(
                "Pair the Thread bridge in Matter and check connectivity."
            )
        if self._busy or monotonic() < self._ready_at:
            raise HomeAssistantError("Wait for the bridge to rejoin Thread.")

        from chip.clusters.Objects import LevelControl
        from matter_server.client.exceptions import MatterClientException
        from matter_server.common.errors import MatterError

        client, node = pair
        mode = LevelControl.Enums.StepModeEnum
        command = LevelControl.Commands.Step(
            stepMode=mode.kUp if up else mode.kDown, stepSize=1, transitionTime=0
        )
        self._busy = True
        try:
            async with asyncio.timeout(12):
                current = await client.read_attribute(node.node_id, "0/40/15")
                if current.get("0/40/15") != self.serial_number.removeprefix("matter:"):
                    raise HomeAssistantError("Unexpected Matter device identity.")
                await client.send_device_command(
                    node_id=node.node_id,
                    endpoint_id=1,
                    command=command,
                    interaction_timeout_ms=4000,
                )
        except (MatterClientException, MatterError, TimeoutError, OSError) as err:
            raise HomeAssistantError(
                "Matter step unconfirmed. Check the receiver before retrying."
            ) from err
        finally:
            self._busy = False
            self._ready_at = monotonic() + 8
