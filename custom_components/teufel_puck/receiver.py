"""Optimistic receiver state. USB readiness and Matter are independent of power."""

from time import time

UNKNOWN = "Unknown"


def assumed_power(data):
    """Expire wake estimates without ever assuming silence or automatic standby."""
    if data.get("power") == "off":
        return "off"
    if data.get("power") == "on" and 0 <= time() - data.get("power_time", 0) < 600:
        return "on"
    return UNKNOWN
