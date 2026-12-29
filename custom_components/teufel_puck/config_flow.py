"""Select a Matter or USB bridge."""

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import config_validation as cv

from . import DOMAIN
from .bridge import Bridge, BridgeError, devices
from .matter import SERIAL, speakers


class TeufelPuckConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Configure one player per bridge."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        """Require explicit acceptance of experimental encoder control."""
        ports = await self.hass.async_add_executor_job(devices)
        ports.update({key: f"Matter · {key[7:]}" for key in speakers(self.hass)})
        if self.hass.config_entries.async_loaded_entries("matter"):
            ports["manual"] = "Matter · enter serial number before pairing"
        if not ports:
            return self.async_abort(reason="no_bridge")
        errors = {}
        if user_input is not None:
            number = user_input["serial_number"]
            if not user_input["experimental"]:
                errors["experimental"] = "confirm"
            elif number == "manual":
                return await self.async_step_thread()
            elif number.startswith("matter:"):
                return await self._matter_entry(number)
            else:
                await self.async_set_unique_id(number)
                self._abort_if_unique_id_configured()
                try:
                    await self.hass.async_add_executor_job(Bridge(number).status)
                except BridgeError:
                    errors["base"] = "cannot_connect"
                else:
                    return self.async_create_entry(
                        title="Teufel Puck", data={"serial_number": number}
                    )
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required("serial_number"): vol.In(ports),
                    vol.Required("experimental", default=False): cv.boolean,
                }
            ),
            errors=errors,
        )

    async def _matter_entry(self, number):
        await self.async_set_unique_id(number)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title="Teufel Heimkino", data={"serial_number": number}
        )

    async def async_step_thread(self, user_input=None):
        errors = {}
        if user_input is not None:
            serial = user_input["serial_number"].strip().lower()
            if SERIAL.fullmatch(serial):
                return await self._matter_entry("matter:" + serial)
            errors["serial_number"] = "invalid_serial"
        return self.async_show_form(
            step_id="thread",
            data_schema=vol.Schema({vol.Required("serial_number"): str}),
            errors=errors,
        )
