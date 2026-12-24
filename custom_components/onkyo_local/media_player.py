"""Main-zone media player."""

import math

from homeassistant.components.media_player import MediaPlayerEntity, MediaPlayerEntityFeature, MediaPlayerState
from homeassistant.exceptions import ServiceValidationError

from .const import MODE_BUTTONS
from .entity import OnkyoEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    async_add_entities([OnkyoPlayer(entry.runtime_data)])


class OnkyoPlayer(OnkyoEntity, MediaPlayerEntity):
    _attr_icon = "mdi:audio-video"
    _attr_supported_features = (MediaPlayerEntityFeature.TURN_ON | MediaPlayerEntityFeature.TURN_OFF
                               | MediaPlayerEntityFeature.VOLUME_SET | MediaPlayerEntityFeature.VOLUME_STEP
                               | MediaPlayerEntityFeature.VOLUME_MUTE | MediaPlayerEntityFeature.SELECT_SOURCE
                               | MediaPlayerEntityFeature.SELECT_SOUND_MODE)

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "receiver", None)

    @property
    def state(self) -> MediaPlayerState | None:
        if self.coordinator.state.power is None:
            return None
        return MediaPlayerState.ON if self.coordinator.state.power else MediaPlayerState.OFF

    @property
    def volume_level(self) -> float | None:
        value = self.coordinator.state.volume
        return min(1.0, max(0.0, value / self.coordinator.state.volume_max)) if value is not None else None

    @property
    def volume_step(self) -> float:
        return 1 / self.coordinator.state.volume_max

    @property
    def is_volume_muted(self) -> bool | None:
        return self.coordinator.state.muted

    @property
    def source(self) -> str | None:
        return self.coordinator.state.source_options().get(self.coordinator.state.source)

    @property
    def source_list(self) -> list[str]:
        return list(self.coordinator.state.source_options().values())

    @property
    def sound_mode(self) -> str | None:
        return self.coordinator.state.mode_name

    @property
    def sound_mode_list(self) -> list[str]:
        return [name for code, name in MODE_BUTTONS.items() if code in self.coordinator.state.modes]

    @property
    def extra_state_attributes(self) -> dict:
        return {"onkyo_processing_context": self.coordinator.state.processing_context,
                "audio_format": self.coordinator.state.processing.audio_format or None}

    async def async_turn_on(self) -> None:
        await self.coordinator.async_send("PWR01")

    async def async_turn_off(self) -> None:
        await self.coordinator.async_send("PWR00")

    async def async_set_volume_level(self, volume: float) -> None:
        if not math.isfinite(volume) or not 0 <= volume <= 1:
            raise ServiceValidationError("Volume must be between zero and one")
        await self.coordinator.async_set_volume(round(volume * self.coordinator.state.volume_max))

    async def async_volume_up(self) -> None:
        await self.coordinator.async_send("MVLUP")

    async def async_volume_down(self) -> None:
        await self.coordinator.async_send("MVLDOWN")

    async def async_mute_volume(self, mute: bool) -> None:
        await self.coordinator.async_send("AMT01" if mute else "AMT00")

    async def async_select_source(self, source: str) -> None:
        code = next((key for key, name in self.coordinator.state.source_options().items() if name == source), None)
        if code is None:
            raise ServiceValidationError("Unknown input")
        await self.coordinator.async_send("SLI" + code)

    async def async_select_sound_mode(self, sound_mode: str) -> None:
        code = next((key for key, name in MODE_BUTTONS.items() if name == sound_mode and key in self.coordinator.state.modes), None)
        if code is None:
            raise ServiceValidationError("Unknown listening mode")
        await self.coordinator.async_send("LMD" + code)
