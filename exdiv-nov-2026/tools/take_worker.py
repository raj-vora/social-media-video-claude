"""Moved to src/voice/take_worker.py (shared by every series). This path keeps old commands working."""
import runpy
from pathlib import Path

runpy.run_path(str(Path(__file__).resolve().parents[2] / "src" / "voice" / "take_worker.py"), run_name="__main__")
