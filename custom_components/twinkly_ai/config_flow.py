"""Local configuration; no secrets are sent to GitHub."""
import ipaddress
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from .xled import Xled

class TwinklyAIConfigFlow(config_entries.ConfigFlow, domain="twinkly_ai"):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        if user_input is not None:
            try:
                ip = ipaddress.IPv4Address(user_input["host"])
                if not any(ip in ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
                    raise ValueError("private IPv4 required")
                entity = user_input["light_entity"]
                if not entity.startswith("light.") or self.hass.states.get(entity) is None:
                    errors["base"] = "invalid_entity"
                else:
                    info = await Xled(async_get_clientsession(self.hass), str(ip)).info()
                    if info.get("led_profile") != "RGBW" or not 1 <= int(info["number_of_led"]) <= 1200:
                        errors["base"] = "unsupported_device"
                    else:
                        return self.async_create_entry(title="Twinkly AI Director", data={"host": str(ip), "light_entity": entity})
            except Exception:
                errors["base"] = "cannot_connect"
        return self.async_show_form(step_id="user", data_schema=vol.Schema({
            vol.Required("host"): str,
            vol.Required("light_entity"): str,
        }), errors=errors)
