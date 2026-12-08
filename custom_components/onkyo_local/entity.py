"""Shared device identity and availability."""

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import OnkyoCoordinator


class OnkyoEntity(CoordinatorEntity[OnkyoCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: OnkyoCoordinator, key: str, name: str | None) -> None:
        super().__init__(coordinator)
        self.key = key
        identity = coordinator.entry.unique_id or coordinator.entry.entry_id
        self._attr_unique_id = f"{identity}_{key}"
        self._attr_name = name
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, identity)}, name=coordinator.entry.title,
            manufacturer="Onkyo", model=coordinator.state.model,
            sw_version=coordinator.state.firmware or None,
        )

    @property
    def capability_attributes(self) -> dict:
        # HA omits extra_state_attributes while an entity is unavailable.
        # Keep the card's device/control identifiers in static capabilities so
        # disabled sliders remain visible in standby and after a disconnect.
        return {
            **(super().capability_attributes or {}),
            "onkyo_receiver": self.coordinator.entry.entry_id,
            "onkyo_control": self.key,
        }

    @property
    def available(self) -> bool:
        return self.coordinator.connected and super().available
