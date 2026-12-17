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
    "hotkey": "ctrl+alt+m",
    "hotkey_output": "ctrl+alt+o",
    "autostart": False,
    "start_minimized": False,
    "always_on_top": True,
    "opacity": 1.0,
    "reduce_motion": False,
    "language": "auto",
    "favorites": [],
    "hidden": [],
    "profiles": {},
    "check_updates": True,
    "auto_update": True,
}

VALID_THEMES = (
    "wii",
    "minimal",
    "dark",
    "neon",
    "classic",
    "sakura",
    "matrix",
)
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
VALID_LANGUAGES = ("auto", "pt", "en")
PROFILE_SLOTS = ("1", "2", "3", "4")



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
        for key in ("hotkey", "hotkey_output"):
            if not isinstance(self.data.get(key), str) or not self.data[
                key
            ].strip():
                self.data[key] = DEFAULTS[key]
        for key in (
            "autostart",
            "start_minimized",
            "always_on_top",
            "reduce_motion",
            "check_updates",
            "auto_update",
        ):
            if not isinstance(self.data.get(key), bool):
                self.data[key] = DEFAULTS[key]
        try:
            opacity = float(self.data.get("opacity", 1.0))
        except (TypeError, ValueError):
            opacity = 1.0
        self.data["opacity"] = max(0.55, min(1.0, opacity))
        if self.data.get("language") not in VALID_LANGUAGES:
            self.data["language"] = DEFAULTS["language"]
        for key in ("favorites", "hidden"):
            value = self.data.get(key)
            if not isinstance(value, list):
                value = []
            self.data[key] = [
                str(item).lower() for item in value if isinstance(item, str)
            ]
        profiles = self.data.get("profiles")
        if not isinstance(profiles, dict):
            profiles = {}
        clean_profiles = {}
        for slot in PROFILE_SLOTS:
            profile = profiles.get(slot)
            if not isinstance(profile, dict):
                continue
            volumes = profile.get("volumes")
            muted = profile.get("muted")
            if not isinstance(volumes, dict):
                volumes = {}
            if not isinstance(muted, dict):
                muted = {}
            clean_volumes = {}
            for name, volume in volumes.items():
                if not isinstance(name, str):
                    continue
                try:
                    clean_volumes[name.lower()] = max(
                        0.0, min(1.0, float(volume))
                    )
                except (TypeError, ValueError):
                    continue
            clean_muted = {
                str(name).lower(): bool(value)
                for name, value in muted.items()
                if isinstance(name, str)
            }
            clean_profiles[slot] = {
                "name": str(profile.get("name") or f"Perfil {slot}"),
                "volumes": clean_volumes,
                "muted": clean_muted,
                "device": (
                    profile.get("device")
                    if isinstance(profile.get("device"), str)
                    else None
                ),
            }
        self.data["profiles"] = clean_profiles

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
