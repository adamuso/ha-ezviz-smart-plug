"""Tests for the diagnostics energy probe."""

from __future__ import annotations

from unittest.mock import MagicMock

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ezviz_smart_plug.diagnostics import async_get_config_entry_diagnostics


async def test_diagnostics_probe(
    hass: HomeAssistant, mock_client: MagicMock, config_entry: MockConfigEntry
) -> None:
    """The probe reports energy rows and keeps going when a read fails."""
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    mock_client.get_device_feature_value.side_effect = RuntimeError("no such prop")

    rows = {"meta": {"code": 200}, "data": [{"time": "2026-12-19 18", "electricity": 1.5}]}
    mock_client._session.get.return_value.json.return_value = rows
    diag = await async_get_config_entry_diagnostics(hass, config_entry)

    probe = diag["probe"]["plug_0"]
    assert probe["energy_hour_today"] == {"ok": rows}
    assert all("error" in v for v in probe["features"].values())
    assert probe["raw_record"]["deviceInfos"]["mac"] == "**REDACTED**"
    assert diag["entry"]["session_id"] == "**REDACTED**"
    url = mock_client._session.get.call_args_list[0].args[0]
    assert url.startswith("https://apiieu.ezvizlife.com/v3/smarthome/outlet/records/hour/from/")
