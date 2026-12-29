"""Serialized USB transactions for the Makerdiary Teufel bridge."""

from threading import Lock
from time import monotonic

import serial
from serial.tools.list_ports import comports


class BridgeError(Exception):
    """The bridge could not confirm the requested operation."""


def devices() -> dict[str, str]:
    """Resolve USB identities afresh to handle port changes."""
    return {
        port.serial_number: port.device
        for port in comports()
        if (port.vid, port.pid, port.product)
        == (0xCAFE, 0x4011, "Teufel PUK USB Bridge")
        and port.serial_number
    }


def _request(port, command: str, timeout: float) -> str:
    port.write((command + "\r\n").encode("ascii"))
    deadline = monotonic() + timeout
    pending = bytearray()
    while monotonic() < deadline:
        pending.extend(port.read_until(b"\n", 512))
        if len(pending) > 512:
            raise BridgeError("Oversized USB response")
        if not pending.endswith(b"\n"):
            continue
        line = pending.decode("ascii", errors="replace").strip()
        pending.clear()
        if line.startswith(("usb=", "VALID_RESPONSE ", "NO_VALID_RESPONSE", "ERR")):
            return line
    raise BridgeError("USB response timed out")


class Bridge:
    """One transaction at a time, with no automatic command retries."""

    def __init__(self, serial_number: str) -> None:
        self.serial_number = serial_number
        self._lock = Lock()

    def status(self) -> None:
        self._transaction(0)

    def step(self, direction: int) -> None:
        if direction not in (-1, 1):
            raise ValueError("Only a single encoder step is supported")
        self._transaction(direction)

    def _transaction(self, direction: int) -> None:
        with self._lock:
            try:
                path = devices().get(self.serial_number)
                if not path:
                    raise BridgeError("USB bridge disconnected")
                with serial.Serial(
                    path, 115200, timeout=0.2, write_timeout=1, exclusive=True
                ) as port:
                    port.reset_input_buffer()
                    status = _request(port, "status", 3)
                    if not (
                        status == "usb=ready radio=ready"
                        or status.startswith(
                            "usb=ready radio=idle address=01:E6:29:48:0E "
                        )
                    ):
                        raise BridgeError("Unexpected bridge status")
                    if direction:
                        result = _request(port, f"rotate {direction}", 12)
                        command = "0x0a" if direction > 0 else "0x0b"
                        fields = result.lower().split()
                        if (
                            fields[0] != "valid_response"
                            or f"command={command}" not in fields
                            or "value=1" not in fields
                        ):
                            raise BridgeError(
                                "Volume step unconfirmed. Check the receiver before retrying."
                            )
            except OSError as err:
                raise BridgeError("USB communication failed") from err
