"""Shared defaults from src/config/defaults.json: the footage pool, clip cache and the disclaimer line.

  from defaults import FOOTAGE, CLIP_CACHE, THUMB_BG, DISCLAIMER, REPO
"""
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
_CFG = json.loads((REPO / "src" / "config" / "defaults.json").read_text(encoding="utf-8"))
FOOTAGE = REPO / _CFG["footage"]
CLIP_CACHE = REPO / _CFG["clip_cache"]
THUMB_BG = REPO / _CFG["thumb_bg"]
DISCLAIMER = _CFG["disclaimer"]
