"""Next photo button."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import RecalescenceEntity, frame_of


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([NextPhotoButton(entry, frame_of(entry, hass.data))])


class NextPhotoButton(RecalescenceEntity, ButtonEntity):
    def __init__(self, entry, frame) -> None:
        super().__init__(entry, frame, "next_photo")

    async def async_press(self) -> None:
        await self.frame.async_next()
