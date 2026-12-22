"""Frame sensors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .entity import RecalescenceEntity, frame_of
from .store import FrameStore


@dataclass(frozen=True, kw_only=True)
class FrameSensorDescription(SensorEntityDescription):
    value_fn: Callable[[FrameStore], datetime | int | str | None]


def _ts(value: str | None) -> datetime | None:
    return dt_util.parse_datetime(value or "")


SENSORS = (
    FrameSensorDescription(
        key="last_check_in",
        translation_key="last_check_in",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda s: _ts(s.last_seen),
    ),
    FrameSensorDescription(
        key="image_version",
        translation_key="image_version",
        value_fn=lambda s: s.version,
    ),
    FrameSensorDescription(
        key="rendered_at",
        translation_key="rendered_at",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda s: _ts(s.rendered_at),
    ),
    FrameSensorDescription(
        key="photo_name",
        translation_key="photo_name",
        value_fn=lambda s: s.filename,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    frame = frame_of(entry, hass.data)
    async_add_entities(FrameSensor(entry, frame, d) for d in SENSORS)


class FrameSensor(RecalescenceEntity, SensorEntity):
    entity_description: FrameSensorDescription

    def __init__(self, entry, frame, description: FrameSensorDescription) -> None:
        super().__init__(entry, frame, description.key)
        self.entity_description = description

    @property
    def native_value(self):
        return self.entity_description.value_fn(self.frame.store)
