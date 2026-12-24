"""TX-NR575E sound-processing commands and signal-dependent availability.

References: the TX-NR575E Advanced Manual (Quick Menu) and ISCP_AVR_134.
Receiving state never produces control commands.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re


@dataclass(frozen=True)
class Setting:
    title: str
    prefix: str
    choices: tuple[tuple[int, str], ...]
    description: str


OFF_ON = ((0, "Выкл."), (1, "Вкл."))
SETTINGS = {
    "accueq": Setting("AccuEQ", "AEQ", ((0, "Выкл."), (1, "Все каналы"), (2, "Без фронтальных L/R")),
                      "Коррекция помещения"),
    "equalizer": Setting("Equalizer", "EQS", ((0, "Выкл."), (1, "Preset 1"), (2, "Preset 2"), (3, "Preset 3")),
                         "Выбор сохранённого пресета"),
    "cinema_filter": Setting("Cinema Filter", "RAS", OFF_ON, "Смягчение высоких частот"),
    "late_night": Setting("Late Night", "LTN", ((0, "Выкл."), (1, "Низкий / Вкл."), (2, "Высокий"), (3, "Авто")),
                          "Тихое прослушивание Dolby / DTS"),
    "av_sync": Setting("A/V Sync", "AVS", (), "Задержка звука"),
    "center_spread": Setting("Center Spread", "CTS", OFF_ON, "Расширение фронтальной сцены"),
    "dialog_control": Setting("Dialog Control", "DLC", tuple((i, f"+{i} дБ" if i else "0 дБ") for i in range(7)),
                              "Усиление диалогов DTS:X"),
}
PREFIX_KEYS = {spec.prefix: key for key, spec in SETTINGS.items()}
PROCESSING_QUERIES = tuple(spec.prefix + "QSTN" for spec in SETTINGS.values()) + ("DCEQSTN",)


def processing_command(key: str, value: int | str) -> str:
    spec = SETTINGS[key]
    if key == "av_sync":
        # Native increments respect the receiver's range, HDMI lip-sync and step.
        if value not in ("UP", "DOWN"):
            raise ValueError("Use the receiver's A/V Sync increment commands")
        return spec.prefix + value
    if type(value) is not int or value not in dict(spec.choices):
        raise ValueError("Unsupported sound-processing value")
    return spec.prefix + f"{value:02X}"


@dataclass
class ProcessingState:
    values: dict[str, int | None] = field(default_factory=lambda: dict.fromkeys(SETTINGS))
    answered: set[str] = field(default_factory=set)
    audio_format: str = ""
    dialog_enabled: bool | None = None

    def clear(self) -> None:
        self.values = dict.fromkeys(SETTINGS)
        self.answered.clear()
        self.audio_format = ""
        self.dialog_enabled = None

    def apply(self, message: str) -> bool:
        prefix, value = message[:3], message[3:]
        if prefix == "DCE":
            if value not in ("00", "01", "N/A"):
                return False
            self.dialog_enabled = None if value == "N/A" else value == "01"
            return True
        key = PREFIX_KEYS.get(prefix)
        if key is None:
            return False
        if value == "N/A":
            self.values[key] = None
            self.answered.add(key)
            return True
        if key == "av_sync":
            # AVS uses signed DECIMAL milliseconds; audio levels use hex.
            if not re.fullmatch(r"[+-]?\d{1,4}", value) or abs(int(value)) > 999:
                return False
            number = int(value)
        else:
            if not re.fullmatch(r"[0-9A-Fa-f]{2}", value):
                return False
            number = int(value, 16)
            if number not in dict(SETTINGS[key].choices):
                return False
        self.values[key] = number
        self.answered.add(key)
        return True

    def options(self, key: str) -> tuple[tuple[int, str], ...]:
        if key != "late_night":
            return SETTINGS[key].choices
        truehd = "TRUEHD" in self.audio_format.upper().replace(" ", "")
        if truehd:
            choices = ((0, "Выкл."), (1, "Вкл."), (3, "Авто"))
            if self.values[key] == 2:
                choices += ((2, "Высокий / Вкл."),)
            return choices
        choices = SETTINGS[key].choices[:3]
        # Preserve a receiver-reported Auto value even if IFA is incomplete.
        if self.values[key] == 3:
            choices += ((3, "Авто"),)
        return choices

    def unavailable(self, key: str, *, online: bool, power: str | None,
                    mode: str | None, mode_detail: str | None) -> str | None:
        if not online:
            return "Нет подключения"
        if power != "01":
            return "Ресивер в ожидании" if power == "00" else "Ожидание состояния питания"
        if mode in ("01", "11"):
            return "Недоступно в Direct / Pure Audio"
        if key == "cinema_filter":
            name = (mode_detail or "").upper()
            if mode == "00" or (name and not any(token in name for token in
                    ("DOLBY DIGITAL", "DOLBY SURROUND", "DOLBY TRUEHD", "MULTICH", "MULTI CH", "DTS", "DSD"))):
                return "Недоступно в этом режиме"
        audio_format = self.audio_format.upper()
        dtsx = "DTS:X" in audio_format or "DTS X" in audio_format
        if key == "center_spread" and "DOLBY SURROUND" not in (mode_detail or "").upper():
            return "Только Dolby Surround"
        if key == "dialog_control":
            if self.dialog_enabled is False:
                return "Только совместимый DTS:X"
            if not dtsx and self.dialog_enabled is not True:
                return "Только совместимый DTS:X"
        if key == "late_night":
            if audio_format and not any(name in audio_format for name in ("DOLBY", "DTS")):
                return "Только сигналы Dolby / DTS"
            if (dtsx or self.dialog_enabled is True) and self.values["dialog_control"] not in (None, 0):
                return "Недоступно при усилении диалогов"
        if key not in self.answered:
            return "Ожидание ответа ресивера"
        if self.values[key] is None:
            return "Недоступно для этого сигнала"
        return None
