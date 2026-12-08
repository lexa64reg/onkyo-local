"""Music Optimizer switch."""

from homeassistant.components.switch import SwitchEntity
from homeassistant.exceptions import ServiceValidationError

from .entity import OnkyoEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    if "Music Optimizer" in entry.runtime_data.state.capabilities:
        async_add_entities([OnkyoOptimizer(entry.runtime_data)])


class OnkyoOptimizer(OnkyoEntity, SwitchEntity):
    _attr_icon = "mdi:music-note-plus"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "optimizer", "Music Optimizer")

    @property
    def available(self) -> bool:
        return (super().available and self.coordinator.state.tone_allowed
                and self.coordinator.state.optimizer is not None)

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.state.optimizer

    async def async_turn_on(self, **kwargs) -> None:
        if not self.available:
            raise ServiceValidationError("Music Optimizer is currently unavailable")
        await self.coordinator.async_send("MOT01")

    async def async_turn_off(self, **kwargs) -> None:
        if not self.available:
            raise ServiceValidationError("Music Optimizer is currently unavailable")
        await self.coordinator.async_send("MOT00")
