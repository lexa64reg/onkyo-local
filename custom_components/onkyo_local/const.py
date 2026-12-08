"""Constants for the TX-NR575E local integration."""

DOMAIN = "onkyo_local"
DEFAULT_PORT = 60128
PLATFORMS = ["media_player", "number", "switch", "button", "select", "sensor"]
LEVELS = {
    "bass": ("Bass", "Bass", -10, 10, "mdi:tune-vertical"),
    "treble": ("Treble", "Treble", -10, 10, "mdi:tune-vertical"),
    "center": ("Center Level", "Center Level", -12, 12, "mdi:speaker"),
    "subwoofer": ("Subwoofer Level", "Subwoofer Level", -15, 12, "mdi:speaker-wireless"),
}
MODE_BUTTONS = {"MOVIE": "Movie", "MUSIC": "Music", "GAME": "Game", "00": "Stereo"}
MODE_NAMES = {"00": "Stereo", "01": "Direct", "0C": "All Ch Stereo", "11": "Pure Audio"}
