"""Tests for the power sensor and the OutletControl state fallback."""

from __future__ import annotations

from unittest.mock import MagicMock

from homeassistant.const import STATE_OFF
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ezviz_smart_plug.coordinator import parse_plugs

from .conftest import SERIAL, make_record


def test_outlet_control_power_and_state() -> None:
    """Plugs without a SWITCH entry use OutletControl for state and power."""
    plugs = parse_plugs(
        {
            "BK1": make_record(
                "BK1", is_on=None, outlet={"OutletSwitch": False, "CurrentPower": 12}
            ),
            "Q1": make_record("Q1"),
        }
    )
    assert plugs["BK1"].is_on is False
    assert plugs["BK1"].power == 12.0
    assert plugs["Q1"].power is None


async def test_power_sensor(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry, records
) -> None:
    """A plug reporting CurrentPower gets a power sensor on the same device."""
    records[SERIAL] = make_record(is_on=None, outlet={"OutletSwitch": False, "CurrentPower": 12.5})
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get("sensor.presa_ezviz_power")
    assert state is not None
    assert state.state == "12.5"
    assert state.attributes["unit_of_measurement"] == "W"
    assert hass.states.get("switch.presa_ezviz").state == STATE_OFF


async def test_no_sensor_without_power(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """Plugs that report no power get no sensor."""
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.async_entity_ids("sensor") == []
