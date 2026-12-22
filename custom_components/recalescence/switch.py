"""Pin switch."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import RecalescenceEntity, frame_of


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([PinnedSwitch(entry, frame_of(entry, hass.data))])


class PinnedSwitch(RecalescenceEntity, SwitchEntity):
    def __init__(self, entry, frame) -> None:
        super().__init__(entry, frame, "pinned")

    @property
    def is_on(self) -> bool:
        return self.frame.store.pinned

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.frame.async_set_pinned(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.frame.async_set_pinned(False)
