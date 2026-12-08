"""Set up a receiver from the Home Assistant interface."""

import logging

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PORT

from .const import DEFAULT_PORT, DOMAIN
from .coordinator import async_probe

_LOGGER = logging.getLogger(__name__)


class OnkyoLocalConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1
    MINOR_VERSION = 1

    def _core_in_use(self, host: str) -> bool:
        return any(entry.disabled_by is None and entry.data.get(CONF_HOST, "").lower() == host.lower()
                   for entry in self.hass.config_entries.async_entries("onkyo"))

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = user_input[CONF_PORT]
            if self._core_in_use(host):
                errors["base"] = "core_in_use"
            else:
                try:
                    info = await async_probe(host, port)
                except (OSError, TimeoutError, ValueError):
                    errors["base"] = "cannot_connect"
                except Exception:
                    _LOGGER.exception("Unexpected receiver setup error")
                    errors["base"] = "unknown"
                else:
                    await self.async_set_unique_id(info.identifier or host.lower())
                    self._abort_if_unique_id_configured()
                    name = user_input.get(CONF_NAME, "").strip() or info.model
                    return self.async_create_entry(title=name, data={CONF_HOST: host, CONF_PORT: port, CONF_NAME: name})
        defaults = user_input or {}
        return self.async_show_form(step_id="user", data_schema=vol.Schema({
            vol.Required(CONF_HOST, default=defaults.get(CONF_HOST, "")): str,
            vol.Required(CONF_PORT, default=defaults.get(CONF_PORT, DEFAULT_PORT)): vol.All(vol.Coerce(int), vol.Range(min=1, max=65535)),
            vol.Optional(CONF_NAME, default=defaults.get(CONF_NAME, "Onkyo")): str,
        }), errors=errors)

    async def async_step_reconfigure(self, user_input=None):
        entry = self._get_reconfigure_entry()
        errors = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            if self._core_in_use(host):
                errors["base"] = "core_in_use"
            else:
                try:
                    info = await async_probe(host, user_input[CONF_PORT])
                except (OSError, TimeoutError, ValueError):
                    errors["base"] = "cannot_connect"
                else:
                    await self.async_set_unique_id(info.identifier or host.lower())
                    self._abort_if_unique_id_mismatch()
                    return self.async_update_reload_and_abort(entry, data_updates={
                        CONF_HOST: host, CONF_PORT: user_input[CONF_PORT],
                    })
        defaults = user_input or entry.data
        return self.async_show_form(step_id="reconfigure", data_schema=vol.Schema({
            vol.Required(CONF_HOST, default=defaults[CONF_HOST]): str,
            vol.Required(CONF_PORT, default=defaults.get(CONF_PORT, DEFAULT_PORT)): vol.All(vol.Coerce(int), vol.Range(min=1, max=65535)),
        }), errors=errors)
