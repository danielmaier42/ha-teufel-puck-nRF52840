"""Select a connected bridge and validate its USB protocol."""

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import config_validation as cv

from . import DOMAIN
from .bridge import Bridge, BridgeError, devices


class TeufelPuckConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Configure one player per bridge."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        """Require explicit acceptance of experimental encoder control."""
        ports = await self.hass.async_add_executor_job(devices)
        if not ports:
            return self.async_abort(reason="no_bridge")
        errors = {}
        if user_input is not None:
            number = user_input["serial_number"]
            await self.async_set_unique_id(number)
            self._abort_if_unique_id_configured()
            if not user_input["experimental"]:
                errors["experimental"] = "confirm"
            else:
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
