"""Frame runtime: photo selection, rendering, pin and rotation."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import os
import random
import shutil
from datetime import timedelta
from pathlib import Path

from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.util import dt as dt_util

from . import render
from .const import (
    DOMAIN,
    MAX_CANDIDATES,
    NOT_SEEN_INTERVALS,
    NOT_SEEN_MIN_HOURS,
    signal_for,
)
from .source import Photo, async_fetch_bytes, async_list_images
from .store import FrameStore

_LOGGER = logging.getLogger(__name__)


def frame_dir(hass: HomeAssistant, frame_id: str) -> Path:
    return Path(hass.config.path(DOMAIN, frame_id))


def _atomic_write(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def _render_and_write(data: bytes, directory: Path) -> str:
    binary, png = render.render_bytes(data)
    if len(binary) != render.WIDTH * render.HEIGHT // 2:
        raise ValueError("unexpected render size")
    directory.mkdir(parents=True, exist_ok=True)
    _atomic_write(directory / "current.bin", binary)
    _atomic_write(directory / "current.png", png)
    return hashlib.sha256(binary).hexdigest()


def _read(path: Path) -> bytes | None:
    try:
        return path.read_bytes()
    except OSError:
        return None


def _remove_dir(path: Path) -> None:
    shutil.rmtree(path, ignore_errors=True)


async def async_remove_files(hass: HomeAssistant, frame_id: str) -> None:
    await hass.async_add_executor_job(_remove_dir, frame_dir(hass, frame_id))


class Frame:
    """One frame: its state store, lock and photo logic."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry_id: str,
        frame_id: str,
        folder: str,
        store: FrameStore,
    ) -> None:
        self.hass = hass
        self.entry_id = entry_id
        self.frame_id = frame_id
        self.folder = folder
        self.store = store
        self.lock = asyncio.Lock()

    @property
    def directory(self) -> Path:
        return frame_dir(self.hass, self.frame_id)

    @callback
    def async_notify(self) -> None:
        """Tell the entities that the state changed."""
        async_dispatcher_send(self.hass, signal_for(self.entry_id))

    @property
    def issue_id(self) -> str:
        return f"not_seen_{self.entry_id}"

    def not_seen_threshold(self) -> timedelta:
        return max(
            timedelta(hours=NOT_SEEN_MIN_HOURS),
            timedelta(minutes=NOT_SEEN_INTERVALS * self.store.interval_min),
        )

    @callback
    def async_check_seen(self) -> None:
        """Raise or clear the "frame not seen" repair issue."""
        entry = self.hass.config_entries.async_get_entry(self.entry_id)
        last_seen = dt_util.parse_datetime(self.store.last_seen or "")
        if entry is None or last_seen is None:
            ir.async_delete_issue(self.hass, DOMAIN, self.issue_id)
            return
        threshold = self.not_seen_threshold()
        if dt_util.utcnow() - last_seen > threshold:
            hours = threshold.total_seconds() / 3600
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                self.issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="not_seen",
                translation_placeholders={
                    "name": entry.title,
                    "hours": f"{hours:g}",
                },
            )
        else:
            ir.async_delete_issue(self.hass, DOMAIN, self.issue_id)

    @callback
    def async_checked_in(self) -> None:
        """Record a check-in from the device."""
        self.store.async_touch()
        self.async_check_seen()
        self.async_notify()

    async def async_set_interval(self, minutes: int) -> None:
        async with self.lock:
            self.store.interval_min = minutes
            await self.store.async_save()
        self.async_check_seen()
        self.async_notify()

    async def async_read_png(self) -> bytes | None:
        return await self.hass.async_add_executor_job(
            _read, self.directory / "current.png"
        )

    async def async_read_bin(self) -> bytes | None:
        return await self.hass.async_add_executor_job(
            _read, self.directory / "current.bin"
        )

    async def _async_render(self, photo: Photo) -> None:
        data = await async_fetch_bytes(self.hass, photo.asset_id)
        sha = await self.hass.async_add_executor_job(
            _render_and_write, data, self.directory
        )
        s = self.store
        s.history = [h for h in s.history if h != photo.asset_id] + [photo.asset_id]
        s.version += 1
        s.asset_id = photo.asset_id
        s.filename = photo.filename
        s.pinned = False
        s.rendered_at = dt_util.now().isoformat(timespec="seconds")
        s.sha256 = sha
        await s.async_save()
        self.async_notify()

    async def async_next(self) -> None:
        if not self.folder:
            raise HomeAssistantError("No media folder configured for this frame")
        async with self.lock:
            photos = await async_list_images(self.hass, self.folder)
            if not photos:
                raise HomeAssistantError("The media folder has no usable images")
            s = self.store
            shown = set(s.history)
            fresh = [p for p in photos if p.asset_id not in shown]
            if not fresh:  # cycle done: restart, avoiding an immediate repeat
                s.history = [s.asset_id] if s.asset_id else []
                fresh = [p for p in photos if p.asset_id != s.asset_id] or photos
                await s.async_save()
            random.shuffle(fresh)
            candidates = fresh[:MAX_CANDIDATES]
            last_err: Exception | None = None
            for photo in candidates:
                try:
                    await self._async_render(photo)
                except Exception as err:  # noqa: BLE001 - try the next candidate
                    last_err = err
                    _LOGGER.error(
                        "Frame %s: render of %s failed: %s",
                        self.frame_id,
                        photo.asset_id,
                        err,
                    )
                else:
                    return
            raise HomeAssistantError(
                f"None of the {len(candidates)} photos tried could be rendered."
                f" Last error: {last_err}"
            )

    async def async_set_pinned(self, pinned: bool) -> None:
        async with self.lock:
            self.store.pinned = pinned
            await self.store.async_save()
        self.async_notify()

    async def async_rotate(self) -> None:
        """Daily rotation: skip while pinned."""
        if self.store.pinned:
            _LOGGER.debug("Frame %s is pinned, not rotating", self.frame_id)
            return
        try:
            await self.async_next()
        except HomeAssistantError as err:
            _LOGGER.warning("Frame %s: rotation failed: %s", self.frame_id, err)
