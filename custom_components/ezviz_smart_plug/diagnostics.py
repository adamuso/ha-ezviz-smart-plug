"""Diagnostics for the EZVIZ Smart Plug integration.

Modified: besides the parsed plug state, the dump also probes the EZVIZ cloud
for the raw device record and the outlet energy history, so the shape of the
energy data can be inspected before sensors are built on it. Only read (GET)
requests are made.
"""

from __future__ import annotations

from dataclasses import asdict
from datetime import timedelta
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .const import CONF_RFSESSION_ID, CONF_SESSION_ID
from .coordinator import EzvizSmartPlugConfigEntry

TO_REDACT = {
    CONF_USERNAME,
    CONF_SESSION_ID,
    CONF_RFSESSION_ID,
    "serial",
    "mac",
    # Keys that may appear in the raw cloud record.
    "deviceSerial",
    "subSerial",
    "fullSerial",
    "netIp",
    "localIp",
    "wanIp",
    "deviceIp",
    "address",
    "ssid",
    "password",
    "userName",
    "casIp",
    "casPort",
}

# IoT feature props tried read-only; failures are recorded, not raised.
_FEATURE_PROBES = (
    ("global", "0", "OutletControl", "PowerReport"),
    ("global", "0", "OutletControl", "Power"),
    ("global", "0", "OutletControl", "ElectricInfo"),
)


def _try(func, *args, **kwargs) -> Any:
    try:
        return {"ok": func(*args, **kwargs)}
    except Exception as err:  # noqa: BLE001 - diagnostics must never fail
        return {"error": f"{type(err).__name__}: {err}"}


def _probe(client: Any, serials: list[str]) -> dict[str, Any]:
    """Collect raw cloud data for each plug (blocking, run in the executor)."""
    now = dt_util.now().replace(tzinfo=None)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    out: dict[str, Any] = {}
    try:
        import pyezvizapi
        from pyezvizapi.devices.smart_plug import EzvizSmartPlug
    except ImportError as err:
        return {"import_error": str(err)}
    out["pyezvizapi_version"] = getattr(pyezvizapi, "__version__", None)
    records = _try(client.get_device_records, None)
    for index, serial in enumerate(serials):
        raw_record = None
        if "ok" in records:
            record = records["ok"].get(serial)
            raw_record = dict(record.raw) if record is not None else None
        plug = EzvizSmartPlug(client, serial, raw_record or None)
        out[f"plug_{index}"] = {
            "raw_record": raw_record,
            "energy_hour_today": _try(plug.get_energy_history, "hour", start=today, end=now),
            "energy_day_last_7": _try(
                plug.get_energy_history, "day", start=today - timedelta(days=6), end=today
            ),
            "energy_month_this_year": _try(
                plug.get_energy_history, "month", start=today.replace(month=1, day=1), end=today
            ),
            "features": {
                "/".join(probe): _try(
                    client.get_device_feature_value,
                    serial,
                    probe[0],
                    probe[2],
                    probe[3],
                    local_index=probe[1],
                )
                for probe in _FEATURE_PROBES
            },
        }
    if "error" in records:
        out["records_error"] = records["error"]
    return out


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: EzvizSmartPlugConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = entry.runtime_data
    probe = await hass.async_add_executor_job(_probe, coordinator.client, list(coordinator.data))
    return {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "plugs": [async_redact_data(asdict(plug), TO_REDACT) for plug in coordinator.data.values()],
        "probe": async_redact_data(probe, TO_REDACT),
    }
