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
# Shared eISCP codes can name different decoders on different generations.
# Prefer IFA's actual listening-mode text when the receiver provides it.
MODE_NAMES = {
    "00": "Stereo", "01": "Direct", "02": "Surround",
    "03": "Game-RPG", "04": "THX", "05": "Game-Action", "06": "Game-Rock",
    "07": "Mono Movie", "08": "Orchestra", "09": "Unplugged",
    "0A": "Studio-Mix", "0B": "TV Logic", "0C": "All Ch Stereo",
    "0D": "Theater-Dimensional", "0E": "Game-Sports", "0F": "Mono",
    "11": "Pure Audio", "12": "Multiplex", "13": "Full Mono",
    "14": "Dolby Virtual", "15": "DTS Surround Sensation", "16": "Audyssey DSX",
    "1F": "Whole House", "40": "Straight Decode", "41": "Dolby EX",
    "42": "THX Cinema", "43": "THX Surround EX", "44": "THX Music",
    "45": "THX Games", "50": "THX Cinema", "51": "THX Music", "52": "THX Games",
    "80": "Dolby Atmos / Dolby Surround", "81": "PLII / PLIIx Music",
    "82": "DTS:X / Neural:X", "83": "Neo:6 / Neo:X Music",
    "84": "Dolby Surround THX Cinema", "85": "DTS Neural:X THX Cinema",
    "86": "PLII / PLIIx Game", "87": "Neural Surround", "88": "Neural THX",
    "89": "Dolby Surround THX Games", "8A": "DTS Neural:X THX Games",
    "8B": "Dolby Surround THX Music", "8C": "DTS Neural:X THX Music",
    "8D": "Neural THX Cinema", "8E": "Neural THX Music", "8F": "Neural THX Games",
    "90": "PLIIz Height",
}
