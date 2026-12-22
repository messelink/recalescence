"""Base entity for Recalescence frames."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, signal_for
from .frame import Frame


def frame_of(entry: ConfigEntry, hass_data: dict) -> Frame:
    return hass_data[DOMAIN]["entries"][entry.entry_id]


class RecalescenceEntity(Entity):
    """Entity backed by the frame store, refreshed by a dispatcher signal."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, entry: ConfigEntry, frame: Frame, key: str) -> None:
        self.frame = frame
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Recalescence",
            model="Spectra 6 13.3in frame",
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, signal_for(self.frame.entry_id), self._handle_update
            )
        )

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()
