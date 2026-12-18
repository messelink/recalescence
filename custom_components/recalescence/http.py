"""HTTP view serving the frame endpoints."""

from __future__ import annotations

import hmac

from aiohttp import web

from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant

from .const import CONF_FRAME_ID, CONF_TOKEN, DOMAIN, TOKEN_HEADER

FILENAMES = ("current.json", "current.bin")


class FrameView(HomeAssistantView):
    """Serve current.json / current.bin, authenticated by a per-frame token."""

    url = "/api/recalescence/{frame_id}/{filename}"
    name = "api:recalescence:frame"
    requires_auth = False

    async def get(
        self, request: web.Request, frame_id: str, filename: str
    ) -> web.Response:
        hass: HomeAssistant = request.app["hass"]
        if filename not in FILENAMES:
            return web.Response(status=404, text="not found")

        entry = None
        for candidate in hass.config_entries.async_entries(DOMAIN):
            if candidate.data.get(CONF_FRAME_ID) == frame_id:
                entry = candidate
                break
        runtime = hass.data.get(DOMAIN, {}).get("entries", {})
        # Unknown frame and bad token look the same, so frame ids can't be probed.
        if entry is None or entry.entry_id not in runtime:
            return web.Response(status=401, text="unauthorized")

        supplied = request.headers.get(TOKEN_HEADER, "")
        expected = entry.data[CONF_TOKEN]
        if not supplied or not hmac.compare_digest(
            supplied.encode(), expected.encode()
        ):
            return web.Response(status=401, text="unauthorized")

        frame = runtime[entry.entry_id]
        frame.store.async_touch()

        if frame.store.version < 1:
            return web.Response(status=404, text="no image yet")
        if filename == "current.json":
            return self.json(frame.store.public())
        data = await frame.async_read_bin()
        if data is None:
            return web.Response(status=404, text="no image yet")
        return web.Response(body=data, content_type="application/octet-stream")
