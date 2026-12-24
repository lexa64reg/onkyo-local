"""Listening-mode category buttons."""

from homeassistant.components.button import ButtonEntity
from homeassistant.exceptions import ServiceValidationError

from .const import MODE_BUTTONS
from .entity import OnkyoEntity, OnkyoProcessingEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    coordinator = entry.runtime_data
    entities = [OnkyoMode(coordinator, code, name) for code, name in MODE_BUTTONS.items()
                if code in coordinator.state.modes]
    entities.extend(OnkyoAVSyncStep(coordinator, direction) for direction in ("DOWN", "UP"))
    async_add_entities(entities)


class OnkyoAVSyncStep(OnkyoProcessingEntity, ButtonEntity):
    def __init__(self, coordinator, direction: str) -> None:
        super().__init__(coordinator, "av_sync_" + direction.lower(),
                         "A/V Sync " + ("−" if direction == "DOWN" else "+"), "av_sync")
        self.direction = direction
        self._attr_icon = "mdi:minus" if direction == "DOWN" else "mdi:plus"

    async def async_press(self) -> None:
        await self.coordinator.async_set_processing("av_sync", self.direction)


class OnkyoMode(OnkyoEntity, ButtonEntity):
    _attr_icon = "mdi:surround-sound"

    def __init__(self, coordinator, code: str, name: str) -> None:
        key = {"MOVIE": "movie", "MUSIC": "music", "GAME": "game", "00": "stereo"}[code]
        super().__init__(coordinator, key, name)
        self.code = code

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.state.power is True

    async def async_press(self) -> None:
        if not self.available:
            raise ServiceValidationError("Listening mode is currently unavailable")
        await self.coordinator.async_send("LMD" + self.code)
