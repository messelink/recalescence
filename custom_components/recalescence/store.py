"""Per-entry runtime state storage."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DEFAULT_INTERVAL_MIN, DOMAIN, STORAGE_VERSION

JSON_KEYS = (
    "version",
    "asset_id",
    "filename",
    "pinned",
    "rendered_at",
    "sha256",
    "interval_min",
)


class FrameStore:
    """Persist the state of one frame."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}"
        )
        self.version: int = 0
        self.asset_id: str | None = None
        self.filename: str | None = None
        self.pinned: bool = False
        self.rendered_at: str | None = None
        self.sha256: str | None = None
        self.history: list[str] = []
        self.last_seen: str | None = None
        self.interval_min: int = DEFAULT_INTERVAL_MIN

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.version = data.get("version") or 0
        self.asset_id = data.get("asset_id")
        self.filename = data.get("filename")
        self.pinned = bool(data.get("pinned", False))
        self.rendered_at = data.get("rendered_at")
        self.sha256 = data.get("sha256")
        self.history = list(data.get("history") or [])
        self.last_seen = data.get("last_seen")
        self.interval_min = int(data.get("interval_min") or DEFAULT_INTERVAL_MIN)

    def public(self) -> dict[str, Any]:
        return {k: getattr(self, k) for k in JSON_KEYS}

    def _data(self) -> dict[str, Any]:
        return {**self.public(), "history": self.history, "last_seen": self.last_seen}

    async def async_save(self) -> None:
        await self._store.async_save(self._data())

    def async_touch(self) -> None:
        """Record last_seen now and schedule a delayed save."""
        self.last_seen = dt_util.utcnow().isoformat()
        self._store.async_delay_save(self._data, 10)

    async def async_remove(self) -> None:
        await self._store.async_remove()
