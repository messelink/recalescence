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
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.selector import (
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TimeSelector,
)
from homeassistant.util import slugify

from .const import (
    CONF_FRAME_ID,
    CONF_MEDIA_FOLDER,
    CONF_NAME,
    CONF_ROTATION_TIME,
    CONF_TOKEN,
    DEFAULT_ROTATION_TIME,
    DOMAIN,
)
from .source import async_list_folders, async_list_images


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
    """Photo folder (any media-source folder) and daily rotation time."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        opts = self.config_entry.options
        if user_input is not None:
            folder = user_input[CONF_MEDIA_FOLDER]
            try:
                photos = await async_list_images(self.hass, folder)
            except HomeAssistantError:
                errors[CONF_MEDIA_FOLDER] = "cannot_browse"
            else:
                if not photos:
                    errors[CONF_MEDIA_FOLDER] = "no_images"
            if not errors:
                return self.async_create_entry(data=user_input)
            current = folder
            rotation = user_input.get(CONF_ROTATION_TIME, DEFAULT_ROTATION_TIME)
        else:
            current = opts.get(CONF_MEDIA_FOLDER)
            rotation = opts.get(CONF_ROTATION_TIME, DEFAULT_ROTATION_TIME)

        folders = await async_list_folders(self.hass)
        if current and current not in folders:
            folders[current] = current
        options = [
            {"value": k, "label": v}
            for k, v in sorted(folders.items(), key=lambda kv: kv[1].lower())
        ]
        folder_key = (
            vol.Required(CONF_MEDIA_FOLDER, default=current)
            if current
            else vol.Required(CONF_MEDIA_FOLDER)
        )
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    folder_key: SelectSelector(
                        SelectSelectorConfig(
                            options=options, mode=SelectSelectorMode.DROPDOWN
                        )
                    ),
                    vol.Required(
                        CONF_ROTATION_TIME, default=rotation
                    ): TimeSelector(),
                }
            ),
            errors=errors,
        )
