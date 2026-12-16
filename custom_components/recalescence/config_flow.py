"""Config and options flow."""

from __future__ import annotations

import secrets
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.util import slugify

from .const import (
    CONF_FRAME_ID,
    CONF_MEDIA_FOLDER,
    CONF_NAME,
    CONF_TOKEN,
    DOMAIN,
)


class RecalescenceConfigFlow(ConfigFlow, domain=DOMAIN):
    """One config entry per frame."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            name = user_input[CONF_NAME].strip()
            frame_id = slugify(name)
            if not frame_id:
                errors[CONF_NAME] = "invalid_name"
            else:
                await self.async_set_unique_id(frame_id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=name,
                    data={
                        CONF_NAME: name,
                        CONF_FRAME_ID: frame_id,
                        CONF_TOKEN: secrets.token_urlsafe(32),
                    },
                )
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_NAME): str}),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return RecalescenceOptionsFlow()


class RecalescenceOptionsFlow(OptionsFlow):
    """Placeholder options: media folder (used once the renderer lands)."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        current = self.config_entry.options.get(CONF_MEDIA_FOLDER, "")
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {vol.Optional(CONF_MEDIA_FOLDER, default=current): str}
            ),
        )
