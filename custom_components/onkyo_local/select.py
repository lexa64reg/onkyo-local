"""Input selector using the receiver's own input names."""

from homeassistant.components.select import SelectEntity
from homeassistant.exceptions import ServiceValidationError

from .entity import OnkyoEntity, OnkyoProcessingEntity
from .processing import SETTINGS


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    coordinator = entry.runtime_data
    async_add_entities([OnkyoInput(coordinator),
                        *(OnkyoProcessingSelect(coordinator, key) for key in ("accueq", "equalizer", "late_night"))])


class OnkyoProcessingSelect(OnkyoProcessingEntity, SelectEntity):
    _attr_icon = "mdi:tune"

    def __init__(self, coordinator, key: str) -> None:
        super().__init__(coordinator, key, SETTINGS[key].title)

    @property
    def options(self) -> list[str]:
        return [label for _value, label in self.coordinator.state.processing.options(self.key)]

    @property
    def current_option(self) -> str | None:
        return dict(self.coordinator.state.processing.options(self.key)).get(self.coordinator.state.processing.values[self.key])

    async def async_select_option(self, option: str) -> None:
        value = next((value for value, label in self.coordinator.state.processing.options(self.key) if label == option), None)
        if value is None:
            raise ServiceValidationError("Unknown sound-processing option")
        await self.coordinator.async_set_processing(self.key, value)


class OnkyoInput(OnkyoEntity, SelectEntity):
    _attr_icon = "mdi:audio-input-rca"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "input", "Input")

    @property
    def options(self) -> list[str]:
        return list(self.coordinator.state.source_options().values())

    @property
    def current_option(self) -> str | None:
        return self.coordinator.state.source_options().get(self.coordinator.state.source)

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.state.power is True

    async def async_select_option(self, option: str) -> None:
        if not self.available:
            raise ServiceValidationError("Receiver is in standby")
        code = next((key for key, name in self.coordinator.state.source_options().items() if name == option), None)
        if code is None:
            raise ServiceValidationError("Unknown input")
        await self.coordinator.async_send("SLI" + code)
