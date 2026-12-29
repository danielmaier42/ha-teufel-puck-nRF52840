"""Select a Matter or USB bridge."""

import re
from time import time

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import selector

from . import DOMAIN
from .bridge import Bridge, BridgeError, devices
from .matter import SERIAL, setup_status, speakers
from .receiver import INPUTS, UNKNOWN, assumed_power, parse_cycle


def pairing_field():
    return selector.TextSelector(
        selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
    )


def parse_pairing(value, serial):
    prefix, _, code = value.strip().partition(":")
    if prefix == serial and re.fullmatch(r"MT:[A-Z0-9.-]{19}", code):
        return code
    return None


def qr_schema(code):
    return vol.Schema(
        {
            vol.Optional("qr_code"): selector.QrCodeSelector(
                selector.QrCodeSelectorConfig(data=code, scale=7)
            )
        }
    )


class TeufelPuckConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Configure one player per bridge."""

    VERSION = 1

    @classmethod
    @callback
    def async_supports_options_flow(cls, config_entry):
        return config_entry.data["serial_number"].startswith("matter:")

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return PairingOptions()

    async def async_step_user(self, user_input=None):
        """Require explicit acceptance of experimental encoder control."""
        ports = await self.hass.async_add_executor_job(devices)
        ports.update({key: f"Matter · {key[7:]}" for key in speakers(self.hass)})
        if self.hass.config_entries.async_loaded_entries("matter"):
            ports["manual"] = "Matter · use pairing file or serial number"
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
            serial = user_input.get("serial_number", "").strip().lower()
            pairing = user_input.get("pairing", "").strip()
            if pairing:
                serial = serial or pairing.partition(":")[0]
                code = parse_pairing(pairing, serial)
                if code and SERIAL.fullmatch(serial):
                    self._number = "matter:" + serial
                    self._code = code
                    await self.async_set_unique_id(self._number)
                    self._abort_if_unique_id_configured()
                    return await self.async_step_scan()
                errors["pairing"] = "invalid_pairing"
            elif SERIAL.fullmatch(serial):
                return await self._matter_entry("matter:" + serial)
            else:
                errors["serial_number"] = "invalid_serial"
        return self.async_show_form(
            step_id="thread",
            data_schema=vol.Schema(
                {
                    vol.Optional("serial_number"): str,
                    vol.Optional("pairing"): pairing_field(),
                }
            ),
            errors=errors,
        )

    async def async_step_scan(self, user_input=None):
        if user_input is None:
            return self.async_show_form(
                step_id="scan",
                data_schema=qr_schema(self._code),
                description_placeholders={
                    "status": setup_status(self.hass, self._number)
                },
            )
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title="Teufel Heimkino",
            data={"serial_number": self._number, "pairing_code": self._code},
        )


class PairingOptions(config_entries.OptionsFlow):
    """Show the private setup code only inside the configuration dialog."""

    async def async_step_init(self, user_input=None):
        entry = self.config_entry
        if user_input and user_input.get("receiver"):
            return await self.async_step_receiver()
        if entry.data.get("pairing_code"):
            return await self.async_step_scan()
        errors = {}
        if user_input is not None:
            serial = entry.data["serial_number"].removeprefix("matter:")
            code = parse_pairing(user_input.get("pairing", ""), serial)
            if code:
                self.hass.config_entries.async_update_entry(
                    entry, data={**entry.data, "pairing_code": code}
                )
                return await self.async_step_scan()
            errors["pairing"] = "invalid_pairing"
        return self.async_show_form(
            step_id="init",
            description_placeholders={
                "status": setup_status(self.hass, entry.data["serial_number"])
            },
            data_schema=vol.Schema(
                {
                    vol.Optional("pairing"): pairing_field(),
                    vol.Optional("receiver", default=False): bool,
                }
            ),
            errors=errors,
        )

    async def async_step_scan(self, user_input=None):
        entry = self.config_entry
        if user_input is not None:
            if user_input.get("receiver"):
                return await self.async_step_receiver()
            if user_input.get("refresh") and not user_input.get("forget"):
                return await self.async_step_scan()
            if user_input.get("forget"):
                data = dict(entry.data)
                data.pop("pairing_code", None)
                self.hass.config_entries.async_update_entry(entry, data=data)
            return self.async_create_entry(data=dict(entry.options))
        return self.async_show_form(
            step_id="scan",
            description_placeholders={
                "status": setup_status(self.hass, entry.data["serial_number"])
            },
            data_schema=qr_schema(entry.data["pairing_code"]).extend(
                {
                    vol.Optional("receiver", default=False): bool,
                    vol.Optional("refresh", default=False): bool,
                    vol.Optional("forget", default=False): bool,
                }
            ),
        )

    async def async_step_receiver(self, user_input=None):
        entry = self.config_entry
        errors = {}
        if user_input is not None:
            try:
                order = parse_cycle(user_input["order"])
            except ValueError:
                errors["order"] = "invalid_order"
            else:
                data = dict(entry.data)
                data.update(
                    power_time=time(),
                    power=user_input["power"],
                    source=user_input["source"],
                )
                self.hass.config_entries.async_update_entry(entry, data=data)
                return self.async_create_entry(
                    data={
                        "order": list(order),
                        "next_input": user_input.get("next_input"),
                        "power_feedback": user_input.get("power_feedback"),
                        "power_control": user_input.get("power_control", False),
                    }
                )
        feedback = entry.options.get("power_feedback")
        feedback_field = (
            vol.Optional("power_feedback", description={"suggested_value": feedback})
            if feedback
            else vol.Optional("power_feedback")
        )
        next_button = entry.options.get("next_input")
        button_field = (
            vol.Optional("next_input", description={"suggested_value": next_button})
            if next_button
            else vol.Optional("next_input")
        )
        return self.async_show_form(
            step_id="receiver",
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Required("power", default=assumed_power(entry.data)): vol.In(
                        [UNKNOWN, "on", "off"]
                    ),
                    vol.Optional(
                        "power_control",
                        default=entry.options.get("power_control", False),
                    ): bool,
                    vol.Required(
                        "source", default=entry.data.get("source", UNKNOWN)
                    ): vol.In([UNKNOWN, *INPUTS]),
                    vol.Required(
                        "order", default=", ".join(entry.options.get("order", INPUTS))
                    ): str,
                    feedback_field: selector.EntitySelector(
                        selector.EntitySelectorConfig(domain="binary_sensor")
                    ),
                    button_field: selector.EntitySelector(
                        selector.EntitySelectorConfig(domain=["button", "input_button"])
                    ),
                }
            ),
        )
