"""Current listening mode."""

from homeassistant.components.sensor import SensorEntity

from .entity import OnkyoEntity, OnkyoProcessingEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    async_add_entities([OnkyoModeSensor(entry.runtime_data), OnkyoAVSyncSensor(entry.runtime_data)])


class OnkyoAVSyncSensor(OnkyoProcessingEntity, SensorEntity):
    _attr_icon = "mdi:timer-outline"
    _attr_native_unit_of_measurement = "ms"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "av_sync", "A/V Sync")

    @property
    def native_value(self) -> int | None:
        return self.coordinator.state.processing.values[self.key]


class OnkyoModeSensor(OnkyoEntity, SensorEntity):
    _attr_icon = "mdi:surround-sound"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "listening_mode", "Listening Mode")

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.state.power is True

    @property
    def native_value(self) -> str | None:
        return self.coordinator.state.mode_name
