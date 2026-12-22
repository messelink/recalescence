"""Photo preview image."""

from __future__ import annotations

from datetime import datetime

from homeassistant.components.image import ImageEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .entity import RecalescenceEntity, frame_of


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([PhotoImage(hass, entry, frame_of(entry, hass.data))])


class PhotoImage(RecalescenceEntity, ImageEntity):
    _attr_content_type = "image/png"

    def __init__(self, hass: HomeAssistant, entry, frame) -> None:
        RecalescenceEntity.__init__(self, entry, frame, "photo")
        ImageEntity.__init__(self, hass)

    @property
    def image_last_updated(self) -> datetime | None:
        return dt_util.parse_datetime(self.frame.store.rendered_at or "")

    async def async_image(self) -> bytes | None:
        return await self.frame.async_read_png()
