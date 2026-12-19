"""Sensor platform for the EZVIZ Smart Plug integration."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import UnitOfPower
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import EzvizPlug, EzvizSmartPlugConfigEntry, EzvizSmartPlugCoordinator

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EzvizSmartPlugConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add a power sensor for each plug that reports live power."""
    coordinator = entry.runtime_data
    known: set[str] = set()

    @callback
    def _add_new_plugs() -> None:
        new = {
            serial
            for serial, plug in coordinator.data.items()
            if serial not in known and plug.power is not None
        }
        if not new:
            return
        known.update(new)
        async_add_entities(EzvizPlugPowerSensor(coordinator, serial) for serial in new)

    _add_new_plugs()
    entry.async_on_unload(coordinator.async_add_listener(_add_new_plugs))


class EzvizPlugPowerSensor(CoordinatorEntity[EzvizSmartPlugCoordinator], SensorEntity):
    """Live power draw of a plug, as last reported to the EZVIZ cloud."""

    _attr_has_entity_name = True
    _attr_device_class = SensorDeviceClass.POWER
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfPower.WATT

    def __init__(self, coordinator: EzvizSmartPlugCoordinator, serial: str) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._serial = serial
        self._attr_unique_id = f"{serial}_power"
        # Same identifiers as the switch, so both land on one device.
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, serial)})

    @property
    def _plug(self) -> EzvizPlug | None:
        return self.coordinator.data.get(self._serial)

    @property
    def available(self) -> bool:
        """Return False when the plug is offline or no longer in the account."""
        plug = self._plug
        return super().available and plug is not None and plug.online

    @property
    def native_value(self) -> float | None:
        """Return the power in watts."""
        plug = self._plug
        return plug.power if plug is not None else None
