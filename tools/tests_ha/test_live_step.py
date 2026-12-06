"""The live card's progress step, through the real options flow and a real entry."""
from __future__ import annotations

import pytest
import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType, InvalidData
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ha_creality_ws.config_flow import ConfigFlow

from .conftest import DOMAIN, HOST, entry_data

TARGET = "notify.mobile_app_test_phone"


async def _add(hass: HomeAssistant, **options) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=ConfigFlow.VERSION,
        data=entry_data(),
        options={"notify_live": True, "notify_targets": [TARGET], **options},
        unique_id=HOST,
        title="Printer",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def _notifications_page(hass: HomeAssistant, entry: MockConfigEntry) -> dict:
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.MENU
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "notifications"}
    )
    assert result["type"] is FlowResultType.FORM
    return result


def _events_defaults(form: dict) -> dict:
    """The default each field of the "events" section is offered with."""
    for marker, value in form["data_schema"].schema.items():
        if str(marker) == "events":
            return {str(k): getattr(k, "default", None)() for k in value.schema.schema}
    raise AssertionError("the notifications page has no events section")


async def test_a_new_entry_is_offered_ten_percent(hass: HomeAssistant, fake_printer) -> None:
    entry = await _add(hass)

    form = await _notifications_page(hass, entry)

    assert _events_defaults(form)["notify_live_step"] == 10


async def test_a_saved_step_is_stored_whole_and_applied_without_a_reload(hass: HomeAssistant, fake_printer) -> None:
    entry = await _add(hass)
    coordinator = hass.data[DOMAIN][entry.entry_id]
    assert coordinator._notify_live_step == 10  # an entry made before the option existed

    form = await _notifications_page(hass, entry)
    await hass.config_entries.options.async_configure(
        form["flow_id"], {"events": {"notify_live_step": 25.0}}
    )
    await hass.async_block_till_done()

    assert entry.options["notify_live_step"] == 25
    assert isinstance(entry.options["notify_live_step"], int)
    assert entry.state is ConfigEntryState.LOADED
    # The same coordinator, so no reload dropped the WebSocket to change it.
    assert hass.data[DOMAIN][entry.entry_id] is coordinator
    assert coordinator._notify_live_step == 25


@pytest.mark.parametrize("value", [0, 51, 100])
async def test_a_step_outside_one_to_fifty_is_refused_by_the_form(hass: HomeAssistant, fake_printer, value) -> None:
    entry = await _add(hass)
    form = await _notifications_page(hass, entry)

    with pytest.raises((InvalidData, vol.Invalid)):
        await hass.config_entries.options.async_configure(
            form["flow_id"], {"events": {"notify_live_step": value}}
        )
    assert "notify_live_step" not in entry.options


@pytest.mark.parametrize("value", [1, 50])
async def test_both_ends_of_the_range_are_accepted(hass: HomeAssistant, fake_printer, value) -> None:
    """The control for the refusals above: a form that rejected everything would
    pass them too."""
    entry = await _add(hass)
    form = await _notifications_page(hass, entry)

    await hass.config_entries.options.async_configure(
        form["flow_id"], {"events": {"notify_live_step": value}}
    )
    await hass.async_block_till_done()

    assert entry.options["notify_live_step"] == value
