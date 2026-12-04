"""Sensors: one per burner, the oven, and when LG last updated the status."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import RangeState
from .const import BURNER_STATES, BURNERS, OVEN_STATES
from .coordinator import RangeConfigEntry, RangeCoordinator
from .entity import RangeEntity


@dataclass(frozen=True, kw_only=True)
class RangeSensorDescription(SensorEntityDescription):
    """How a sensor reads the range state."""

    value: Callable[[RangeState], str | datetime | None]


def _burner(name: str) -> RangeSensorDescription:
    return RangeSensorDescription(
        key=f"burner_{name}",
        device_class=SensorDeviceClass.ENUM,
        options=list(dict.fromkeys(BURNER_STATES.values())),
        icon="mdi:stove",
        value=lambda s: s.burners.get(name),
    )


SENSORS: tuple[RangeSensorDescription, ...] = (
    *(_burner(name) for name in BURNERS.values()),
    RangeSensorDescription(
        key="oven",
        device_class=SensorDeviceClass.ENUM,
        options=list(OVEN_STATES.values()),
        value=lambda s: s.oven,
    ),
    RangeSensorDescription(
        key="lg_updated",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda s: s.updated,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: RangeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the range's sensors."""
    async_add_entities(RangeSensor(entry.runtime_data, description) for description in SENSORS)


class RangeSensor(RangeEntity, SensorEntity):
    """A sensor of the range."""

    entity_description: RangeSensorDescription

    def __init__(self, coordinator: RangeCoordinator, description: RangeSensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> str | datetime | None:
        return self.entity_description.value(self.coordinator.data)
