"""Native-volume and sound sliders."""

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.exceptions import ServiceValidationError

from .const import LEVELS
from .entity import OnkyoEntity, OnkyoProcessingEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    coordinator = entry.runtime_data
    entities = [OnkyoVolume(coordinator), OnkyoDialogControl(coordinator)]
    entities.extend(OnkyoLevel(coordinator, key) for key, spec in LEVELS.items()
                    if spec[1] in coordinator.state.capabilities)
    async_add_entities(entities)


class OnkyoDialogControl(OnkyoProcessingEntity, NumberEntity):
    _attr_mode = NumberMode.SLIDER
    _attr_icon = "mdi:account-voice"
    _attr_native_unit_of_measurement = "dB"
    _attr_native_min_value = 0
    _attr_native_max_value = 6
    _attr_native_step = 1

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "dialog_control", "Dialog Control")

    @property
    def native_value(self) -> float | None:
        return self.coordinator.state.processing.values[self.key]

    async def async_set_native_value(self, value: float) -> None:
        if not float(value).is_integer() or not 0 <= value <= 6:
            raise ServiceValidationError("Dialog Control must be an integer from 0 to 6 dB")
        await self.coordinator.async_set_processing(self.key, int(value))


class OnkyoLevel(OnkyoEntity, NumberEntity):
    _attr_mode = NumberMode.SLIDER
    _attr_native_unit_of_measurement = "dB"

    def __init__(self, coordinator, key: str) -> None:
        spec = LEVELS[key]
        super().__init__(coordinator, key, spec[0])
        self._attr_icon = spec[4]
        self._attr_native_min_value, self._attr_native_max_value, self._attr_native_step = coordinator.state.level_limits(key)

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.state.level_available(self.key)

    @property
    def native_value(self) -> float | None:
        return self.coordinator.state.levels[self.key]

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_set_level(self.key, value)


class OnkyoVolume(OnkyoEntity, NumberEntity):
    _attr_mode = NumberMode.SLIDER
    _attr_icon = "mdi:volume-high"
    _attr_native_min_value = 0
    _attr_native_step = 1

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "volume", "Volume")
        self._attr_native_max_value = coordinator.state.volume_max

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.state.power is True and self.native_value is not None

    @property
    def native_value(self) -> float | None:
        return self.coordinator.state.volume

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_set_volume(value)
