"""Binary sensors: control lock, cooktop in use, remote lock allowed."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import RangeState
from .coordinator import RangeConfigEntry, RangeCoordinator
from .entity import RangeEntity


@dataclass(frozen=True, kw_only=True)
class RangeBinarySensorDescription(BinarySensorEntityDescription):
    """How a binary sensor reads the range state."""

    is_on: Callable[[RangeState], bool | None]


BINARY_SENSORS: tuple[RangeBinarySensorDescription, ...] = (
    # device_class lock: on means UNLOCKED
    RangeBinarySensorDescription(
        key="control_lock",
        device_class=BinarySensorDeviceClass.LOCK,
        is_on=lambda s: None if s.locked is None else not s.locked,
    ),
    RangeBinarySensorDescription(
        key="cooktop",
        device_class=BinarySensorDeviceClass.RUNNING,
        is_on=lambda s: s.cooktop_in_use,
    ),
    RangeBinarySensorDescription(
        key="remote_lock_allowed",
        entity_category=EntityCategory.DIAGNOSTIC,
        is_on=lambda s: s.remote_lock_allowed,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: RangeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the range's binary sensors."""
    async_add_entities(RangeBinarySensor(entry.runtime_data, description) for description in BINARY_SENSORS)


class RangeBinarySensor(RangeEntity, BinarySensorEntity):
    """A binary sensor of the range."""

    entity_description: RangeBinarySensorDescription

    def __init__(self, coordinator: RangeCoordinator, description: RangeBinarySensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        return self.entity_description.is_on(self.coordinator.data)
