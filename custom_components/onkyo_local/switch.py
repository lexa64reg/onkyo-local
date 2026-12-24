"""Music Optimizer switch."""

from homeassistant.components.switch import SwitchEntity
from homeassistant.exceptions import ServiceValidationError

from .entity import OnkyoEntity, OnkyoProcessingEntity
from .processing import SETTINGS


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    entities = [OnkyoProcessingSwitch(entry.runtime_data, key) for key in ("cinema_filter", "center_spread")]
    if "Music Optimizer" in entry.runtime_data.state.capabilities:
        entities.append(OnkyoOptimizer(entry.runtime_data))
    async_add_entities(entities)


class OnkyoProcessingSwitch(OnkyoProcessingEntity, SwitchEntity):
    _attr_icon = "mdi:surround-sound"

    def __init__(self, coordinator, key: str) -> None:
        super().__init__(coordinator, key, SETTINGS[key].title)

    @property
    def is_on(self) -> bool | None:
        value = self.coordinator.state.processing.values[self.key]
        return None if value is None else bool(value)

    async def async_turn_on(self, **kwargs) -> None:
        await self.coordinator.async_set_processing(self.key, 1)

    async def async_turn_off(self, **kwargs) -> None:
        await self.coordinator.async_set_processing(self.key, 0)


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
