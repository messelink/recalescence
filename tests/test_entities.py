# ruff: noqa: F401, F811
"""Entities, diagnostics and the not-seen repair issue."""

from __future__ import annotations

from datetime import timedelta

from homeassistant.components.diagnostics import REDACTED
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.recalescence.const import DOMAIN
from custom_components.recalescence.diagnostics import (
    async_get_config_entry_diagnostics,
)

from .test_frame import FOLDER, H, TOKEN, _call, _frame, _setup, media  # fixture


def _eid(hass, entry, platform, key):
    reg = er.async_get(hass)
    eid = reg.async_get_entity_id(platform, DOMAIN, f"{entry.entry_id}_{key}")
    assert eid, key
    return eid


def _issue(hass, entry):
    return ir.async_get(hass).async_get_issue(DOMAIN, f"not_seen_{entry.entry_id}")


async def test_entities_before_and_after_render(hass: HomeAssistant, media) -> None:
    entry = await _setup(hass)
    assert hass.states.get(_eid(hass, entry, "sensor", "image_version")).state == "0"
    assert hass.states.get(_eid(hass, entry, "sensor", "photo_name")).state == "unknown"
    assert hass.states.get(_eid(hass, entry, "switch", "pinned")).state == "off"
    assert hass.states.get(_eid(hass, entry, "number", "wake_interval")).state == "60"

    await _call(hass, "next", entry)
    await hass.async_block_till_done()
    store = _frame(hass, entry).store
    assert hass.states.get(_eid(hass, entry, "sensor", "image_version")).state == "1"
    assert (
        hass.states.get(_eid(hass, entry, "sensor", "photo_name")).state
        == store.filename
    )
    rendered = hass.states.get(_eid(hass, entry, "sensor", "rendered_at")).state
    assert dt_util.parse_datetime(rendered) == dt_util.parse_datetime(store.rendered_at)
    assert hass.states.get(_eid(hass, entry, "sensor", "last_check_in")).state == "unknown"


async def test_device_per_entry(hass: HomeAssistant, media) -> None:
    from homeassistant.helpers import device_registry as dr

    entry = await _setup(hass)
    dev = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, entry.entry_id), entry.entry_id
    )
    assert dev.manufacturer == "Recalescence"
    assert dev.name == entry.title


async def test_button_press(hass: HomeAssistant, media) -> None:
    entry = await _setup(hass)
    eid = _eid(hass, entry, "button", "next_photo")
    await hass.services.async_call(
        "button", "press", {"entity_id": eid}, blocking=True
    )
    assert _frame(hass, entry).store.version == 1
    await hass.services.async_call(
        "button", "press", {"entity_id": eid}, blocking=True
    )
    assert hass.states.get(_eid(hass, entry, "sensor", "image_version")).state == "2"


async def test_switch_toggles_pin(hass: HomeAssistant, media) -> None:
    entry = await _setup(hass)
    eid = _eid(hass, entry, "switch", "pinned")
    await hass.services.async_call("switch", "turn_on", {"entity_id": eid}, blocking=True)
    assert _frame(hass, entry).store.pinned is True
    assert hass.states.get(eid).state == "on"
    await hass.services.async_call("switch", "turn_off", {"entity_id": eid}, blocking=True)
    assert _frame(hass, entry).store.pinned is False
    assert hass.states.get(eid).state == "off"


async def test_number_persists_and_is_served(
    hass: HomeAssistant, media, hass_client_no_auth
) -> None:
    entry = await _setup(hass)
    eid = _eid(hass, entry, "number", "wake_interval")
    await hass.services.async_call(
        "number", "set_value", {"entity_id": eid, "value": 120}, blocking=True
    )
    assert _frame(hass, entry).store.interval_min == 120
    assert hass.states.get(eid).state == "120"
    await _call(hass, "next", entry)
    client = await hass_client_no_auth()
    meta = await (
        await client.get("/api/recalescence/porch/current.json", headers=H)
    ).json()
    assert meta["interval_min"] == 120
    # reload keeps the value (persisted, entry not reloaded by the change)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert _frame(hass, entry).store.interval_min == 120


async def test_image_entity(hass: HomeAssistant, media, hass_client) -> None:
    entry = await _setup(hass)
    eid = _eid(hass, entry, "image", "photo")
    client = await hass_client()
    await _call(hass, "next", entry)
    await hass.async_block_till_done()
    token = hass.states.get(eid).attributes["access_token"]
    resp = await client.get(f"/api/image_proxy/{eid}?token={token}")
    assert resp.status == 200
    assert (await resp.read()).startswith(b"\x89PNG")
    assert resp.content_type == "image/png"


async def test_diagnostics_redacts(hass: HomeAssistant, media) -> None:
    entry = await _setup(hass)
    await _call(hass, "next", entry)
    store = _frame(hass, entry).store
    diag = await async_get_config_entry_diagnostics(hass, entry)
    text = str(diag)
    for secret in (TOKEN, FOLDER, store.asset_id, store.filename, store.history[0]):
        assert secret not in text
    assert diag["data"]["token"] == REDACTED
    assert diag["store"]["version"] == 1


async def test_no_issue_when_never_seen(hass: HomeAssistant, media, freezer) -> None:
    entry = await _setup(hass)
    freezer.tick(timedelta(hours=30))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert _issue(hass, entry) is None


async def test_issue_raised_and_cleared(
    hass: HomeAssistant, media, hass_client_no_auth, freezer
) -> None:
    entry = await _setup(hass)
    client = await hass_client_no_auth()
    url = "/api/recalescence/porch/current.json"
    await client.get(url, headers=H)
    assert _issue(hass, entry) is None
    freezer.tick(timedelta(hours=2, minutes=50))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert _issue(hass, entry) is None
    freezer.tick(timedelta(minutes=30))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    issue = _issue(hass, entry)
    assert issue is not None
    assert issue.translation_key == "not_seen"
    assert issue.translation_placeholders["hours"] == "3"
    await client.get(url, headers=H)
    assert _issue(hass, entry) is None
    # unload removes it
    freezer.tick(timedelta(hours=4))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert _issue(hass, entry) is not None
    await hass.config_entries.async_unload(entry.entry_id)
    assert _issue(hass, entry) is None


async def test_threshold_scales_with_interval(
    hass: HomeAssistant, media, hass_client_no_auth, freezer
) -> None:
    entry = await _setup(hass)
    eid = _eid(hass, entry, "number", "wake_interval")
    await hass.services.async_call(
        "number", "set_value", {"entity_id": eid, "value": 360}, blocking=True
    )
    client = await hass_client_no_auth()
    await client.get("/api/recalescence/porch/current.json", headers=H)
    freezer.tick(timedelta(hours=10))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert _issue(hass, entry) is None
    freezer.tick(timedelta(hours=9))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    issue = _issue(hass, entry)
    assert issue is not None
    assert issue.translation_placeholders["hours"] == "18"
