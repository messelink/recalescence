"""Per-entry runtime state storage."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN, STORAGE_VERSION


class FrameStore:
    """Persist image version, sha256 and last seen for one frame."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}"
        )
        self.version: int | None = None
        self.sha256: str | None = None
        self.last_seen: str | None = None

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.version = data.get("version")
        self.sha256 = data.get("sha256")
        self.last_seen = data.get("last_seen")

    def _data(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "sha256": self.sha256,
            "last_seen": self.last_seen,
        }

    async def async_save(self) -> None:
        await self._store.async_save(self._data())

    def async_touch(self) -> None:
        """Record last_seen now and schedule a delayed save."""
        self.last_seen = dt_util.utcnow().isoformat()
        self._store.async_delay_save(self._data, 10)

    async def async_set_image(self, version: int, sha256: str) -> None:
        self.version = version
        self.sha256 = sha256
        await self.async_save()

    async def async_remove(self) -> None:
        await self._store.async_remove()
