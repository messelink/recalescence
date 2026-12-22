"""Recalescence: colour e-paper photo frames for Home Assistant."""

from __future__ import annotations

from datetime import time, timedelta

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_track_time_change, async_track_time_interval
from homeassistant.helpers.typing import ConfigType
from homeassistant.util import dt as dt_util

from .const import (
    CONF_CONFIG_ENTRY_ID,
    CONF_FRAME_ID,
    CONF_MEDIA_FOLDER,
    CONF_ROTATION_TIME,
    DEFAULT_ROTATION_TIME,
    DOMAIN,
    NOT_SEEN_CHECK_MINUTES,
    SERVICE_NEXT,
    SERVICE_PIN,
    SERVICE_UNPIN,
)
from .frame import Frame, async_remove_files
from .http import FrameView
from .store import FrameStore

PLATFORMS = [
    Platform.BUTTON,
    Platform.IMAGE,
    Platform.NUMBER,
    Platform.SENSOR,
    Platform.SWITCH,
]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
SERVICE_SCHEMA = vol.Schema({vol.Required(CONF_CONFIG_ENTRY_ID): cv.string})


def _frame_for(hass: HomeAssistant, call: ServiceCall) -> Frame:
    entry = hass.config_entries.async_get_entry(call.data[CONF_CONFIG_ENTRY_ID])
    if (
        entry is None
        or entry.domain != DOMAIN
        or entry.state is not ConfigEntryState.LOADED
    ):
        raise ServiceValidationError("Config entry not found or not loaded")
    return hass.data[DOMAIN]["entries"][entry.entry_id]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    async def next_(call: ServiceCall) -> None:
        await _frame_for(hass, call).async_next()

    async def pin(call: ServiceCall) -> None:
        await _frame_for(hass, call).async_set_pinned(True)

    async def unpin(call: ServiceCall) -> None:
        await _frame_for(hass, call).async_set_pinned(False)

    for name, handler in (
        (SERVICE_NEXT, next_),
        (SERVICE_PIN, pin),
        (SERVICE_UNPIN, unpin),
    ):
        hass.services.async_register(DOMAIN, name, handler, schema=SERVICE_SCHEMA)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    domain = hass.data.setdefault(DOMAIN, {"entries": {}, "view": False})
    if not domain["view"]:
        hass.http.register_view(FrameView())
        domain["view"] = True

    store = FrameStore(hass, entry.entry_id)
    await store.async_load()
    frame = Frame(
        hass,
        entry.entry_id,
        entry.data[CONF_FRAME_ID],
        entry.options.get(CONF_MEDIA_FOLDER, ""),
        store,
    )
    domain["entries"][entry.entry_id] = frame

    rotation = dt_util.parse_time(
        entry.options.get(CONF_ROTATION_TIME) or DEFAULT_ROTATION_TIME
    ) or time(6, 0)

    @callback
    def _rotate(_now) -> None:
        hass.async_create_background_task(
            frame.async_rotate(), f"recalescence rotate {frame.frame_id}"
        )

    entry.async_on_unload(
        async_track_time_change(
            hass, _rotate, hour=rotation.hour, minute=rotation.minute, second=0
        )
    )

    @callback
    def _check_seen(_now) -> None:
        frame.async_check_seen()

    frame.async_check_seen()
    entry.async_on_unload(
        async_track_time_interval(
            hass, _check_seen, timedelta(minutes=NOT_SEEN_CHECK_MINUTES)
        )
    )
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    hass.data[DOMAIN]["entries"].pop(entry.entry_id, None)
    ir.async_delete_issue(hass, DOMAIN, f"not_seen_{entry.entry_id}")
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    ir.async_delete_issue(hass, DOMAIN, f"not_seen_{entry.entry_id}")
    await FrameStore(hass, entry.entry_id).async_remove()
    await async_remove_files(hass, entry.data[CONF_FRAME_ID])
