"""Base entity: one "Range" device per config entry."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_MODEL, DOMAIN
from .coordinator import RangeCoordinator


class RangeEntity(CoordinatorEntity[RangeCoordinator]):
    """An entity of the range, unavailable while LG reports it offline."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: RangeCoordinator, key: str) -> None:
        super().__init__(coordinator)
        self._attr_translation_key = key
        self._attr_unique_id = f"{coordinator.device_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.device_id)},
            name="Range",
            manufacturer="LG",
            model=coordinator.config_entry.data.get(CONF_MODEL),
        )

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data is not None and self.coordinator.data.online
