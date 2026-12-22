"""Diagnostics for Recalescence."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import DOMAIN

TO_REDACT = {"token", "media_folder", "asset_id", "filename", "history"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    frame = hass.data[DOMAIN]["entries"][entry.entry_id]
    store = frame.store
    return async_redact_data(
        {
            "data": dict(entry.data),
            "options": dict(entry.options),
            "store": {
                **store.public(),
                "history": store.history,
                "last_seen": store.last_seen,
            },
        },
        TO_REDACT,
    )
