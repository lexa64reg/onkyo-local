"""Device state independent of Home Assistant and the desktop application."""

from __future__ import annotations

from dataclasses import dataclass, field
import re
import xml.etree.ElementTree as ET

from .const import LEVELS, MODE_NAMES
from .protocol import audio_controls, audio_levels, receiver_info
from .processing import PREFIX_KEYS, ProcessingState


@dataclass
class ReceiverState:
    model: str = "Onkyo TX-NR575E"
    identifier: str = ""
    firmware: str = ""
    inputs: dict[str, str] = field(default_factory=dict)
    modes: dict[str, str] = field(default_factory=dict)
    capabilities: dict[str, dict[str, str]] = field(default_factory=dict)
    volume_max: int = 100
    information_received: bool = False
    power: bool | None = None
    volume: int | None = None
    muted: bool | None = None
    source: str | None = None
    mode: str | None = None
    mode_detail: str | None = None
    optimizer: bool | None = None
    levels: dict[str, int | None] = field(default_factory=lambda: dict.fromkeys(LEVELS))
    processing: ProcessingState = field(default_factory=ProcessingState)
    processing_context: int = 0

    def clear_live(self) -> None:
        self.power = self.volume = self.muted = self.source = self.mode = self.optimizer = None
        self.clear_audio()

    def clear_audio(self) -> None:
        self.levels = dict.fromkeys(LEVELS)
        self.optimizer = None
        self.mode_detail = None
        self.clear_processing()

    def clear_processing(self) -> None:
        self.processing.clear()
        self.processing_context += 1

    def apply(self, message: str) -> bool:
        prefix, value = message[:3], message[3:]
        if prefix in PREFIX_KEYS or prefix == "DCE":
            return self.processing.apply(message)
        if prefix == "NRI":
            self.model, inputs, modes = receiver_info(value)
            self.inputs, self.modes = dict(inputs), dict(modes)
            self.capabilities = audio_controls(value)
            root = ET.fromstring(value)
            device = root if root.tag == "device" else root.find("device")
            if device is None:
                raise ValueError("Missing receiver identity")
            self.identifier = (device.findtext("macaddress") or device.findtext("deviceserial") or "").strip().lower()
            self.firmware = device.findtext("firmwareversion") or ""
            # Use the TX-NR575E native 0..100 absolute scale, as in the
            # desktop remote. NRI's volmax is not the configured user limit.
            # The receiver enforces its own Maximum Volume setting.
            self.information_received = True
        elif prefix == "PWR" and value in ("00", "01"):
            if self.power is not (value == "01"):
                self.clear_audio()
            self.power = value == "01"
        elif prefix == "MVL":
            if value == "N/A":
                self.volume = None
            elif re.fullmatch(r"[0-9A-Fa-f]{2}", value):
                self.volume = int(value, 16)
            else:
                return False
        elif prefix == "AMT" and value in ("00", "01", "N/A"):
            self.muted = None if value == "N/A" else value == "01"
        elif prefix == "SLI" and re.fullmatch(r"[0-9A-Fa-f]{2}", value):
            source = value.upper()
            if self.source is not None and source != self.source:
                self.clear_audio()
            self.source = source
        elif prefix == "LMD" and re.fullmatch(r"[0-9A-Fa-f]{2}", value):
            mode = value.upper()
            if mode != self.mode:
                self.mode_detail = None
                if self.mode is not None:
                    self.clear_processing()
            self.mode = mode
        elif prefix == "IFA":
            # eISCP audio information: input, format, rate, channels,
            # listening mode, output channels, ... . Prefer the receiver's
            # text to a guessed decoder name for the shared 80/82/40 codes.
            fields = value.split(",")
            name = fields[4].strip() if len(fields) > 4 else ""
            name = name if name and name.upper() not in ("N/A", "UNKNOWN", "---") else None
            audio_format = fields[1].strip() if len(fields) > 1 else ""
            if ((self.processing.audio_format and self.processing.audio_format != audio_format)
                    or (self.mode_detail and self.mode_detail != name)):
                self.clear_processing()
            self.processing.audio_format = audio_format
            self.mode_detail = name
        elif prefix in ("TFR", "CTL", "SWL"):
            if value == "N/A":
                for key in {"TFR": ("bass", "treble"), "CTL": ("center",), "SWL": ("subwoofer",)}[prefix]:
                    self.levels[key] = None
            else:
                levels = audio_levels(message)
                if not levels:
                    return False
                self.levels.update(levels)
        elif prefix == "MOT" and value in ("00", "01", "N/A"):
            self.optimizer = None if value == "N/A" else value == "01"
        else:
            return False
        return True

    @property
    def tone_allowed(self) -> bool:
        return self.power is True and self.mode not in ("01", "11")

    @property
    def mode_name(self) -> str | None:
        return self.mode_detail or MODE_NAMES.get(self.mode, f"Mode {self.mode}" if self.mode else None)

    def level_available(self, key: str) -> bool:
        return (self.power is True and LEVELS[key][1] in self.capabilities
                and self.levels[key] is not None
                and (key not in ("bass", "treble") or self.tone_allowed))

    def level_limits(self, key: str) -> tuple[int, int, int]:
        attrs = self.capabilities.get(LEVELS[key][1], {})
        try:
            minimum = int(attrs.get("min", LEVELS[key][2]))
            maximum = int(attrs.get("max", LEVELS[key][3]))
            step = int(attrs.get("step", "1"))
            if minimum < maximum and step > 0:
                return minimum, maximum, step
        except ValueError:
            pass
        return LEVELS[key][2], LEVELS[key][3], 1

    def source_options(self) -> dict[str, str]:
        counts = {name: list(self.inputs.values()).count(name) for name in self.inputs.values()}
        return {code: f"{name} ({code})" if counts[name] > 1 else name for code, name in self.inputs.items()}

    def processing_reason(self, key: str, *, online: bool = True) -> str | None:
        return self.processing.unavailable(key, online=online,
                power=None if self.power is None else "01" if self.power else "00",
                mode=self.mode, mode_detail=self.mode_detail)

    def snapshot(self) -> dict:
        return {"power": self.power, "volume": self.volume, "muted": self.muted,
                "source": self.source, "mode": self.mode, "mode_detail": self.mode_detail,
                "optimizer": self.optimizer,
                "levels": dict(self.levels), "inputs": dict(self.inputs), "modes": dict(self.modes),
                "capabilities": {key: dict(value) for key, value in self.capabilities.items()},
                "processing": dict(self.processing.values), "processing_answered": sorted(self.processing.answered),
                "audio_format": self.processing.audio_format, "dialog_enabled": self.processing.dialog_enabled,
                "processing_context": self.processing_context,
                "model": self.model, "firmware": self.firmware, "volume_max": self.volume_max}
