"""Optimistic receiver state. USB readiness and Matter are independent of power."""

from time import time

from homeassistant.exceptions import HomeAssistantError

INPUTS = ("Line In 5.1", "AUX", "Coaxial In", "Optical In", "Bluetooth", "USB")
UNKNOWN = "Unknown"


def parse_cycle(text):
    """Allow calibration to the actual receiver's order, excluding duplicate inputs."""
    order = tuple(value.strip() for value in text.split(","))
    if len(order) != len(INPUTS) or set(order) != set(INPUTS):
        raise ValueError("List every input exactly once.")
    return order


def forward_steps(order, current, target):
    if current not in order or target not in order:
        raise HomeAssistantError(
            "Set the actual input in Configure before changing sources."
        )
    return (order.index(target) - order.index(current)) % len(order)


def assumed_power(data):
    """Expire wake estimates without ever assuming silence or automatic standby."""
    if data.get("power") == "off":
        return "off"
    if data.get("power") == "on" and 0 <= time() - data.get("power_time", 0) < 600:
        return "on"
    return UNKNOWN
