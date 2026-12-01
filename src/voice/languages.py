"""Per-language settings (speaker, tempo, folder name, text path, footer and closing lines) from
src/config/languages.json. Every tool reads them from here instead of keeping its own table.

  import languages as LG
  LG.get("gu")["tempo"]          -> 1.4
  LG.speaker("mr")               -> "Sanjay"
  LG.voice_params("hi")          -> {"speaker": "Aman"}   (the Parler params; the sentence cache key depends on them)
  LG.name("gu")                  -> "gujarati"            (script and voice folder names)
  LG.code("marathi")             -> "mr"
  LG.table(en={"speaker": "Raghav"})   a copy of the whole table with per-series overrides

Shell scripts: `python3 src/voice/languages.py speaker gu` prints one field.
"""
import copy
import json
import sys
from pathlib import Path

CONFIG = Path(__file__).resolve().parents[1] / "config" / "languages.json"
_TABLE = {k: v for k, v in json.loads(CONFIG.read_text(encoding="utf-8")).items() if not k.startswith("_")}
CODES = tuple(_TABLE)


def get(code):
    """The settings of one language code (hi, en, mr, gu)."""
    if code not in _TABLE:
        raise KeyError(f"unknown language {code!r}: add it to {CONFIG}")
    return _TABLE[code]


def speaker(code):
    return get(code)["speaker"]


def tempo(code):
    return get(code)["tempo"]


def name(code):
    return get(code)["name"]


def text_lang(code):
    return get(code)["text_lang"]


def footer(code):
    return get(code)["footer"]


def voice_params(code, speaker_override=None):
    return {"speaker": speaker_override or speaker(code)}


def code(long_name):
    """'marathi' -> 'mr'. Accepts a code too."""
    if long_name in _TABLE:
        return long_name
    for c, v in _TABLE.items():
        if v["name"] == long_name:
            return c
    raise KeyError(f"unknown language {long_name!r}")


def table(**overrides):
    """A copy of the table; overrides are per-code dicts merged on top, e.g. table(en={"speaker": "Raghav"})."""
    out = copy.deepcopy(_TABLE)
    for c, extra in overrides.items():
        out[c].update(extra)
    return out


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: languages.py FIELD CODE   e.g. languages.py speaker gu")
    print(get(sys.argv[2])[sys.argv[1]])
