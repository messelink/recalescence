"""Wake interval number."""

from __future__ import annotations

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import INTERVAL_STEP_MIN, MAX_INTERVAL_MIN, MIN_INTERVAL_MIN
from .entity import RecalescenceEntity, frame_of


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([WakeIntervalNumber(entry, frame_of(entry, hass.data))])


class WakeIntervalNumber(RecalescenceEntity, NumberEntity):
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = MIN_INTERVAL_MIN
    _attr_native_max_value = MAX_INTERVAL_MIN
    _attr_native_step = INTERVAL_STEP_MIN
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_device_class = NumberDeviceClass.DURATION
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, entry, frame) -> None:
        super().__init__(entry, frame, "wake_interval")

    @property
    def native_value(self) -> float:
        return self.frame.store.interval_min

    async def async_set_native_value(self, value: float) -> None:
        await self.frame.async_set_interval(int(value))
