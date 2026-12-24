"""One shared, persistent eISCP connection for every entity of a receiver."""

from __future__ import annotations

import asyncio
import logging
import xml.etree.ElementTree as ET

from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN
from .model import ReceiverState
from .protocol import AUDIO_STATUS_COMMANDS, Session, audio_level_command
from .processing import PROCESSING_QUERIES, processing_command

_LOGGER = logging.getLogger(__name__)


async def async_probe(host: str, port: int) -> ReceiverState:
    """Interview the receiver without changing any setting."""
    loop = asyncio.get_running_loop()
    complete = asyncio.Event()
    state = ReceiverState()
    error = None

    def receive(kind: str, value: str) -> None:
        nonlocal error
        if kind == "message":
            try:
                state.apply(value)
            except (ValueError, ET.ParseError) as exc:
                error = exc
                complete.set()
            if state.information_received:
                complete.set()
        elif kind == "error":
            error = OSError(value)
            complete.set()

    def emit(kind: str, value: str) -> None:
        if not loop.is_closed():
            loop.call_soon_threadsafe(receive, kind, value)

    session = Session(host, port, emit)
    session.start()
    try:
        await asyncio.wait_for(complete.wait(), 8)
        if error or not state.information_received:
            raise OSError("Receiver did not provide its identity") from error
        return state
    finally:
        session.stop()


class OnkyoCoordinator(DataUpdateCoordinator[dict]):
    def __init__(self, hass: HomeAssistant, entry) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN, config_entry=entry, always_update=False)
        self.entry = entry
        self.state = ReceiverState()
        self.connected = False
        self.session: Session | None = None
        self._epoch = 0
        self._stopped = False
        self._first = asyncio.Event()
        self._initial_error: str | None = None
        self._cancel_retry = None
        self._retry_delay = 5
        self._initializing = True

    async def async_initialize(self) -> None:
        self._start_session()
        try:
            await asyncio.wait_for(self._first.wait(), 8)
            if self._initial_error or not self.state.information_received:
                raise OSError(self._initial_error or "No receiver information")
        except BaseException:
            self.stop()
            raise
        self._initializing = False

    @callback
    def _start_session(self) -> None:
        if self._stopped:
            return
        if self.session:
            self.session.stop()
        self._epoch += 1
        epoch = self._epoch
        self.connected = False
        self.state.clear_live()

        def emit(kind: str, value: str) -> None:
            if not self.hass.loop.is_closed():
                self.hass.loop.call_soon_threadsafe(self._receive, epoch, kind, value)

        self.session = Session(self.entry.data["host"], self.entry.data["port"], emit)
        self.session.start()

    @callback
    def _receive(self, epoch: int, kind: str, value: str) -> None:
        if self._stopped or epoch != self._epoch:
            return
        if kind == "connection":
            if value == "connected":
                self._retry_delay = 5
            elif value == "disconnected":
                self.connected = False
                self.async_set_update_error(UpdateFailed("Receiver disconnected"))
                self._retry()
            return
        if kind == "error":
            self.connected = False
            self._initial_error = value
            self._first.set()
            self.async_set_update_error(UpdateFailed(value))
            return
        if kind != "message":
            return
        previous_source, previous_power = self.state.source, self.state.power
        previous_processing_context = self.state.processing_context
        previous_dialog = self.state.processing.values["dialog_control"]
        try:
            if not self.state.apply(value):
                return
        except (ValueError, ET.ParseError):
            _LOGGER.warning("Ignoring malformed %s response", value[:3])
            return
        if value.startswith("NRI"):
            if (self.state.identifier and self.entry.unique_id
                    and self.state.identifier != self.entry.unique_id):
                self._initial_error = "Receiver identity changed; reconfigure this integration"
                self._first.set()
                self.stop()
                self.async_set_update_error(UpdateFailed(self._initial_error))
                return
            self.connected = True
        self.async_set_updated_data({**self.state.snapshot(), "connected": self.connected})
        if value.startswith("LMD") and self.state.power is True:
            # MOVIE/MUSIC/GAME can report a shared code (80 or 82). Ask for
            # the full mode name after the mode event, including same-code
            # decoder changes. These are read-only queries.
            try:
                self.session.send("IFAQSTN")
            except (OSError, ValueError):
                pass
        if self.state.information_received and self.state.power is not None:
            self._first.set()
        # Tone/optimizer are input-dependent. Read them again, never restore
        # old values onto the newly selected input or after power-on.
        if ((previous_source is not None and previous_source != self.state.source)
                or (previous_power is False and self.state.power is True)):
            for command in AUDIO_STATUS_COMMANDS:
                try:
                    self.session.send(command)
                except (OSError, ValueError):
                    break
        elif previous_power is True and self.state.power is True and previous_processing_context != self.state.processing_context:
            self._query_processing()
        elif (value.startswith("DLC") and self.state.power is True and previous_dialog is not None
              and previous_dialog != self.state.processing.values["dialog_control"]):
            self._query_processing(("LTNQSTN", "DCEQSTN"))

    @callback
    def _query_processing(self, queries=PROCESSING_QUERIES) -> None:
        if self.session is None:
            return
        for query in queries:
            try:
                self.session.send(query)
            except (OSError, ValueError):
                break

    @callback
    def _retry(self) -> None:
        if self._stopped or self._initializing or self._cancel_retry:
            return

        @callback
        def restart(_now) -> None:
            self._cancel_retry = None
            self._start_session()

        self._cancel_retry = async_call_later(self.hass, self._retry_delay, restart)
        self._retry_delay = min(60, self._retry_delay * 2)

    async def async_send(self, command: str) -> None:
        if not self.connected or self.session is None:
            raise HomeAssistantError("Onkyo is not connected")
        try:
            self.session.send(command)
        except (OSError, ValueError) as exc:
            raise HomeAssistantError(str(exc)) from exc

    async def async_set_level(self, key: str, value: float) -> None:
        if not self.state.level_available(key):
            raise ServiceValidationError("This audio control is currently unavailable")
        minimum, maximum, step = self.state.level_limits(key)
        if not float(value).is_integer() or not minimum <= value <= maximum or (value-minimum) % step:
            raise ServiceValidationError("Invalid audio level")
        await self.async_send(audio_level_command(key, int(value)))

    async def async_set_volume(self, value: float) -> None:
        if not float(value).is_integer() or not 0 <= value <= self.state.volume_max:
            raise ServiceValidationError("Invalid native volume level")
        await self.async_send(f"MVL{int(value):02X}")

    async def async_set_processing(self, key: str, value: int | str) -> None:
        reason = self.state.processing_reason(key, online=self.connected)
        if reason is not None:
            raise ServiceValidationError(reason)
        if key != "av_sync" and value not in dict(self.state.processing.options(key)):
            raise ServiceValidationError("Unsupported sound-processing option")
        try:
            command = processing_command(key, value)
        except ValueError as exc:
            raise ServiceValidationError(str(exc)) from exc
        await self.async_send(command)

    @callback
    def stop(self) -> None:
        self._stopped = True
        self._epoch += 1
        self.connected = False
        if self._cancel_retry:
            self._cancel_retry()
            self._cancel_retry = None
        if self.session:
            self.session.stop()
            self.session = None
