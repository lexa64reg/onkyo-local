"""Input selector using the receiver's own input names."""

from homeassistant.components.select import SelectEntity
from homeassistant.exceptions import ServiceValidationError

from .entity import OnkyoEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    async_add_entities([OnkyoInput(entry.runtime_data)])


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
