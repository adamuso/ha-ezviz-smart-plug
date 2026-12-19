"""Diagnostics for the EZVIZ Smart Plug integration.

Modified: besides the parsed plug state, the dump also probes the EZVIZ cloud
for the raw device record and the outlet energy history (hour/day/month buckets
with eleAmount and eleFee), to check what the cloud reports. Only read (GET)
requests are made.
"""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timedelta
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
    "superDeviceSerial",
    "resourceId",
    "resourceName",
    "name",
    "secretKey",
    "KMS",
    "P2P",
    "QOS",
    "groupId",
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


_OUTLET = "/v3/smarthome/outlet"
_PERIOD_FORMATS = {"hour": "%Y-%m-%d %H", "day": "%Y-%m-%d", "month": "%Y-%m"}


def _outlet_get(client: Any, serial: str, path: str) -> Any:
    """GET an outlet endpoint with the client's logged-in session.

    Done by hand so it works with every pyezvizapi version Home Assistant may
    have installed (older ones have no energy history helper).
    """
    url = f"https://{client._token['api_url']}{path}"  # noqa: SLF001
    response = client._session.get(  # noqa: SLF001
        url, params={"deviceSerial": serial}, timeout=25
    )
    response.raise_for_status()
    return response.json()


def _energy(client: Any, serial: str, period: str, start: datetime, end: datetime) -> Any:
    fmt = _PERIOD_FORMATS[period]
    path = f"{_OUTLET}/records/{period}/from/{start.strftime(fmt)}/to/{end.strftime(fmt)}"
    return _outlet_get(client, serial, path)


def _probe(client: Any, serials: list[str]) -> dict[str, Any]:
    """Collect raw cloud data for each plug (blocking, run in the executor)."""
    now = dt_util.now().replace(tzinfo=None)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    out: dict[str, Any] = {}
    try:
        from importlib.metadata import version

        out["pyezvizapi_version"] = version("pyezvizapi")
    except Exception:  # noqa: BLE001
        out["pyezvizapi_version"] = None
    records = _try(client.get_device_records, None)
    for index, serial in enumerate(serials):
        raw_record = None
        if "ok" in records:
            record = records["ok"].get(serial)
            raw_record = dict(record.raw) if record is not None else None
        out[f"plug_{index}"] = {
            "raw_record": raw_record,
            "energy_hour_today": _try(_energy, client, serial, "hour", today, now),
            "energy_day_last_7": _try(
                _energy, client, serial, "day", today - timedelta(days=6), today
            ),
            "energy_month_this_year": _try(
                _energy, client, serial, "month", today.replace(month=1, day=1), today
            ),
            "features": {
                "/".join(probe): _try(
                    lambda p=probe: client.get_device_feature_value(
                        serial, p[0], p[2], p[3], local_index=p[1]
                    )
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
