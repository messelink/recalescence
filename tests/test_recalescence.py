from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.recalescence.const import DOMAIN

TOKEN = "t0ken-for-tests"


async def _create(hass: HomeAssistant, name: str = "Living Room"):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {"name": name}
    )


async def test_flow_creates_entry_with_token(hass: HomeAssistant) -> None:
    result = await _create(hass)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["frame_id"] == "living_room"
    assert len(result["data"]["token"]) >= 32


async def test_flow_duplicate_aborts(hass: HomeAssistant) -> None:
    await _create(hass)
    result = await _create(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def _setup(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="porch",
        data={"name": "Porch", "frame_id": "porch", "token": TOKEN},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_view_auth(hass: HomeAssistant, hass_client_no_auth) -> None:
    await _setup(hass)
    client = await hass_client_no_auth()
    url = "/api/recalescence/porch/current.json"

    assert (await client.get(url)).status == 401
    assert (await client.get(url, headers={"X-Frame-Token": "nope"})).status == 401

    resp = await client.get(url, headers={"X-Frame-Token": TOKEN})
    assert resp.status == 200
    assert await resp.json() == {
        "version": None,
        "sha256": None,
        "filename": "current.bin",
    }


async def test_view_not_found(hass: HomeAssistant, hass_client_no_auth) -> None:
    await _setup(hass)
    client = await hass_client_no_auth()
    h = {"X-Frame-Token": TOKEN}
    assert (await client.get("/api/recalescence/other/current.json", headers=h)).status == 404
    assert (await client.get("/api/recalescence/porch/other.json", headers=h)).status == 404
    assert (await client.get("/api/recalescence/porch/current.bin", headers=h)).status == 404


async def test_unload(hass: HomeAssistant) -> None:
    entry = await _setup(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert entry.entry_id not in hass.data[DOMAIN]["entries"]
