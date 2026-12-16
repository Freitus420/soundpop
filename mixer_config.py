"""Configuracao persistente do SoundPop."""

import json
import os
from copy import deepcopy
from pathlib import Path

DEFAULTS = {
    "theme": "wii",
    "layout": "wheel",
    "position": "center",
    "size": "medium",
    "x": None,
    "y": None,
}

VALID_THEMES = ("wii", "dark", "neon", "classic", "sakura", "matrix")
VALID_LAYOUTS = ("wheel", "grid", "list")
VALID_POSITIONS = (
    "center",
    "top-left",
    "top-right",
    "bottom-left",
    "bottom-right",
    "custom",
)
VALID_SIZES = ("small", "medium", "large")


def config_path():
    base = os.getenv("APPDATA") or str(Path.home())
    return Path(base) / "SoundPop" / "config.json"


class Config:
    def __init__(self):
        self.data = deepcopy(DEFAULTS)
        self.load()

    def load(self):
        path = config_path()
        try:
            if path.exists():
                loaded = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    for key in DEFAULTS:
                        if key in loaded:
                            self.data[key] = loaded[key]
        except Exception:
            pass
        self._sanitize()

    def _sanitize(self):
        if self.data.get("theme") not in VALID_THEMES:
            self.data["theme"] = DEFAULTS["theme"]
        if self.data.get("layout") not in VALID_LAYOUTS:
            self.data["layout"] = DEFAULTS["layout"]
        if self.data.get("position") not in VALID_POSITIONS:
            self.data["position"] = DEFAULTS["position"]
        if self.data.get("size") not in VALID_SIZES:
            self.data["size"] = DEFAULTS["size"]
        if self.data.get("position") == "custom":
            if not isinstance(self.data.get("x"), int) or not isinstance(
                self.data.get("y"), int
            ):
                self.data["position"] = "center"
                self.data["x"] = None
                self.data["y"] = None

    def save(self):
        try:
            path = config_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps(self.data, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except Exception:
            pass

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value):
        self.data[key] = value
