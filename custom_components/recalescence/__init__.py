"""Recalescence: colour e-paper photo frames for Home Assistant."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import DOMAIN
from .http import FrameView
from .store import FrameStore


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    domain = hass.data.setdefault(DOMAIN, {"entries": {}, "view": False})
    if not domain["view"]:
        hass.http.register_view(FrameView())
        domain["view"] = True

    store = FrameStore(hass, entry.entry_id)
    await store.async_load()
    domain["entries"][entry.entry_id] = store
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    hass.data[DOMAIN]["entries"].pop(entry.entry_id, None)
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await FrameStore(hass, entry.entry_id).async_remove()
