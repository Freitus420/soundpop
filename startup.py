"""Inicializacao automatica com o Windows (HKCU + pasta Iniciar, sem admin)."""

import os
import sys

try:
    import winreg
except ImportError:  # pragma: no cover - apenas Windows
    winreg = None

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "SoundPop"


def autostart_command():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --minimized'
    script = os.path.abspath(os.path.join(os.path.dirname(__file__), "soundpop.py"))
    python = sys.executable
    pythonw = os.path.join(os.path.dirname(python), "pythonw.exe")
    if os.path.exists(pythonw):
        python = pythonw
    return f'"{python}" "{script}" --minimized'


def _startup_shortcut():
    appdata = os.getenv("APPDATA")
    if not appdata:
        return None
    return os.path.join(
        appdata,
        "Microsoft",
        "Windows",
        "Start Menu",
        "Programs",
        "Startup",
        "SoundPop.lnk",
    )


def is_enabled():
    if winreg is not None:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
                value, _ = winreg.QueryValueEx(key, VALUE_NAME)
                if value:
                    return True
        except OSError:
            pass
    shortcut = _startup_shortcut()
    return bool(shortcut and os.path.exists(shortcut))


def set_enabled(enabled):
    if winreg is None:
        return False, "Windows registry unavailable"
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE
        ) as key:
            if enabled:
                winreg.SetValueEx(
                    key, VALUE_NAME, 0, winreg.REG_SZ, autostart_command()
                )
            else:
                try:
                    winreg.DeleteValue(key, VALUE_NAME)
                except FileNotFoundError:
                    pass
    except OSError as exc:
        return False, str(exc)
    if not enabled:
        shortcut = _startup_shortcut()
        if shortcut and os.path.exists(shortcut):
            try:
                os.remove(shortcut)
            except OSError:
                pass
    return True, ""
