"""SoundPop - mixer de volume por aplicativo com temas, layouts e ondas de audio."""

import math
import os
import queue
import subprocess
import sys
import threading

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import (
    QBrush,
    QColor,
    QCursor,
    QDesktopServices,
    QFont,
    QGuiApplication,
    QIcon,
    QKeySequence,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (
    QApplication,
    QMenu,
    QStyle,
    QSystemTrayIcon,
    QWidget,
)

from i18n import make_tr, resolve_language
from mixer_audio import (
    AppEntry,
    collect_entries,
    current_default_output_id,
    get_master_state,
    list_output_devices,
    set_default_output,
    set_master_muted as apply_master_muted,
    set_master_volume as apply_master_volume,
)
from mixer_config import Config
from settings_panel import REPO_NAME, REPO_OWNER, SettingsOverlay
from startup import is_enabled as autostart_is_enabled
from startup import set_enabled as autostart_set_enabled
from themes import THEME_ORDER, THEMES, color
from updater import UpdateChecker, UpdateDownloader

APP_VERSION = "1.2.0"

SETTINGS_MIN_W = 470
SETTINGS_MIN_H = 590
CORNER_MARGIN = 24.0
CONTROL_SIZE = 28.0
CONTROL_MARGIN = 10.0
CONTROL_GAP = 6.0
OUTPUT_PILL_HEIGHT = 26.0

DEFAULT_FONT_FAMILIES = ["Arial Rounded MT Bold", "Segoe UI", "Arial"]
SYMBOL_FONT_FAMILIES = ["Segoe UI Symbol", "Segoe UI"]

VALID_HOTKEY_TOKENS = {
    "ctrl": "ctrl",
    "control": "ctrl",
    "alt": "alt",
    "shift": "shift",
    "meta": "windows",
    "win": "windows",
    "super": "windows",
    "cmd": "windows",
    "windows": "windows",
}

HOTKEY_KEY_ALIASES = {
    "del": "delete",
    "ins": "insert",
    "pgup": "page up",
    "pgdown": "page down",
    "esc": "escape",
    "return": "enter",
    "print": "print screen",
    "backspace": "backspace",
    "space": "space",
    "tab": "tab",
    "home": "home",
    "end": "end",
    "left": "left",
    "right": "right",
    "up": "up",
    "down": "down",
    "pageup": "page up",
    "pagedown": "page down",
}


def resource_path(relative):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, relative)


def ui_font(size, bold=False, families=None):
    font = QFont()
    font.setFamilies(families or DEFAULT_FONT_FAMILIES)
    font.setPointSize(size)
    font.setBold(bold)
    return font


def css_color(spec, alpha=None, mul=1.0):
    c = color(spec)
    a = c.alpha() if alpha is None else int(alpha)
    a = int(max(0, min(255, round(a * mul))))
    return f"#{a:02x}{c.red():02x}{c.green():02x}{c.blue():02x}"


def normalize_hotkey(text):
    """Converte a combinacao do Qt ('Ctrl+Alt+M') para o formato do keyboard."""
    raw = str(text or "").strip()
    if not raw:
        return "", "empty hotkey"
    parts = [part.strip() for part in raw.split("+") if part.strip()]
    if not parts:
        return "", "empty hotkey"
    key = parts[-1].lower()
    modifiers = []
    for part in parts[:-1]:
        token = VALID_HOTKEY_TOKENS.get(part.lower())
        if token is None:
            return "", f"invalid modifier: {part}"
        if token not in modifiers:
            modifiers.append(token)
    if key in VALID_HOTKEY_TOKENS:
        return "", "missing key"
    key = HOTKEY_KEY_ALIASES.get(key, key)
    tokens = modifiers + [key]
    return "+".join(tokens), ""


def display_hotkey(combo):
    text = str(combo or "").strip()
    if not text:
        return ""
    seq = QKeySequence.fromString(text, QKeySequence.PortableText)
    if not seq.isEmpty():
        return seq.toString(QKeySequence.NativeText)
    return text.upper()


class SoundPop(QWidget):
    def __init__(self, config=None, controller=None):
        self.config = config or Config()
        flags = Qt.Popup | Qt.FramelessWindowHint
        if self.config.get("always_on_top", True):
            flags |= Qt.WindowStaysOnTopHint
        super().__init__(None, flags)
        self.controller = controller
        self.version = APP_VERSION
        self.tr = make_tr(
            resolve_language(self.config.get("language", "auto"))
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.ArrowCursor)
        self.setWindowTitle("SoundPop")

        self.theme = THEMES["wii"]
        self._theme_key = "wii"

        self.entries = []
        self.all_entries = []
        self.hover_index = -1
        self.drag_index = -1
        self.drag_mode = "vertical"
        self.dragged = False
        self.drag_start_x = 0.0
        self.drag_start_y = 0.0
        self.drag_start_volume = 1.0

        self.solo_process = None
        self._solo_backup = {}

        self.master_volume = 1.0
        self.master_muted = False
        self.master_hover = False
        self.master_drag = False
        self.master_dragged = False
        self.master_drag_start_y = 0.0
        self.master_drag_start_volume = 1.0
        self._master_hover_anim = 0.0

        self.center = QPointF(0, 0)
        self.show_settings = False
        self._control_rects = {}
        self._hover_control = None
        self._devices = []
        self._devices_signature = None
        self._slow_tick = 0

        self._window_drag = False
        self._window_drag_moved = False
        self._window_drag_start_global = None
        self._window_drag_start_pos = None

        self._anim_time = 0.0
        self._hover_anim = {}
        self._open_anim = 1.0
        self._intro_anim = 1.0
        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._tick)

        self._live_timer = QTimer(self)
        self._live_timer.setInterval(2000)
        self._live_timer.timeout.connect(self._on_live_tick)

        screen = QGuiApplication.primaryScreen()
        self._screen_geo = (
            screen.availableGeometry()
            if screen is not None
            else QRect(0, 0, 1920, 1080)
        )

        self._apply_theme()
        self.overlay = SettingsOverlay(self)
        self.overlay.hide()
        self.refresh_devices()
        self.refresh_master_state()
        self.set_opacity(self.config.get("opacity", 1.0), save=False)

    # ------------------------------------------------------------ config
    def _apply_theme(self):
        key = self.config.get("theme", "wii")
        if key not in THEMES:
            key = "wii"
        self._theme_key = key
        self.theme = THEMES[key]
        overlay = getattr(self, "overlay", None)
        if overlay is not None:
            overlay.apply_theme()

    def _font(self, size, bold=False):
        return ui_font(
            size,
            bold=bold,
            families=self.theme.get("font_families", DEFAULT_FONT_FAMILIES),
        )

    def _wave_color(self):
        return color(self.theme.get("wave", self.theme["ring_hover"]))

    # ------------------------------------------------------------ lifecycle
    def open_on_screen(self, screen):
        geometry = screen.availableGeometry()
        self._screen_geo = geometry
        self.show_settings = False
        self.overlay.hide()
        self._control_rects = {}
        self._hover_control = None
        self._window_drag = False
        self._open_anim = 0.0
        self._intro_anim = (
            1.0 if self.config.get("reduce_motion", False) else 0.0
        )
        self._hover_anim = {}
        self.hover_index = -1
        self.drag_index = -1
        self.master_hover = False
        self.master_drag = False
        self.master_dragged = False
        self._master_hover_anim = 0.0
        self.refresh_entries(force=True)
        self.refresh_devices()
        self.refresh_master_state()
        self._apply_theme()
        self._resize_and_position()
        self.setCursor(Qt.ArrowCursor)
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus()
        if self.controller is not None:
            self.controller.refresh_tray_menu()
        self._timer.start()
        self._live_timer.start()

    @staticmethod
    def _ease_out_cubic(value):
        value = max(0.0, min(1.0, float(value)))
        return 1.0 - (1.0 - value) ** 3

    @staticmethod
    def _ease_out_back(value, overshoot=1.70158):
        """Curva com leve overshoot, como uma bolha que estoura ao aparecer."""
        value = max(0.0, min(1.0, float(value)))
        c3 = overshoot + 1.0
        return 1.0 + c3 * (value - 1.0) ** 3 + overshoot * (value - 1.0) ** 2

    def _tick(self):
        reduce_motion = bool(self.config.get("reduce_motion", False))
        if not reduce_motion:
            self._anim_time += 0.04
            if self._intro_anim < 1.0:
                self._intro_anim = min(1.0, self._intro_anim + 0.055)
        elif self._intro_anim < 1.0:
            self._intro_anim = 1.0
        self._open_anim = min(1.0, self._open_anim + 0.12)
        count = len(self.entries)
        if len(self._hover_anim) != count:
            self._hover_anim = {i: 0.0 for i in range(count)}
        animating = False
        for i in range(count):
            target = (
                1.0 if (i == self.hover_index or i == self.drag_index) else 0.0
            )
            current = self._hover_anim.get(i, 0.0)
            if reduce_motion:
                nxt = target
            else:
                nxt = current + (target - current) * 0.28
                if abs(nxt - target) < 0.01:
                    nxt = target
                else:
                    animating = True
            self._hover_anim[i] = nxt
        master_target = 1.0 if (self.master_hover or self.master_drag) else 0.0
        if reduce_motion:
            self._master_hover_anim = master_target
        else:
            current_master = self._master_hover_anim
            nxt_master = current_master + (master_target - current_master) * 0.25
            if abs(nxt_master - master_target) < 0.01:
                nxt_master = master_target
            else:
                animating = True
            self._master_hover_anim = nxt_master
        if self.show_settings:
            return
        active = (
            animating
            or self._open_anim < 1.0
            or self._intro_anim < 1.0
            or (self._theme_key == "matrix" and not reduce_motion)
        )
        audio_active = False
        for entry in self.entries:
            entry.update_level()
            if entry.level > 0.004 or entry.peak > 0.004:
                audio_active = True
        if audio_active:
            if reduce_motion:
                self._slow_tick += 1
                if self._slow_tick % 4 == 0:
                    active = True
            else:
                active = True
        if active:
            self.update()

    def showEvent(self, event):
        self._timer.start()
        self._live_timer.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self._timer.stop()
        self._live_timer.stop()
        super().hideEvent(event)

    def _on_live_tick(self):
        if (
            not self.isVisible()
            or self.show_settings
            or self._window_drag
            or self.drag_index >= 0
        ):
            return
        self.refresh_entries()
        self.refresh_master_state()
        before = self._devices_signature
        self.refresh_devices()
        if before != self._devices_signature and self.controller is not None:
            self.controller.refresh_tray_menu()
        self.update()

    # ------------------------------------------------------------ entries
    def _visible_entries(self, all_entries):
        favorites = set(self.config.get("favorites", []))
        hidden = set(self.config.get("hidden", []))
        visible = [
            entry
            for entry in all_entries
            if entry.process_name.lower() not in hidden
        ]
        visible.sort(
            key=lambda entry: (
                0 if entry.process_name.lower() in favorites else 1,
                entry.name.lower(),
            )
        )
        return visible

    def refresh_entries(self, force=False):
        if not force and (self.drag_index >= 0 or self._window_drag):
            return False
        try:
            all_entries = collect_entries()
        except Exception:
            return False
        old_hover = None
        if 0 <= self.hover_index < len(self.entries):
            old_hover = self.entries[self.hover_index].process_name.lower()
        visible = self._visible_entries(all_entries)
        old_order = [entry.process_name.lower() for entry in self.entries]
        new_order = [entry.process_name.lower() for entry in visible]
        changed = old_order != new_order
        self.all_entries = all_entries
        self.entries = visible
        if self.solo_process is not None:
            self._enforce_solo()
        if old_hover is not None:
            self.hover_index = next(
                (
                    index
                    for index, entry in enumerate(self.entries)
                    if entry.process_name.lower() == old_hover
                ),
                -1,
            )
        elif changed:
            self.hover_index = -1
        if changed:
            self._hover_anim = {i: 0.0 for i in range(len(self.entries))}
            self.drag_index = -1
        return True

    def _refresh_entries_and_update(self):
        self.refresh_entries(force=True)
        self.update()

    # ------------------------------------------------------------ solo/quick
    def _enforce_solo(self):
        if not self.solo_process:
            return
        for entry in self.entries:
            key = entry.process_name.lower()
            if key == self.solo_process:
                if entry.muted:
                    entry.set_muted(False)
            else:
                if key not in self._solo_backup:
                    self._solo_backup[key] = bool(entry.muted)
                if not entry.muted:
                    entry.set_muted(True)

    def toggle_solo(self, index):
        if not (0 <= index < len(self.entries)):
            return
        key = self.entries[index].process_name.lower()
        if self.solo_process == key:
            self.end_solo()
            return
        if self.solo_process is not None:
            self.end_solo()
        self._solo_backup = {
            entry.process_name.lower(): bool(entry.muted)
            for entry in self.entries
        }
        self.solo_process = key
        self._enforce_solo()
        self.update()

    def end_solo(self):
        if self.solo_process is None:
            return
        backup = self._solo_backup
        self.solo_process = None
        self._solo_backup = {}
        for entry in self.entries:
            key = entry.process_name.lower()
            if key in backup:
                if entry.muted != backup[key]:
                    entry.set_muted(backup[key])
            elif entry.muted:
                entry.set_muted(False)
        self.update()

    def mute_all_active(self):
        return bool(self.entries) and all(entry.muted for entry in self.entries)

    def toggle_mute_all(self):
        if not self.entries:
            return
        target = not self.mute_all_active()
        for entry in self.entries:
            entry.set_muted(target)
        self.update()

    def reset_all_volumes(self):
        for entry in self.entries:
            entry.set_volume(1.0)
        self.update()

    def reset_entry_volume(self, index):
        if 0 <= index < len(self.entries):
            self.entries[index].set_volume(1.0)
            self.update()

    # ------------------------------------------------------------ master
    def refresh_master_state(self):
        try:
            state = get_master_state()
        except Exception:
            state = None
        if state is not None:
            self.master_volume, self.master_muted = state
        return self.master_volume, self.master_muted

    def change_master_volume(self, value):
        try:
            value = max(0.0, min(1.0, float(value)))
        except (TypeError, ValueError):
            return False, "invalid volume"
        self.master_volume = value
        ok, error = apply_master_volume(value)
        if not ok:
            self.refresh_master_state()
        self.update()
        return ok, error

    def change_master_muted(self, muted):
        muted = bool(muted)
        self.master_muted = muted
        ok, error = apply_master_muted(muted)
        if not ok:
            self.refresh_master_state()
        self.update()
        return ok, error

    def toggle_master_mute(self):
        return self.change_master_muted(not self.master_muted)

    def _master_radius(self):
        positions = self._wheel_positions()
        if positions:
            cx, cy = self.center.x(), self.center.y()
            ring_radius = math.hypot(positions[0][0] - cx, positions[0][1] - cy)
            card_radius = positions[0][2]
            if card_radius >= 40.0:
                label_extent = 37.0
            elif card_radius >= 30.0:
                label_extent = 33.0
            else:
                label_extent = 32.0
            scale = min(self.width(), self.height()) / 440.0
            radius = (
                ring_radius
                - card_radius
                - label_extent
                - 4.0 * scale
            )
            return max(46.0 * scale, min(80.0, radius))
        return 78.0

    def master_at(self, pos):
        if self.show_settings:
            return False
        if self.config.get("layout", "wheel") != "wheel":
            return False
        if not self.entries:
            return False
        radius = self._master_radius() + 2.0
        return (
            math.hypot(pos.x() - self.center.x(), pos.y() - self.center.y())
            <= radius
        )

    # ------------------------------------------------------------ devices
    def refresh_devices(self):
        devices = list_output_devices()
        signature = tuple(
            (device.id, device.name, device.is_default) for device in devices
        )
        self._devices = devices
        self._devices_signature = signature
        return devices

    def default_output_name(self):
        for device in self._devices:
            if device.is_default:
                return device.short_name
        return self.tr("output_none")

    def set_output_device(self, device_id):
        ok, error = set_default_output(device_id)
        if ok:
            self.refresh_devices()
            self.refresh_master_state()
            if self.controller is not None:
                self.controller.refresh_tray_menu()
        return ok, error

    def cycle_output_device(self):
        devices = self.refresh_devices()
        if not devices:
            return False, "", "no devices"
        index = next(
            (i for i, device in enumerate(devices) if device.is_default), -1
        )
        target = devices[(index + 1) % len(devices)]
        ok, error = self.set_output_device(target.id)
        return ok, target.short_name, error

    # ------------------------------------------------------------ size/pos
    def _compute_size(self):
        layout = self.config.get("layout", "wheel")
        size_key = self.config.get("size", "medium")
        count = max(1, len(self.entries))
        geo = self._screen_geo
        max_w = max(300, int(geo.width() * 0.92))
        max_h = max(300, int(geo.height() * 0.90))

        if layout == "wheel":
            base = {"small": 360, "medium": 440, "large": 520}.get(
                size_key, 440
            )
            if count > 8:
                base = min(base + (count - 8) * 12, base + 96)
            side = min(base, max_w, max_h)
            return int(side), int(side)

        if layout == "grid":
            cols = 2 if count <= 4 else 3
            rows = math.ceil(count / cols)
            cell = {"small": 96, "medium": 116, "large": 136}.get(
                size_key, 116
            )
            gap = 10
            pad = 16
            top = 40
            width = pad * 2 + cols * cell + (cols - 1) * gap
            height = top + rows * cell + (rows - 1) * gap + pad
            if width > max_w:
                cell = max(70, int((max_w - pad * 2 - (cols - 1) * gap) / cols))
                width = pad * 2 + cols * cell + (cols - 1) * gap
                height = top + rows * cell + (rows - 1) * gap + pad
            if height > max_h:
                cell = max(
                    64,
                    int((max_h - top - pad - (rows - 1) * gap) / rows),
                )
                width = pad * 2 + cols * cell + (cols - 1) * gap
                height = top + rows * cell + (rows - 1) * gap + pad
            return int(width), int(height)

        width = {"small": 340, "medium": 400, "large": 460}.get(
            size_key, 400
        )
        width = min(width, max_w)
        row_h = {"small": 44, "medium": 52, "large": 60}.get(size_key, 52)
        top = 40
        bottom = 10
        height = top + count * row_h + bottom
        if height > max_h:
            row_h = max(30, int((max_h - top - bottom) / count))
            height = top + count * row_h + bottom
        return int(width), int(height)

    def _position_for_size(self, w, h):
        geo = self._screen_geo
        position = self.config.get("position", "center")
        x = geo.left() + (geo.width() - w) // 2
        y = geo.top() + (geo.height() - h) // 2
        margin = int(CORNER_MARGIN)
        if position == "top-left":
            x, y = geo.left() + margin, geo.top() + margin
        elif position == "top-right":
            x = geo.right() - w + 1 - margin
            y = geo.top() + margin
        elif position == "bottom-left":
            x = geo.left() + margin
            y = geo.bottom() - h + 1 - margin
        elif position == "bottom-right":
            x = geo.right() - w + 1 - margin
            y = geo.bottom() - h + 1 - margin
        elif position == "custom":
            cx = self.config.get("x")
            cy = self.config.get("y")
            if isinstance(cx, int) and isinstance(cy, int):
                x, y = cx, cy
        x = max(geo.left(), min(x, geo.right() - w + 1))
        y = max(geo.top(), min(y, geo.bottom() - h + 1))
        return int(x), int(y)

    def _sync_overlay_geometry(self):
        overlay = getattr(self, "overlay", None)
        if overlay is None:
            return
        margin = 10
        overlay.setGeometry(
            margin,
            margin,
            max(100, self.width() - margin * 2),
            max(100, self.height() - margin * 2),
        )

    def _resize_and_position(self, force_size=None):
        if force_size is not None:
            w, h = force_size
        else:
            w, h = self._compute_size()
        if self.show_settings:
            w = max(w, min(SETTINGS_MIN_W, self._screen_geo.width()))
            h = max(h, min(SETTINGS_MIN_H, self._screen_geo.height()))
        w = min(w, self._screen_geo.width())
        h = min(h, self._screen_geo.height())
        x, y = self._position_for_size(w, h)
        self.setFixedSize(int(w), int(h))
        self.move(int(x), int(y))
        self.center = QPointF(w / 2.0, h / 2.0)
        self._sync_overlay_geometry()

    def _set_show_settings(self, value, tab_index=None):
        value = bool(value)
        if value == self.show_settings:
            if value and tab_index is not None:
                self.overlay.rebuild(tab_index=tab_index)
                self.overlay.show()
                self.overlay.raise_()
            return
        if value:
            w = min(max(self.width(), SETTINGS_MIN_W), self._screen_geo.width())
            h = min(max(self.height(), SETTINGS_MIN_H), self._screen_geo.height())
            self.show_settings = True
            self._intro_anim = 1.0
            self.hover_index = -1
            self.drag_index = -1
            self._window_drag = False
            self._hover_control = None
            self._control_rects = {}
            self._resize_and_position(force_size=(w, h))
            self.overlay.rebuild(
                tab_index=0 if tab_index is None else int(tab_index)
            )
            self.overlay.show()
            self.overlay.raise_()
        else:
            self.show_settings = False
            self._hover_control = None
            self.overlay.hide()
            self.refresh_entries(force=True)
            self.refresh_devices()
            self._resize_and_position()
            self._hover_anim = {}
            self.setCursor(Qt.ArrowCursor)
        self.update()

    def open_settings_tab(self, tab=0):
        self._set_show_settings(True, tab_index=tab)

    def close_overlay(self):
        self._set_show_settings(False)

    # ------------------------------------------------------------ settings API
    def change_theme(self, key):
        if key not in THEMES:
            return
        self.config.set("theme", key)
        self._apply_theme()
        self.config.save()
        self.update()

    def change_layout(self, key):
        if key not in ("wheel", "grid", "list"):
            return
        self.config.set("layout", key)
        self.config.save()
        self._resize_and_position()
        self.update()

    def change_size(self, key):
        if key not in ("small", "medium", "large"):
            return
        self.config.set("size", key)
        self.config.save()
        self._resize_and_position()
        self.update()

    def change_position(self, key):
        if key not in (
            "center",
            "top-left",
            "top-right",
            "bottom-left",
            "bottom-right",
            "custom",
        ):
            return
        self.config.set("position", key)
        if key != "custom":
            self.config.set("x", None)
            self.config.set("y", None)
        self.config.save()
        x, y = self._position_for_size(self.width(), self.height())
        self.move(int(x), int(y))
        self.update()

    def set_opacity(self, value, save=True):
        try:
            value = float(value)
        except (TypeError, ValueError):
            value = 1.0
        value = max(0.55, min(1.0, value))
        self.config.set("opacity", value)
        self.setWindowOpacity(value)
        if save:
            self.config.save()

    def set_reduce_motion(self, enabled):
        enabled = bool(enabled)
        self.config.set("reduce_motion", enabled)
        self.config.save()
        if enabled:
            self._anim_time = 0.0
            self._hover_anim = {
                i: (1.0 if i in (self.hover_index, self.drag_index) else 0.0)
                for i in range(len(self.entries))
            }
        self.update()

    def set_always_on_top(self, enabled):
        enabled = bool(enabled)
        self.config.set("always_on_top", enabled)
        self.config.save()
        was_visible = self.isVisible()
        pos = self.pos()
        if was_visible:
            self.hide()
        self.setWindowFlag(Qt.WindowStaysOnTopHint, enabled)
        if was_visible:
            self.show()
            self.move(pos)
            self.raise_()
            self.activateWindow()

    def set_start_minimized(self, enabled):
        self.config.set("start_minimized", bool(enabled))
        self.config.save()

    def set_auto_update(self, enabled):
        enabled = bool(enabled)
        self.config.set("auto_update", enabled)
        self.config.save()
        if enabled and self.controller is not None:
            self.controller.try_auto_update()

    def set_language(self, value):
        if value not in ("auto", "pt", "en"):
            return
        self.config.set("language", value)
        self.config.save()
        self.tr = make_tr(resolve_language(value))
        if self.controller is not None:
            self.controller.refresh_tray_menu()
        self.update()

    def set_hotkey(self, text, kind="toggle"):
        key = "hotkey" if kind == "toggle" else "hotkey_output"
        combo, error = normalize_hotkey(text)
        if not combo:
            return False, error or "empty hotkey"
        old = self.config.get(key) or ""
        if self.controller is None:
            self.config.set(key, combo)
            self.config.save()
            return True, ""
        ok, error = self.controller.install_hotkey(kind, combo)
        if not ok:
            if old:
                self.controller.install_hotkey(kind, old)
            return False, error
        self.config.set(key, combo)
        self.config.save()
        self.controller.refresh_tray_menu()
        return True, ""

    def set_autostart(self, enabled):
        ok, error = autostart_set_enabled(bool(enabled))
        if ok:
            self.config.set("autostart", bool(enabled))
            self.config.save()
        return ok, error

    def toggle_favorite(self, process_name):
        key = str(process_name).lower()
        favorites = list(self.config.get("favorites", []))
        if key in favorites:
            favorites.remove(key)
        else:
            favorites.append(key)
            hidden = [
                item
                for item in self.config.get("hidden", [])
                if item != key
            ]
            if len(hidden) != len(self.config.get("hidden", [])):
                self.config.set("hidden", hidden)
        self.config.set("favorites", favorites)
        self.config.save()
        self.refresh_entries(force=True)

    def toggle_hidden(self, process_name):
        key = str(process_name).lower()
        hidden = list(self.config.get("hidden", []))
        if key in hidden:
            hidden.remove(key)
        else:
            hidden.append(key)
            favorites = [
                item
                for item in self.config.get("favorites", [])
                if item != key
            ]
            self.config.set("favorites", favorites)
        self.config.set("hidden", hidden)
        self.config.save()
        self.refresh_entries(force=True)

    def show_all_apps(self):
        self.config.set("hidden", [])
        self.config.save()
        self.refresh_entries(force=True)

    def save_profile(self, slot, name):
        profiles = dict(self.config.get("profiles", {}) or {})
        volumes = {}
        muted = {}
        source = self.all_entries or self.entries
        for entry in source:
            key = entry.process_name.lower()
            volumes[key] = round(float(entry.volume), 4)
            muted[key] = bool(entry.muted)
        profiles[str(slot)] = {
            "name": str(name or "").strip() or f"Perfil {slot}",
            "volumes": volumes,
            "muted": muted,
            "device": current_default_output_id(),
        }
        self.config.set("profiles", profiles)
        self.config.save()

    def apply_profile(self, slot):
        profiles = self.config.get("profiles", {}) or {}
        profile = profiles.get(str(slot))
        if not isinstance(profile, dict):
            return False, 0
        volumes = profile.get("volumes") or {}
        muted = profile.get("muted") or {}
        count = 0
        source = self.all_entries or self.entries
        for entry in source:
            key = entry.process_name.lower()
            if key in volumes:
                try:
                    volume = float(volumes[key])
                except (TypeError, ValueError):
                    volume = entry.volume
                entry.apply_state(volume, bool(muted.get(key, False)))
                count += 1
            elif key in muted:
                entry.set_muted(bool(muted[key]))
                count += 1
        device = profile.get("device")
        if isinstance(device, str) and device:
            ok, _error = set_default_output(device)
            if ok:
                self.refresh_devices()
                self.refresh_master_state()
                if self.controller is not None:
                    self.controller.refresh_tray_menu()
        self.update()
        return True, count

    # ------------------------------------------------------------ overlay style
    def overlay_stylesheet(self):
        theme = self.theme
        families = theme.get("font_families") or DEFAULT_FONT_FAMILIES
        font_family = families[0]
        if self._theme_key != "matrix":
            font_family = DEFAULT_FONT_FAMILIES[0]
        values = {
            "@text@": css_color(theme["text"]),
            "@text_dark@": css_color(theme["text_dark"]),
            "@text_soft@": css_color(theme["text_soft"]),
            "@accent@": css_color(theme["ring_hover"]),
            "@active_bg@": css_color(theme["option_active_bg"]),
            "@active_fg@": css_color(theme["option_active_fg"]),
            "@option_bg@": css_color(theme["option_bg"]),
            "@option_fg@": css_color(theme["option_fg"]),
            "@control_hover@": css_color(theme["control_hover"]),
            "@panel_border@": css_color(theme["panel_border"]),
            "@card_outline@": css_color(theme["card_outline"]),
            "@card_bg@": css_color(theme["card"][0], 205),
            "@bar_track@": css_color(theme["bar_track"]),
            "@muted@": css_color(theme["muted"]),
            "@window_border@": css_color(theme["window_border"]),
            "@font@": f'"{font_family}"',
        }
        qss = """
QWidget#SoundPopOverlay {
    background: transparent;
    color: @text@;
    font-family: @font@;
}
QWidget#SoundPopPage, QWidget#SoundPopViewport { background: transparent; }
QLabel { background: transparent; color: @text@; }
QLabel[role="title"] { color: @text_dark@; font-size: 19px; font-weight: 700; }
QLabel[role="hint"] { color: @text_soft@; font-size: 11px; font-weight: 500; }
QLabel[role="section"] { color: @text_dark@; font-size: 13px; font-weight: 700; padding-top: 2px; }
QLabel[role="value"] { color: @text_soft@; font-size: 11px; font-weight: 700; }
QLabel[role="metric"] { color: @text_dark@; font-size: 20px; font-weight: 700; }
QLabel[role="metric"][muted="true"] { color: @muted@; }
QLabel[role="normal"] { color: @text@; font-size: 12px; font-weight: 600; }
QPushButton {
    background-color: @option_bg@;
    color: @option_fg@;
    border: 1px solid @card_outline@;
    border-radius: 10px;
    padding: 6px 10px;
    font-size: 12px;
    font-weight: 600;
    min-height: 16px;
}
QPushButton:hover { background-color: @control_hover@; border-color: @accent@; }
QPushButton:pressed { background-color: @panel_border@; }
QPushButton:checked {
    background-color: @active_bg@;
    color: @active_fg@;
    border-color: @active_bg@;
    font-weight: 700;
}
QPushButton:disabled {
    color: @muted@;
    border-color: @panel_border@;
    background-color: @option_bg@;
}
QPushButton[small="true"] {
    padding: 3px 8px;
    font-size: 11px;
    border-radius: 8px;
    min-height: 12px;
}
QPushButton#SoundPopClose {
    background-color: transparent;
    border: 1px solid @card_outline@;
    border-radius: 13px;
    padding: 0px;
    font-size: 13px;
    min-height: 0px;
}
QPushButton#SoundPopClose:hover { background-color: @control_hover@; color: @muted@; }
QTabWidget#SoundPopTabs::pane { border: none; background: transparent; top: 0px; }
QTabWidget#SoundPopTabs QTabBar { background: transparent; }
QTabWidget#SoundPopTabs QTabBar::tab {
    background-color: @option_bg@;
    color: @option_fg@;
    border: 1px solid @card_outline@;
    border-radius: 9px;
    padding: 6px 9px;
    margin-right: 4px;
    margin-bottom: 6px;
    font-size: 11px;
    font-weight: 600;
    min-width: 50px;
}
QTabWidget#SoundPopTabs QTabBar::tab:hover { background-color: @control_hover@; }
QTabWidget#SoundPopTabs QTabBar::tab:selected {
    background-color: @active_bg@;
    color: @active_fg@;
    border-color: @active_bg@;
    font-weight: 700;
}
QScrollArea#SoundPopScroll { background: transparent; border: none; }
QScrollArea#SoundPopScroll > QWidget > QWidget { background: transparent; }
QFrame#SoundPopCard {
    background-color: @card_bg@;
    border: 1px solid @card_outline@;
    border-radius: 12px;
}
QLineEdit, QKeySequenceEdit {
    background-color: @option_bg@;
    color: @text_dark@;
    border: 1px solid @panel_border@;
    border-radius: 8px;
    padding: 5px 8px;
    selection-background-color: @accent@;
    selection-color: @active_fg@;
    font-size: 12px;
}
QLineEdit:focus, QKeySequenceEdit:focus { border: 1px solid @accent@; }
QCheckBox {
    color: @text@;
    font-size: 12px;
    font-weight: 600;
    spacing: 8px;
    background: transparent;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 5px;
    border: 1px solid @panel_border@;
    background-color: @option_bg@;
}
QCheckBox::indicator:hover { border-color: @accent@; }
QCheckBox::indicator:checked {
    background-color: @active_bg@;
    border: 1px solid @active_bg@;
}
QSlider::groove:horizontal { height: 6px; background: @bar_track@; border-radius: 3px; }
QSlider::sub-page:horizontal { background: @accent@; border-radius: 3px; }
QSlider::handle:horizontal {
    width: 16px;
    margin: -5px 0;
    border-radius: 8px;
    background: @active_bg@;
    border: 1px solid @window_border@;
}
QToolButton {
    background: transparent;
    border: none;
    color: @text_soft@;
    font-size: 16px;
    padding: 1px;
}
QToolButton:hover { color: @accent@; }
QToolButton[favorite="true"] { color: @accent@; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 2px 0; }
QScrollBar::handle:vertical {
    background: @panel_border@;
    border-radius: 4px;
    min-height: 26px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
"""
        for key, value in values.items():
            qss = qss.replace(key, value)
        return qss

    # ------------------------------------------------------------ layout
    def _wheel_positions(self):
        count = len(self.entries)
        if count == 0:
            return []
        short_side = min(self.width(), self.height())
        scale = short_side / 440.0
        ring_radius = 140.0 * scale
        max_card = (2.0 * math.pi * ring_radius / count) * 0.34
        card_radius = max(20.0 * scale, min(36.0 * scale, max_card))
        positions = []
        for index in range(count):
            angle = math.radians(index * 360.0 / count)
            x = self.center.x() + math.sin(angle) * ring_radius
            y = self.center.y() - math.cos(angle) * ring_radius
            positions.append((x, y, card_radius))
        return positions

    def _disc_radius(self):
        positions = self._wheel_positions()
        if not positions:
            return 0.0
        x, y, radius = positions[0]
        ring_radius = math.hypot(x - self.center.x(), y - self.center.y())
        return ring_radius + radius + 18.0

    def _grid_layout(self):
        count = len(self.entries)
        if count == 0:
            return []
        cols = 2 if count <= 4 else 3
        rows = math.ceil(count / cols)
        top = 40.0
        pad = 16.0
        gap = 10.0
        cell_w = (self.width() - pad * 2 - (cols - 1) * gap) / cols
        cell_h = (self.height() - top - pad - (rows - 1) * gap) / rows
        items = []
        for index in range(count):
            row = index // cols
            col = index % cols
            items_in_row = min(cols, count - row * cols)
            row_width = items_in_row * cell_w + (items_in_row - 1) * gap
            start_x = (self.width() - row_width) / 2.0
            x = start_x + col * (cell_w + gap)
            y = top + row * (cell_h + gap)
            card_radius = max(22.0, cell_h * 0.26)
            cx = x + cell_w / 2.0
            cy = y + cell_h * 0.36
            items.append((cx, cy, card_radius))
        return items

    def _list_layout(self):
        count = len(self.entries)
        if count == 0:
            return []
        top = 40.0
        bottom = 10.0
        pad = 12.0
        available = self.height() - top - bottom
        row_h = available / count
        items = []
        for index in range(count):
            y = top + index * row_h
            rect = QRectF(
                pad,
                y + 2.0,
                self.width() - pad * 2.0,
                row_h - 4.0,
            )
            icon_size = max(18.0, min(34.0, rect.height() - 12.0))
            icon_rect = QRectF(
                rect.left() + 10.0,
                rect.center().y() - icon_size / 2.0,
                icon_size,
                icon_size,
            )
            name_x = icon_rect.right() + 10.0
            percent_w = 46.0
            name_w = min(120.0, max(70.0, rect.width() * 0.28))
            name_rect = QRectF(
                name_x,
                rect.center().y() - 10.0,
                name_w,
                20.0,
            )
            bar_x = name_x + name_w + 8.0
            eq_rect = QRectF(
                rect.right() - 10.0 - percent_w - 24.0,
                rect.center().y() - 9.0,
                16.0,
                18.0,
            )
            bar_w = eq_rect.left() - 8.0 - bar_x
            bar_h = max(6.0, min(10.0, rect.height() * 0.18))
            bar_rect = QRectF(
                bar_x,
                rect.center().y() - bar_h / 2.0,
                max(40.0, bar_w),
                bar_h,
            )
            percent_rect = QRectF(
                rect.right() - 10.0 - percent_w,
                rect.center().y() - 10.0,
                percent_w,
                20.0,
            )
            items.append(
                {
                    "rect": rect,
                    "icon_rect": icon_rect,
                    "name_rect": name_rect,
                    "bar_rect": bar_rect,
                    "eq_rect": eq_rect,
                    "percent_rect": percent_rect,
                }
            )
        return items

    def item_at(self, pos):
        if self.show_settings:
            return -1
        layout = self.config.get("layout", "wheel")
        if layout == "wheel":
            for index, (x, y, radius) in enumerate(self._wheel_positions()):
                if math.hypot(pos.x() - x, pos.y() - y) <= radius * 1.22:
                    return index
        elif layout == "grid":
            for index, (x, y, radius) in enumerate(self._grid_layout()):
                if math.hypot(pos.x() - x, pos.y() - y) <= radius * 1.25:
                    return index
        else:
            for index, item in enumerate(self._list_layout()):
                if item["rect"].contains(pos):
                    return index
        return -1

    # ------------------------------------------------------------ helpers
    def _control_at(self, pos):
        for key, rect in self._control_rects.items():
            if rect.contains(pos):
                return key
        return None

    def _set_volume_from_slider(self, index, x):
        items = self._list_layout()
        if not (0 <= index < len(items)):
            return
        bar = items[index]["bar_rect"]
        if bar.width() <= 0:
            return
        value = (x - bar.left()) / bar.width()
        self.entries[index].set_volume(value)

    # ------------------------------------------------------------ paint helpers
    def _shadow_color(self, alpha):
        result = color(self.theme["shadow"])
        result.setAlpha(max(0, min(255, int(alpha))))
        return result

    def _paint_window_background(self, painter):
        outer = QRectF(self.rect()).adjusted(9.0, 9.0, -9.0, -9.0)
        painter.setPen(Qt.NoPen)
        painter.setBrush(self._shadow_color(5))
        for i in range(8, 0, -1):
            painter.drawRoundedRect(
                outer.adjusted(-i, -i + 4, i, i + 4),
                24.0 + i,
                24.0 + i,
            )

        path = QPainterPath()
        path.addRoundedRect(outer, 24.0, 24.0)
        bg = self.theme["bg"]
        gradient = QLinearGradient(0, outer.top(), 0, outer.bottom())
        gradient.setColorAt(0.0, color(bg[0]))
        gradient.setColorAt(0.45, color(bg[1]))
        gradient.setColorAt(1.0, color(bg[2]))

        painter.save()
        painter.setClipPath(path)
        painter.fillPath(path, QBrush(gradient))

        if self._theme_key == "matrix":
            self._paint_matrix_rain(painter)
        else:
            self._paint_ambient(painter)

        painter.restore()

        border = color(self.theme["window_border"])
        glow = QColor(border)
        glow.setAlpha(max(0, border.alpha() // 3))
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(glow, 5.0))
        painter.drawPath(path)
        painter.setPen(QPen(border, 2.0))
        painter.drawPath(path)

    def _paint_ambient(self, painter):
        w, h = self.width(), self.height()
        t = 0.0 if self.config.get("reduce_motion", False) else self._anim_time

        glow = QRadialGradient(
            w * (0.5 + 0.16 * math.sin(t * 0.35)),
            h * (0.42 + 0.10 * math.cos(t * 0.27)),
            w * 0.55,
        )
        glow.setColorAt(0.0, QColor(255, 255, 255, 32))
        glow.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(glow)
        painter.drawRect(self.rect())

        painter.setBrush(color(self.theme["bubble"]))
        diameter = min(w, h) * 0.18
        painter.drawEllipse(
            QPointF(
                w * 0.18 + math.sin(t * 0.5) * 10.0,
                h * 0.16 + math.cos(t * 0.42) * 8.0,
            ),
            diameter,
            diameter,
        )
        painter.drawEllipse(
            QPointF(
                w * 0.86 + math.cos(t * 0.38) * 8.0,
                h * 0.12 + math.sin(t * 0.55) * 6.0,
            ),
            diameter * 0.6,
            diameter * 0.6,
        )

        for wave_index, (y_fraction, hex_color, alpha) in enumerate(self.theme["waves"]):
            base_y = h * y_fraction
            amplitude = h * (0.040 + 0.015 * wave_index)
            shift = math.sin(t * 0.8 + wave_index * 1.4) * w * 0.03
            wave = QPainterPath()
            wave.moveTo(-w * 0.1, base_y)
            wave.cubicTo(
                w * 0.15 + shift,
                base_y - amplitude,
                w * 0.35 + shift,
                base_y + amplitude,
                w * 0.55,
                base_y + math.sin(t * 0.6 + wave_index) * amplitude * 0.5,
            )
            wave.cubicTo(
                w * 0.75 - shift,
                base_y - amplitude,
                w * 0.92 - shift,
                base_y + amplitude,
                w * 1.1,
                base_y,
            )
            wave.lineTo(w * 1.1, h * 1.05)
            wave.lineTo(-w * 0.1, h * 1.05)
            wave.closeSubpath()
            wave_color = QColor(hex_color)
            wave_color.setAlpha(int(alpha))
            painter.setBrush(wave_color)
            painter.drawPath(wave)

    @staticmethod
    def _rand(n):
        value = math.sin(n * 12.9898 + 78.233) * 43758.5453
        return value - math.floor(value)

    def _paint_matrix_rain(self, painter):
        w, h = self.width(), self.height()
        t = 0.0 if self.config.get("reduce_motion", False) else self._anim_time
        col_w = 20.0
        columns = int(w / col_w) + 1
        rain = color(self.theme.get("wave", "#00ff41"))
        painter.setFont(
            ui_font(7, bold=True, families=["Consolas", "Courier New", "Segoe UI"])
        )
        for col in range(columns):
            if self._rand(col * 3.17 + 1.0) < 0.22:
                continue
            x = col * col_w + 4.0
            speed = 55.0 + self._rand(col + 40.0) * 90.0
            offset = self._rand(col + 80.0) * (h + 160.0)
            head = ((t * speed + offset) % (h + 160.0)) - 80.0
            trail = 5 + int(self._rand(col + 120.0) * 5)
            for k in range(trail):
                y = head - k * 13.0
                if y < -10 or y > h + 10:
                    continue
                fade = 1.0 - k / float(trail)
                glyph = (
                    "1"
                    if self._rand(col * 13.7 + k * 7.1 + int(t * 6 + col) * 0.37)
                    > 0.5
                    else "0"
                )
                c = QColor(rain)
                c.setAlpha(int(200 * fade * fade))
                painter.setPen(c)
                painter.drawText(QPointF(x, y), glyph)
            if -10 <= head <= h + 10:
                c = QColor("#d8ffe0")
                c.setAlpha(230)
                painter.setPen(c)
                painter.drawText(
                    QPointF(x, head),
                    "1" if self._rand(col + int(t * 5)) > 0.5 else "0",
                )

        scan = QColor(0, 0, 0, 26)
        painter.setPen(QPen(scan, 1.0))
        for y in range(0, int(h), 4):
            painter.drawLine(0, y, int(w), y)

    def _paint_soft_shadow(
        self, painter, x, y, radius, offset=4.0, alpha=50, spread=1.18
    ):
        gradient = QRadialGradient(x, y + offset, radius * spread)
        gradient.setColorAt(0.70, self._shadow_color(alpha))
        gradient.setColorAt(1.0, self._shadow_color(0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(gradient)
        painter.drawEllipse(
            QPointF(x, y + offset), radius * spread, radius * spread
        )

    def _paint_card_glow(self, painter, x, y, radius, level):
        if level <= 0.004:
            return
        wave = self._wave_color()
        extent = radius * (1.45 + 0.15 * level)
        gradient = QRadialGradient(x, y, extent)
        inner = QColor(wave)
        inner.setAlpha(int(105 * level))
        outer = QColor(wave)
        outer.setAlpha(0)
        gradient.setColorAt(0.62, inner)
        gradient.setColorAt(1.0, outer)
        painter.setPen(Qt.NoPen)
        painter.setBrush(gradient)
        painter.drawEllipse(QPointF(x, y), extent, extent)

    def _paint_sound_wave(self, painter, x, y, radius, entry, index):
        level = entry.level
        if level <= 0.006:
            return
        wave = self._wave_color()
        t = self._anim_time
        base = radius + 7.0

        for k in range(3):
            phase = (t * 1.25 + k / 3.0 + index * 0.11) % 1.0
            ring_r = base + 3.0 + phase * (12.0 + 14.0 * level)
            c = QColor(wave)
            c.setAlpha(int(max(0.0, (1.0 - phase) * 165.0 * level)))
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(c, 2.0, Qt.SolidLine, Qt.RoundCap))
            painter.drawEllipse(QPointF(x, y), ring_r, ring_r)

        bars = 20
        start = base + 4.0
        spin = t * 0.35
        painter.setPen(QPen(wave, 2.2, Qt.SolidLine, Qt.RoundCap))
        for i in range(bars):
            angle = (i * 2.0 * math.pi / bars) + spin
            pulse = 0.35 + 0.65 * abs(
                math.sin(i * 1.83 + t * (7.0 + 2.0 * level) + index * 0.9)
            )
            length = 2.0 + 13.0 * level * pulse
            ux = math.cos(angle)
            uy = math.sin(angle)
            painter.drawLine(
                QPointF(x + ux * start, y + uy * start),
                QPointF(x + ux * (start + length), y + uy * (start + length)),
            )

    def _paint_card(self, painter, index, x, y, radius, label_width=None):
        entry = self.entries[index]
        anim = self._hover_anim.get(index, 0.0)
        hovered = anim > 0.02
        intro = self._intro_anim
        painter.save()
        if intro < 1.0:
            delay = min(0.34, index * min(0.05, 0.34 / max(1, len(self.entries))))
            local = max(0.0, min(1.0, (intro - delay) / 0.60))
            pop = self._ease_out_back(local)
            scale = max(0.001, pop)
            rise = 12.0 * (1.0 - self._ease_out_cubic(local))
            painter.setOpacity(painter.opacity() * min(1.0, local * 2.5))
            painter.translate(x, y + rise)
            painter.scale(scale, scale)
            painter.translate(-x, -y)
        draw_radius = radius * (1.0 + 0.07 * anim)
        cy = y - 3.5 * anim

        self._paint_soft_shadow(
            painter,
            x,
            cy,
            draw_radius,
            offset=4.0 + 3.0 * anim,
            alpha=45 + 35 * anim,
            spread=1.16 + 0.04 * anim,
        )
        self._paint_card_glow(painter, x, cy, draw_radius, entry.level)
        self._paint_sound_wave(painter, x, cy, draw_radius, entry, index)

        card = self.theme["card"]
        card_gradient = QLinearGradient(x, cy - draw_radius, x, cy + draw_radius)
        card_gradient.setColorAt(0.0, color(card[0]))
        card_gradient.setColorAt(0.55, color(card[1]))
        card_gradient.setColorAt(1.0, color(card[2]))
        painter.setPen(QPen(color(self.theme["card_border"]), 1.5 + anim))
        painter.setBrush(card_gradient)
        painter.drawEllipse(QPointF(x, cy), draw_radius, draw_radius)

        gloss = QRadialGradient(
            x - draw_radius * 0.32,
            cy - draw_radius * 0.42,
            draw_radius * 0.95,
        )
        gloss.setColorAt(0.0, QColor(255, 255, 255, int(75 + 35 * anim)))
        gloss.setColorAt(0.55, QColor(255, 255, 255, 14))
        gloss.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(gloss)
        painter.drawEllipse(QPointF(x, cy), draw_radius, draw_radius)

        painter.setBrush(Qt.NoBrush)
        outline = color(self.theme["card_outline"])
        outline.setAlpha(min(255, int(outline.alpha() * (0.8 + 0.25 * anim))))
        painter.setPen(QPen(outline, 1.5 + 0.6 * anim))
        painter.drawEllipse(QPointF(x, cy), draw_radius, draw_radius)

        ring_radius = draw_radius + 7.0 + 1.2 * anim
        ring_rect = QRectF(
            x - ring_radius,
            cy - ring_radius,
            ring_radius * 2.0,
            ring_radius * 2.0,
        )
        ring_w = 5.0 + 1.0 * anim
        painter.setPen(
            QPen(
                color(self.theme["ring_track"]),
                ring_w,
                Qt.SolidLine,
                Qt.RoundCap,
            )
        )
        painter.drawArc(ring_rect, 0, 360 * 16)

        level = 0.0 if entry.muted else entry.volume
        if level > 0.004:
            fill = color(
                self.theme["ring_hover"] if hovered else self.theme["ring_fill"]
            )
            halo = QColor(fill)
            halo.setAlpha(60)
            if entry.level > 0.01 or hovered:
                painter.setPen(
                    QPen(halo, ring_w + 5.0, Qt.SolidLine, Qt.RoundCap)
                )
                painter.drawArc(ring_rect, 90 * 16, int(-360 * 16 * level))
            painter.setPen(QPen(fill, ring_w, Qt.SolidLine, Qt.RoundCap))
            painter.drawArc(ring_rect, 90 * 16, int(-360 * 16 * level))

        icon_size = draw_radius * (1.0 + 0.04 * anim)
        if not entry.icon.isNull():
            entry.icon.paint(
                painter,
                QRect(
                    int(x - icon_size / 2.0),
                    int(cy - icon_size / 2.0),
                    int(icon_size),
                    int(icon_size),
                ),
            )

        if radius >= 40.0:
            label_size, status_size = 8, 7
            name_gap, status_gap = 6.0, 23.0
        elif radius >= 30.0:
            label_size, status_size = 7, 6
            name_gap, status_gap = 4.0, 19.0
        else:
            label_size, status_size = 7, 6
            name_gap, status_gap = 4.0, 18.0

        if label_width is None:
            chord = radius * 3.2
            positions = self._wheel_positions()
            if len(positions) > 1:
                chord = math.hypot(
                    positions[1][0] - positions[0][0],
                    positions[1][1] - positions[0][1],
                )
            label_width = min(130.0, max(76.0, chord * 0.92))
        max_chars = max(7, min(14, int(radius / 3.3)))
        label = entry.name
        if len(label) > max_chars:
            label = label[: max_chars - 1] + "..."

        crowded_wheel = (
            self.config.get("layout", "wheel") == "wheel"
            and len(self.entries) >= 7
        )
        solo = self.solo_process == entry.process_name.lower()
        if crowded_wheel and solo:
            label_color = color(self.theme["ring_fill"])
        elif crowded_wheel and entry.muted:
            label_color = color(self.theme["muted"])
        else:
            label_color = color(
                self.theme["text_dark"] if hovered else self.theme["text"]
            )
        painter.setPen(label_color)
        painter.setFont(self._font(label_size, bold=True))
        painter.drawText(
            QRectF(
                x - label_width / 2.0,
                cy + draw_radius + name_gap,
                label_width,
                16.0,
            ),
            Qt.AlignCenter,
            label,
        )

        if crowded_wheel:
            painter.restore()
            return

        if solo:
            status = self.tr("solo")
        elif entry.muted:
            status = self.tr("muted")
        else:
            status = f"{int(round(entry.volume * 100))}%"
        painter.setFont(self._font(status_size, bold=True))
        if solo:
            painter.setPen(color(self.theme["ring_fill"]))
        else:
            painter.setPen(
                color(
                    self.theme["muted"]
                    if entry.muted
                    else self.theme["text_soft"]
                )
            )
        painter.drawText(
            QRectF(
                x - label_width / 2.0,
                cy + draw_radius + status_gap,
                label_width,
                14.0,
            ),
            Qt.AlignCenter,
            status,
        )
        painter.restore()

    def _paint_center(self, painter):
        cx, cy = self.center.x(), self.center.y()
        intro = self._intro_anim
        painter.save()
        if intro < 1.0:
            local = max(0.0, min(1.0, (intro - 0.28) / 0.62))
            pop = max(0.001, self._ease_out_back(local, 1.35))
            painter.setOpacity(painter.opacity() * min(1.0, local * 2.5))
            painter.translate(cx, cy)
            painter.scale(pop, pop)
            painter.translate(-cx, -cy)
        radius = self._master_radius()
        active_index = (
            self.drag_index if self.drag_index >= 0 else self.hover_index
        )
        if 0 <= active_index < len(self.entries):
            self._paint_center_app(
                painter,
                cx,
                cy,
                radius,
                self.entries[active_index],
                active_index,
            )
        else:
            self._paint_master_dial(painter, cx, cy, radius)
        painter.restore()

    def _paint_center_app(self, painter, cx, cy, radius, entry, index):
        s = max(0.70, min(1.08, radius / 74.0))
        level = 0.0 if entry.muted else entry.volume
        anim = max(0.0, min(1.0, self._hover_anim.get(index, 0.0)))
        active = anim > 0.02
        if entry.muted:
            accent = color(self.theme["muted"])
        else:
            accent = color(
                self.theme["ring_hover"] if active else self.theme["ring_fill"]
            )
        self._paint_center_hub(
            painter,
            cx,
            cy,
            radius,
            level,
            accent,
            active=active,
            anim=anim,
            glow=False,
        )

        painter.setPen(color(self.theme["text_dark"]))
        painter.setFont(self._font(max(6, int(round(9 * s))), bold=True))
        painter.drawText(
            QRectF(cx - 75 * s, cy - 52 * s, 150 * s, 18 * s),
            Qt.AlignCenter,
            entry.name,
        )

        solo = self.solo_process == entry.process_name.lower()
        if solo:
            text_color = color(self.theme["ring_fill"])
        elif entry.muted:
            text_color = color(self.theme["muted"])
        else:
            text_color = color(self.theme["accent_text"])
        painter.setPen(text_color)
        painter.setFont(self._font(max(11, int(round(22 * s))), bold=True))
        if solo:
            text = self.tr("solo")
        elif entry.muted:
            text = self.tr("muted_title")
        else:
            text = f"{int(round(entry.volume * 100))}%"
        painter.drawText(
            QRectF(cx - 85 * s, cy - 32 * s, 170 * s, 38 * s),
            Qt.AlignCenter,
            text,
        )

        bar_width, bar_height = 100.0 * s, 7.0 * s
        bar_x = cx - bar_width / 2.0
        bar_y = cy + 10.0 * s
        painter.setPen(Qt.NoPen)
        painter.setBrush(color(self.theme["bar_track"]))
        painter.drawRoundedRect(
            QRectF(bar_x, bar_y, bar_width, bar_height),
            bar_height / 2.0,
            bar_height / 2.0,
        )
        if level > 0.0:
            fill = color(self.theme["ring_fill"])
            halo = QColor(fill)
            halo.setAlpha(55)
            painter.setBrush(halo)
            painter.drawRoundedRect(
                QRectF(
                    bar_x - 1.5,
                    bar_y - 1.5,
                    bar_width * level + 3.0,
                    bar_height + 3.0,
                ),
                (bar_height + 3.0) / 2.0,
                (bar_height + 3.0) / 2.0,
            )
            painter.setBrush(fill)
            painter.drawRoundedRect(
                QRectF(bar_x, bar_y, bar_width * level, bar_height),
                bar_height / 2.0,
                bar_height / 2.0,
            )

        painter.setPen(color(self.theme["text_soft"]))
        painter.setFont(self._font(max(5, int(round(6 * s)))))
        painter.drawText(
            QRectF(cx - 80 * s, cy + 22 * s, 160 * s, 16 * s),
            Qt.AlignCenter,
            self.tr("drag_hint"),
        )

    def _paint_center_hub(
        self,
        painter,
        cx,
        cy,
        radius,
        level,
        accent,
        active=False,
        anim=0.0,
        glow=True,
    ):
        if active and glow:
            glow_radius = radius * (1.24 + 0.05 * anim)
            glow_gradient = QRadialGradient(cx, cy, glow_radius)
            inner = QColor(accent)
            inner.setAlpha(int(65 + 35 * anim))
            outer = QColor(accent)
            outer.setAlpha(0)
            glow_gradient.setColorAt(0.62, inner)
            glow_gradient.setColorAt(1.0, outer)
            painter.setPen(Qt.NoPen)
            painter.setBrush(glow_gradient)
            painter.drawEllipse(QPointF(cx, cy), glow_radius, glow_radius)

        self._paint_soft_shadow(
            painter,
            cx,
            cy,
            radius,
            offset=5.0 + 2.0 * anim,
            alpha=int(55 + 20 * anim),
        )

        hub_radius = radius * (1.0 + 0.012 * anim)
        center_colors = self.theme["center"]
        body = QRadialGradient(
            cx - hub_radius * 0.28,
            cy - hub_radius * 0.36,
            hub_radius * 1.45,
        )
        body.setColorAt(0.0, color(center_colors[0]))
        body.setColorAt(1.0, color(center_colors[1]))
        painter.setPen(QPen(color(self.theme["center_border"]), 2.0))
        painter.setBrush(body)
        painter.drawEllipse(QPointF(cx, cy), hub_radius, hub_radius)

        gloss = QRadialGradient(
            cx - hub_radius * 0.34,
            cy - hub_radius * 0.44,
            hub_radius * 1.05,
        )
        gloss.setColorAt(0.0, QColor(255, 255, 255, int(82 + 20 * anim)))
        gloss.setColorAt(0.55, QColor(255, 255, 255, 18))
        gloss.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(gloss)
        painter.drawEllipse(QPointF(cx, cy), hub_radius, hub_radius)

        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(color(self.theme["center_outline"]), 1.5))
        painter.drawEllipse(QPointF(cx, cy), hub_radius, hub_radius)

        ring_radius = hub_radius - max(5.2, hub_radius * 0.095)
        ring_width = max(4.2, hub_radius * 0.075)
        painter.setPen(
            QPen(
                color(self.theme["bar_track"]),
                ring_width,
                Qt.SolidLine,
                Qt.FlatCap,
            )
        )
        painter.drawEllipse(QPointF(cx, cy), ring_radius, ring_radius)
        hair = QColor(color(self.theme["center_outline"]))
        hair.setAlpha(int(hair.alpha() * 0.35))
        painter.setPen(QPen(hair, 1.0))
        inner_radius = max(2.0, ring_radius - ring_width * 0.95)
        painter.drawEllipse(QPointF(cx, cy), inner_radius, inner_radius)

        ring_rect = QRectF(
            cx - ring_radius,
            cy - ring_radius,
            ring_radius * 2.0,
            ring_radius * 2.0,
        )
        if level <= 0.002:
            return
        if active:
            halo = QColor(accent)
            halo.setAlpha(int(60 + 60 * anim))
            if level >= 0.999:
                painter.setPen(
                    QPen(
                        halo,
                        ring_width + 5.5,
                        Qt.SolidLine,
                        Qt.FlatCap,
                    )
                )
                painter.drawEllipse(
                    QPointF(cx, cy), ring_radius, ring_radius
                )
            else:
                painter.setPen(
                    QPen(
                        halo,
                        ring_width + 5.5,
                        Qt.SolidLine,
                        Qt.RoundCap,
                    )
                )
                painter.drawArc(ring_rect, 90 * 16, int(-360 * 16 * level))
        arc_color = QColor(accent)
        if level >= 0.999:
            painter.setPen(
                QPen(
                    arc_color,
                    ring_width,
                    Qt.SolidLine,
                    Qt.FlatCap,
                )
            )
            painter.drawEllipse(QPointF(cx, cy), ring_radius, ring_radius)
        else:
            painter.setPen(
                QPen(
                    arc_color,
                    ring_width,
                    Qt.SolidLine,
                    Qt.RoundCap,
                )
            )
            painter.drawArc(ring_rect, 90 * 16, int(-360 * 16 * level))

        angle = math.radians(90.0 - 360.0 * level)
        ex = cx + math.cos(angle) * ring_radius
        ey = cy - math.sin(angle) * ring_radius
        knob_glow = QColor(accent)
        knob_glow.setAlpha(int(70 + 60 * anim))
        painter.setPen(Qt.NoPen)
        painter.setBrush(knob_glow)
        knob_radius = ring_width * (0.95 + 0.25 * anim)
        painter.drawEllipse(QPointF(ex, ey), knob_radius, knob_radius)
        painter.setBrush(accent)
        painter.drawEllipse(
            QPointF(ex, ey), ring_width * 0.56, ring_width * 0.56
        )
        painter.setBrush(QColor(255, 255, 255, 130))
        painter.drawEllipse(
            QPointF(ex - ring_width * 0.15, ey - ring_width * 0.15),
            ring_width * 0.18,
            ring_width * 0.18,
        )

    def _paint_master_dial(self, painter, cx, cy, radius):
        anim = max(0.0, min(1.0, self._master_hover_anim))
        active = anim > 0.02 or self.master_drag
        muted = bool(self.master_muted)
        level = max(0.0, min(1.0, float(self.master_volume)))
        if muted:
            accent = color(self.theme["muted"])
            fg = accent
        else:
            accent = color(
                self.theme["ring_hover"] if active else self.theme["ring_fill"]
            )
            fg = color(self.theme["accent_text"])
        s = max(0.70, min(1.10, radius / 74.0))

        painter.save()
        self._paint_center_hub(
            painter, cx, cy, radius, level, accent, active=active, anim=anim
        )

        ix = cx
        iy = cy - 27.0 * s
        speaker = QPainterPath()
        speaker.moveTo(ix - 9.0 * s, iy - 3.4 * s)
        speaker.lineTo(ix - 4.6 * s, iy - 3.4 * s)
        speaker.lineTo(ix + 0.8 * s, iy - 8.4 * s)
        speaker.lineTo(ix + 0.8 * s, iy + 8.4 * s)
        speaker.lineTo(ix - 4.6 * s, iy + 3.4 * s)
        speaker.lineTo(ix - 9.0 * s, iy + 3.4 * s)
        speaker.closeSubpath()
        painter.setPen(Qt.NoPen)
        painter.setBrush(fg)
        painter.drawPath(speaker)

        if muted:
            painter.setPen(
                QPen(accent, 2.0 * s, Qt.SolidLine, Qt.RoundCap)
            )
            painter.drawLine(
                QPointF(ix + 6.0 * s, iy - 8.5 * s),
                QPointF(ix - 8.0 * s, iy + 8.5 * s),
            )
        else:
            painter.setBrush(Qt.NoBrush)
            wave = QColor(accent)
            wave.setAlpha(
                int(
                    95
                    + 150
                    * min(1.0, level + (0.18 if active else 0.0))
                )
            )
            painter.setPen(
                QPen(wave, 1.7 * s, Qt.SolidLine, Qt.RoundCap)
            )
            inner_wave = QRectF(
                ix - 2.0 * s, iy - 5.2 * s, 7.0 * s, 10.4 * s
            )
            outer_wave = QRectF(
                ix - 5.5 * s, iy - 8.6 * s, 14.0 * s, 17.2 * s
            )
            painter.drawArc(inner_wave, -52 * 16, 104 * 16)
            if level > 0.02:
                painter.drawArc(outer_wave, -50 * 16, 100 * 16)

        main_text = (
            self.tr("muted_title")
            if muted
            else f"{int(round(level * 100))}%"
        )
        painter.setPen(accent if muted else color(self.theme["text_dark"]))
        painter.setFont(self._font(max(11, int(round(19 * s))), bold=True))
        painter.drawText(
            QRectF(
                cx - radius * 0.82,
                cy - 13.0 * s,
                radius * 1.64,
                29.0 * s,
            ),
            Qt.AlignCenter,
            main_text,
        )

        if muted:
            caption_color = color(self.theme["muted"])
        elif active:
            caption_color = color(self.theme["accent_text"])
        else:
            caption_color = color(self.theme["text_soft"])
        painter.setPen(caption_color)
        painter.setFont(self._font(max(6, int(round(6.6 * s))), bold=True))
        painter.drawText(
            QRectF(
                cx - radius * 0.8,
                cy + 15.0 * s,
                radius * 1.6,
                13.0 * s,
            ),
            Qt.AlignCenter,
            self.tr("master_volume"),
        )

        if active and radius >= 64.0:
            hint_color = color(self.theme["text_soft"])
            hint_color.setAlpha(int(210 * anim))
            if hint_color.alpha() > 0:
                painter.setPen(hint_color)
                hint = self.tr(
                    "master_hint_muted" if muted else "master_hint"
                )
                painter.setFont(
                    self._font(max(5, int(round(5.4 * s))))
                )
                painter.drawText(
                    QRectF(
                        cx - radius * 0.86,
                        cy + 27.0 * s,
                        radius * 1.72,
                        26.0 * s,
                    ),
                    Qt.AlignHCenter | Qt.AlignTop,
                    hint,
                )
        painter.restore()

    def _paint_list_row(self, painter, index, item):
        entry = self.entries[index]
        anim = self._hover_anim.get(index, 0.0)
        hovered = anim > 0.02
        rect = item["rect"]
        t = 0.0 if self.config.get("reduce_motion", False) else self._anim_time
        level = 0.0 if entry.muted else entry.volume
        solo = self.solo_process == entry.process_name.lower()

        intro = self._intro_anim
        painter.save()
        if intro < 1.0:
            delay = min(0.34, index * min(0.05, 0.34 / max(1, len(self.entries))))
            local = max(0.0, min(1.0, (intro - delay) / 0.60))
            pop = self._ease_out_back(local)
            scale = max(0.001, 0.5 + 0.5 * pop)
            rise = 10.0 * (1.0 - self._ease_out_cubic(local))
            rcx, rcy = rect.center().x(), rect.center().y()
            painter.setOpacity(painter.opacity() * min(1.0, local * 2.5))
            painter.translate(rcx, rcy + rise)
            painter.scale(scale, scale)
            painter.translate(-rcx, -rcy)

        shadow = self._shadow_color(38 + 34 * anim)
        painter.setPen(Qt.NoPen)
        painter.setBrush(shadow)
        painter.drawRoundedRect(rect.translated(0, 2.0 + 2.0 * anim), 14, 14)

        if entry.level > 0.01:
            wave = self._wave_color()
            glow = QColor(wave)
            glow.setAlpha(int(120 * entry.level))
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(glow, 2.5, Qt.SolidLine, Qt.RoundCap))
            painter.drawRoundedRect(rect.adjusted(-2, -2, 2, 2), 15, 15)

        card = self.theme["card"]
        row_gradient = QLinearGradient(
            rect.left(), rect.top(), rect.left(), rect.bottom()
        )
        row_gradient.setColorAt(0.0, color(card[0]))
        row_gradient.setColorAt(0.55, color(card[1]))
        row_gradient.setColorAt(1.0, color(card[2]))
        painter.setPen(QPen(color(self.theme["card_outline"]), 1.2 + 0.8 * anim))
        painter.setBrush(row_gradient)
        painter.drawRoundedRect(rect, 14, 14)

        if anim > 0.01:
            gloss = QLinearGradient(rect.left(), rect.top(), rect.left(), rect.bottom())
            gloss.setColorAt(0.0, QColor(255, 255, 255, int(40 * anim)))
            gloss.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(Qt.NoPen)
            painter.setBrush(gloss)
            painter.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 13, 13)

        icon_rect = item["icon_rect"]
        if not entry.icon.isNull():
            entry.icon.paint(painter, icon_rect.toRect())

        painter.setPen(
            color(self.theme["text_dark"] if hovered else self.theme["text"])
        )
        painter.setFont(self._font(8, bold=True))
        label = entry.name if len(entry.name) <= 14 else entry.name[:13] + "..."
        painter.drawText(
            item["name_rect"],
            Qt.AlignVCenter | Qt.AlignLeft,
            label,
        )

        eq_rect = item["eq_rect"]
        if entry.level > 0.006:
            wave = self._wave_color()
            bars = 5
            bar_w = 2.2
            gap = (eq_rect.width() - bars * bar_w) / (bars - 1)
            painter.setPen(Qt.NoPen)
            painter.setBrush(wave)
            for k in range(bars):
                pulse = 0.3 + 0.7 * abs(
                    math.sin(k * 1.6 + t * 9.0 + index * 0.8)
                )
                height = 2.0 + (eq_rect.height() - 2.0) * entry.level * pulse
                bx = eq_rect.left() + k * (bar_w + gap)
                painter.drawRoundedRect(
                    QRectF(bx, eq_rect.bottom() - height, bar_w, height),
                    bar_w / 2.0,
                    bar_w / 2.0,
                )

        bar = item["bar_rect"]
        bar_radius = bar.height() / 2.0
        painter.setPen(Qt.NoPen)
        painter.setBrush(color(self.theme["bar_track"]))
        painter.drawRoundedRect(bar, bar_radius, bar_radius)
        if level > 0.004:
            fill_width = bar.width() * level
            fill_color = color(
                self.theme["ring_hover"] if hovered else self.theme["ring_fill"]
            )
            halo = QColor(fill_color)
            halo.setAlpha(55)
            painter.setBrush(halo)
            painter.drawRoundedRect(
                QRectF(
                    bar.left() - 1.5,
                    bar.top() - 1.5,
                    fill_width + 3.0,
                    bar.height() + 3.0,
                ),
                (bar.height() + 3.0) / 2.0,
                (bar.height() + 3.0) / 2.0,
            )
            painter.setBrush(fill_color)
            radius = min(bar_radius, fill_width / 2.0)
            painter.drawRoundedRect(
                QRectF(bar.left(), bar.top(), fill_width, bar.height()),
                radius,
                radius,
            )

        painter.setFont(self._font(8, bold=True))
        if solo:
            status = self.tr("solo")
            painter.setPen(color(self.theme["ring_fill"]))
        elif entry.muted:
            status = self.tr("muted")
            painter.setPen(color(self.theme["muted"]))
        else:
            status = f"{int(round(entry.volume * 100))}%"
            painter.setPen(color(self.theme["text_dark"]))
        painter.drawText(item["percent_rect"], Qt.AlignCenter, status)
        painter.restore()

    def _paint_empty(self, painter):
        cx, cy = self.center.x(), self.center.y()
        intro = self._intro_anim
        painter.save()
        if intro < 1.0:
            local = max(0.0, min(1.0, intro / 0.65))
            pop = max(0.001, self._ease_out_back(local))
            painter.setOpacity(painter.opacity() * min(1.0, local * 2.5))
            painter.translate(cx, cy)
            painter.scale(pop, pop)
            painter.translate(-cx, -cy)
        radius = 82.0
        self._paint_soft_shadow(painter, cx, cy, radius, offset=4.0, alpha=45)
        center_colors = self.theme["center"]
        gradient = QRadialGradient(cx, cy - radius * 0.35, radius * 1.25)
        gradient.setColorAt(0.0, color(center_colors[0]))
        gradient.setColorAt(1.0, color(center_colors[1]))
        painter.setPen(QPen(color(self.theme["center_outline"]), 1.5))
        painter.setBrush(gradient)
        painter.drawEllipse(QPointF(cx, cy), radius, radius)
        painter.setPen(color(self.theme["text"]))
        painter.setFont(self._font(9, bold=True))
        painter.drawText(
            QRectF(cx - 75, cy - 28, 150, 56),
            Qt.AlignCenter,
            self.tr("empty"),
        )
        painter.restore()

    def _paint_controls(self, painter):
        size = CONTROL_SIZE
        margin = CONTROL_MARGIN
        gap = CONTROL_GAP
        close_rect = QRectF(
            self.width() - margin - size, margin, size, size
        )
        gear_rect = QRectF(
            close_rect.left() - gap - size, margin, size, size
        )
        minimize_rect = QRectF(
            gear_rect.left() - gap - size, margin, size, size
        )
        self._control_rects = {
            "minimize": minimize_rect,
            "settings": gear_rect,
            "close": close_rect,
        }

        intro = self._intro_anim
        painter.save()
        if intro < 1.0:
            fade = max(0.0, min(1.0, (intro - 0.42) / 0.35))
            painter.setOpacity(painter.opacity() * fade)

        label = self.default_output_name()
        if len(label) > 24:
            label = label[:23] + "..."
        painter.setFont(self._font(7, bold=True))
        text_width = painter.fontMetrics().horizontalAdvance(label)
        pill_width = min(188.0, max(78.0, 42.0 + text_width + 10.0))
        pill = QRectF(margin, margin, pill_width, OUTPUT_PILL_HEIGHT)
        self._control_rects["output"] = pill
        hovered = self._hover_control == "output"

        bg = color(
            self.theme["control_hover"] if hovered else self.theme["gear_bg"]
        )
        painter.setPen(Qt.NoPen)
        painter.setBrush(bg)
        painter.drawRoundedRect(pill, pill.height() / 2.0, pill.height() / 2.0)
        outline = color(self.theme["card_outline"])
        outline.setAlpha(220 if hovered else 130)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(outline, 1.2))
        painter.drawRoundedRect(pill, pill.height() / 2.0, pill.height() / 2.0)

        fg = color(self.theme["gear_fg"])
        cx = pill.left() + 14.0
        cy = pill.center().y()
        speaker = QPainterPath()
        speaker.moveTo(cx - 5.0, cy - 2.5)
        speaker.lineTo(cx - 2.0, cy - 2.5)
        speaker.lineTo(cx + 1.5, cy - 5.5)
        speaker.lineTo(cx + 1.5, cy + 5.5)
        speaker.lineTo(cx - 2.0, cy + 2.5)
        speaker.lineTo(cx - 5.0, cy + 2.5)
        speaker.closeSubpath()
        painter.setPen(Qt.NoPen)
        painter.setBrush(fg)
        painter.drawPath(speaker)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(fg, 1.3, Qt.SolidLine, Qt.RoundCap))
        painter.drawArc(
            QRectF(cx + 1.0, cy - 4.0, 6.5, 8.0), -55 * 16, 110 * 16
        )
        painter.setPen(fg)
        painter.setFont(self._font(7, bold=True))
        painter.drawText(
            QRectF(
                pill.left() + 26.0,
                pill.top(),
                pill.width() - 31.0,
                pill.height(),
            ),
            Qt.AlignVCenter | Qt.AlignLeft,
            label,
        )

        self._paint_control_button(
            painter,
            minimize_rect,
            "minimize",
            self._hover_control == "minimize",
        )
        self._paint_control_button(
            painter, gear_rect, "settings", self._hover_control == "settings"
        )
        self._paint_control_button(
            painter, close_rect, "close", self._hover_control == "close"
        )
        painter.restore()

    def _paint_control_button(self, painter, rect, kind, hovered):
        bg = color(
            self.theme["control_hover"] if hovered else self.theme["gear_bg"]
        )
        painter.setPen(Qt.NoPen)
        painter.setBrush(bg)
        painter.drawEllipse(rect)
        outline = color(self.theme["card_outline"])
        outline.setAlpha(220 if hovered else 130)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(outline, 1.2))
        painter.drawEllipse(rect)

        fg = color(self.theme["gear_fg"])
        pen = QPen(fg, 1.9, Qt.SolidLine, Qt.RoundCap)
        cx, cy = rect.center().x(), rect.center().y()
        if kind == "close":
            d = 5.0
            painter.setPen(pen)
            painter.drawLine(QPointF(cx - d, cy - d), QPointF(cx + d, cy + d))
            painter.drawLine(QPointF(cx - d, cy + d), QPointF(cx + d, cy - d))
            return
        if kind == "minimize":
            painter.setPen(pen)
            painter.drawLine(QPointF(cx - 6.0, cy), QPointF(cx + 6.0, cy))
            return

        offsets = (-5.0, 0.0, 5.0)
        knobs = (-3.5, 3.5, -1.0)
        for offset, knob in zip(offsets, knobs):
            y = cy + offset
            painter.setPen(pen)
            painter.drawLine(QPointF(cx - 7.0, y), QPointF(cx + 7.0, y))
            painter.setPen(Qt.NoPen)
            painter.setBrush(fg)
            painter.drawEllipse(QPointF(cx + knob, y), 2.3, 2.3)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        intro = self._intro_anim
        base_opacity = 0.35 + 0.65 * self._open_anim
        if intro < 1.0:
            painter.setOpacity(base_opacity * min(1.0, intro * 2.2))
        else:
            painter.setOpacity(base_opacity)
        self._paint_window_background(painter)

        if self.show_settings:
            return

        if not self.entries:
            self._paint_empty(painter)
            self._paint_controls(painter)
            return

        layout = self.config.get("layout", "wheel")
        if layout == "wheel":
            disc_radius = self._disc_radius()
            painter.setPen(QPen(color(self.theme["disc"]), 1.5))
            painter.setBrush(color(self.theme["disc"]))
            painter.drawEllipse(self.center, disc_radius, disc_radius)
            for index, (x, y, radius) in enumerate(self._wheel_positions()):
                self._paint_card(painter, index, x, y, radius)
            self._paint_center(painter)
        elif layout == "grid":
            for index, (x, y, radius) in enumerate(self._grid_layout()):
                self._paint_card(
                    painter,
                    index,
                    x,
                    y,
                    radius,
                    label_width=min(110.0, max(70.0, radius * 3.4)),
                )
        else:
            for index, item in enumerate(self._list_layout()):
                self._paint_list_row(painter, index, item)

        self._paint_controls(painter)

    def minimize_to_tray(self):
        self.hide()

    # ------------------------------------------------------------ events
    def _start_window_drag(self, event):
        self._window_drag = True
        self._window_drag_moved = False
        self._window_drag_start_global = event.globalPosition().toPoint()
        self._window_drag_start_pos = self.pos()

    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton:
            if self.show_settings:
                return
            pos = event.position()
            if self.master_at(pos):
                self.toggle_master_mute()
                return
            index = self.item_at(pos)
            if index >= 0:
                self.toggle_solo(index)
            else:
                self.close()
            return
        if event.button() != Qt.LeftButton:
            return

        pos = event.position()
        if self.show_settings:
            self._start_window_drag(event)
            return

        control = self._control_at(pos)
        if control == "minimize":
            self.minimize_to_tray()
            return
        if control == "close":
            self.close()
            return
        if control == "settings":
            self.open_settings_tab(0)
            return
        if control == "output":
            self.open_settings_tab(1)
            return

        if self.master_at(pos):
            self.drag_index = -1
            self.master_drag = True
            self.master_dragged = False
            self.master_drag_start_y = pos.y()
            self.master_drag_start_volume = self.master_volume
            self.master_hover = True
            self.hover_index = -1
            self.setCursor(Qt.SizeVerCursor)
            self.update()
            return

        index = self.item_at(pos)
        if index >= 0:
            self.drag_index = index
            self.hover_index = index
            self.drag_start_x = pos.x()
            self.drag_start_y = pos.y()
            self.drag_start_volume = self.entries[index].volume
            self.dragged = False
            self.drag_mode = "vertical"
            if self.config.get("layout", "wheel") == "list":
                item = self._list_layout()[index]
                bar = item["bar_rect"].adjusted(-6, -8, 6, 8)
                if bar.contains(pos):
                    self.drag_mode = "slider"
                    self._set_volume_from_slider(index, pos.x())
            self.update()
            return

        self._start_window_drag(event)

    def mouseMoveEvent(self, event):
        pos = event.position()

        if self._window_drag:
            global_pos = event.globalPosition().toPoint()
            delta = global_pos - self._window_drag_start_global
            if abs(delta.x()) + abs(delta.y()) > 3:
                self._window_drag_moved = True
            new_pos = self._window_drag_start_pos + delta
            geo = self._screen_geo
            x = max(geo.left(), min(new_pos.x(), geo.right() - self.width() + 1))
            y = max(geo.top(), min(new_pos.y(), geo.bottom() - self.height() + 1))
            self.move(x, y)
            return

        if self.master_drag:
            delta = self.master_drag_start_y - pos.y()
            if abs(delta) > 3:
                self.master_dragged = True
            if self.master_dragged:
                self.change_master_volume(
                    self.master_drag_start_volume + delta / 200.0
                )
            return

        if self.drag_index >= 0:
            if self.drag_mode == "slider" and self.config.get("layout") == "list":
                if abs(pos.x() - self.drag_start_x) > 2:
                    self.dragged = True
                self._set_volume_from_slider(self.drag_index, pos.x())
                self.update()
                return
            delta = self.drag_start_y - pos.y()
            if abs(delta) > 3:
                self.dragged = True
            self.entries[self.drag_index].set_volume(
                self.drag_start_volume + delta / 200.0
            )
            self.update()
            return

        if self.show_settings:
            if self._hover_control is not None:
                self._hover_control = None
                self.update()
            return

        over_master = self.master_at(pos)
        if over_master != self.master_hover:
            self.master_hover = over_master
            self.update()

        control = self._control_at(pos)
        if control != self._hover_control:
            self._hover_control = control
            self.update()
        if control is not None:
            self.setCursor(Qt.PointingHandCursor)
            if self.hover_index != -1:
                self.hover_index = -1
                self.update()
            return
        if over_master:
            self.setCursor(Qt.SizeVerCursor)
            if self.hover_index != -1:
                self.hover_index = -1
                self.update()
            return

        index = self.item_at(pos)
        if index != self.hover_index:
            self.hover_index = index
            self.update()
        self.setCursor(
            Qt.PointingHandCursor if index >= 0 else Qt.ArrowCursor
        )

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton:
            return

        if self._window_drag:
            self._window_drag = False
            if self._window_drag_moved:
                self.config.set("position", "custom")
                self.config.set("x", int(self.x()))
                self.config.set("y", int(self.y()))
                self.config.save()
                self.update()
            elif not self.show_settings:
                self.close()
            self._window_drag_moved = False
            return

        if self.master_drag:
            was_drag = self.master_dragged
            self.master_drag = False
            self.master_dragged = False
            if not was_drag:
                self.toggle_master_mute()
            self.master_hover = self.master_at(event.position())
            self.setCursor(
                Qt.SizeVerCursor if self.master_hover else Qt.ArrowCursor
            )
            self.update()
            return

        if self.drag_index >= 0:
            if not self.dragged and self.drag_mode != "slider":
                self.entries[self.drag_index].toggle_mute()
            self.drag_index = -1
            self.dragged = False
            self.update()

    def wheelEvent(self, event):
        if self.show_settings:
            return
        if self.master_at(event.position()):
            steps = event.angleDelta().y() / 120.0
            if steps:
                self.change_master_volume(self.master_volume + steps * 0.05)
            return
        index = self.item_at(event.position())
        if index < 0:
            return
        entry = self.entries[index]
        steps = event.angleDelta().y() / 120.0
        entry.set_volume(entry.volume + steps * 0.05)
        self.update()

    def leaveEvent(self, event):
        if (
            not self._window_drag
            and self.drag_index < 0
            and not self.master_drag
        ):
            self.hover_index = -1
            self._hover_control = None
            if self.master_hover:
                self.master_hover = False
            self.setCursor(Qt.ArrowCursor)
            self.update()
        super().leaveEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            if self.show_settings:
                self._set_show_settings(False)
            else:
                self.close()
            return
        super().keyPressEvent(event)


class MixerController:
    def __init__(self, app, icon):
        self.app = app
        self.icon = icon
        self.window = None
        self.config = Config()
        self._commands = queue.Queue()
        self._hotkeys = {}
        self._latest_release = None
        self._auto_updating = False
        self._update_downloader = None
        self._tr = make_tr(resolve_language(self.config.get("language", "auto")))

        self._queue_timer = QTimer(app)
        self._queue_timer.setInterval(50)
        self._queue_timer.timeout.connect(self._poll_commands)
        self._queue_timer.start()

        self.tray = QSystemTrayIcon(icon, app)
        self.tray_menu = QMenu()
        self.tray.setContextMenu(self.tray_menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.messageClicked.connect(self._on_tray_message_clicked)
        self.tray.show()
        self.refresh_tray_menu()

    # ------------------------------------------------------------ tray
    def _ensure_window(self):
        if self.window is None:
            self.window = SoundPop(self.config, controller=self)
        return self.window

    def refresh_tray_menu(self):
        self._tr = make_tr(
            resolve_language(self.config.get("language", "auto"))
        )
        self.tray_menu.clear()

        open_action = self.tray_menu.addAction(self._tr("open_app"))
        open_action.triggered.connect(lambda checked=False: self.show_window())
        settings_action = self.tray_menu.addAction(self._tr("settings_menu"))
        settings_action.triggered.connect(
            lambda checked=False: self.open_settings(0)
        )
        self.tray_menu.addSeparator()

        output_menu = self.tray_menu.addMenu(self._tr("audio_output"))
        devices = list_output_devices()
        if devices:
            for device in devices:
                label = device.name + (
                    "  ✓" if device.is_default else ""
                )
                action = output_menu.addAction(label)
                action.setCheckable(True)
                action.setChecked(device.is_default)
                action.triggered.connect(
                    lambda checked=False, dev_id=device.id: self._switch_output(
                        dev_id
                    )
                )
        else:
            empty = output_menu.addAction(self._tr("no_devices"))
            empty.setEnabled(False)
        output_menu.addSeparator()
        cycle_action = output_menu.addAction(self._tr("switch_next"))
        cycle_action.triggered.connect(lambda checked=False: self.cycle_output())
        sound_action = output_menu.addAction(self._tr("windows_sound"))
        sound_action.triggered.connect(
            lambda checked=False: QDesktopServices.openUrl(
                QUrl("ms-settings:sound")
            )
        )
        self.tray_menu.addSeparator()

        mute_label = (
            self._tr("unmute_all")
            if (self.window is not None and self.window.mute_all_active())
            else self._tr("mute_all")
        )
        mute_action = self.tray_menu.addAction(mute_label)
        mute_action.triggered.connect(
            lambda checked=False: self.toggle_mute_all()
        )
        self.tray_menu.addSeparator()
        quit_action = self.tray_menu.addAction(self._tr("quit"))
        quit_action.triggered.connect(lambda checked=False: self.quit())
        self.tray.setToolTip(
            self._tr(
                "tray_tooltip",
                hotkey=display_hotkey(self.config.get("hotkey", "")),
            )
        )

    def _switch_output(self, device_id):
        window = self._ensure_window()
        window.set_output_device(device_id)
        self.refresh_tray_menu()

    def cycle_output(self):
        window = self._ensure_window()
        window.cycle_output_device()
        self.refresh_tray_menu()

    def toggle_mute_all(self):
        window = self._ensure_window()
        window.refresh_entries(force=True)
        window.toggle_mute_all()
        self.refresh_tray_menu()

    def _on_tray_activated(self, reason):
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.toggle()

    def _on_tray_message_clicked(self):
        release = self._latest_release
        if release and release.get("available") and release.get("url"):
            QDesktopServices.openUrl(QUrl(release["url"]))

    # ------------------------------------------------------------ window ops
    def show_window(self):
        if self.window is not None and self.window.isVisible():
            self.window.refresh_entries()
            self.window.raise_()
            self.window.activateWindow()
            return
        screen = QGuiApplication.screenAt(QCursor.pos())
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        window = self._ensure_window()
        window.open_on_screen(screen)

    def toggle(self):
        if self.window is not None and self.window.isVisible():
            self.window.close()
            return
        self.show_window()

    def open_settings(self, tab=0):
        window = self._ensure_window()
        if not window.isVisible():
            self.show_window()
        window.open_settings_tab(tab)
        window.raise_()
        window.activateWindow()

    # ------------------------------------------------------------ hotkeys
    def install_hotkey(self, kind, combo):
        self.uninstall_hotkey(kind)
        try:
            import keyboard
        except Exception as exc:
            return False, str(exc)
        if kind == "toggle":
            callback = lambda: self._commands.put("toggle")
        else:
            callback = lambda: self._commands.put("cycle_output")
        try:
            handle = keyboard.add_hotkey(combo, callback)
        except Exception as exc:
            return False, str(exc)
        self._hotkeys[kind] = handle
        return True, ""

    def uninstall_hotkey(self, kind):
        handle = self._hotkeys.pop(kind, None)
        if handle is None:
            return
        try:
            import keyboard

            keyboard.remove_hotkey(handle)
        except Exception:
            pass

    def setup_hotkeys(self):
        for kind, key in (("toggle", "hotkey"), ("output", "hotkey_output")):
            combo = self.config.get(key, "")
            ok, error = self.install_hotkey(kind, combo)
            if not ok:
                print(f"[aviso] atalho {combo}: {error}")

    def _poll_commands(self):
        while True:
            try:
                command = self._commands.get_nowait()
            except queue.Empty:
                break
            if command == "toggle":
                self.toggle()
            elif command == "show":
                self.show_window()
            elif command == "settings":
                self.open_settings(0)
            elif command == "audio":
                self.open_settings(1)
            elif command == "cycle_output":
                self.cycle_output()

    # ------------------------------------------------------------ updates
    def setup_updates(self):
        self._updater = UpdateChecker(
            REPO_OWNER, REPO_NAME, APP_VERSION, self.app
        )
        self._updater.finished.connect(self._on_update_result)
        if self.config.get("check_updates", True):
            QTimer.singleShot(2500, self._updater.check)

    def _on_update_result(self, result):
        self._latest_release = result
        if not result.get("available"):
            return
        if self._should_auto_update(result):
            self._start_auto_update(result)
            return
        self.tray.showMessage(
            self._tr("update_available"),
            self._tr(
                "update_available_body",
                version=result.get("latest", ""),
            ),
            QSystemTrayIcon.MessageIcon.Information,
            9000,
        )

    def _should_auto_update(self, result):
        if not result or not result.get("available"):
            return False
        if not result.get("download_url"):
            return False
        if self._auto_updating:
            return False
        if not self.config.get("auto_update", True):
            return False
        if os.name != "nt" or not getattr(sys, "frozen", False):
            return False
        return True

    def try_auto_update(self):
        result = self._latest_release
        if result and self._should_auto_update(result):
            self._start_auto_update(result)

    def _start_auto_update(self, result):
        if self._auto_updating:
            return
        self._auto_updating = True
        version = result.get("latest", "")
        self.tray.showMessage(
            self._tr("update_available"),
            self._tr("update_auto_body", version=version),
            QSystemTrayIcon.MessageIcon.Information,
            6000,
        )
        downloader = UpdateDownloader(
            result.get("download_url", ""),
            result.get("asset_name") or "SoundPop-Setup.exe",
            self.app,
        )
        self._update_downloader = downloader
        downloader.finished.connect(self._on_auto_update_downloaded)
        downloader.failed.connect(self._on_auto_update_failed)
        downloader.start()

    def _on_auto_update_downloaded(self, path):
        if not path or not os.path.exists(path):
            self._on_auto_update_failed("download missing")
            return
        window = self.window
        mode = "show" if (window is not None and window.isVisible()) else "tray"
        args = [
            str(path),
            "/VERYSILENT",
            "/SUPPRESSMSGBOXES",
            "/NORESTART",
            f"/AUTOUPDATE={mode}",
        ]
        creationflags = 0
        if os.name == "nt":
            creationflags = getattr(
                subprocess, "CREATE_NEW_PROCESS_GROUP", 0
            ) | getattr(subprocess, "DETACHED_PROCESS", 0)
        try:
            subprocess.Popen(
                args,
                close_fds=True,
                creationflags=creationflags,
            )
        except Exception:
            self._on_auto_update_failed("could not launch installer")
            return
        self.tray.showMessage(
            self._tr("update_available"),
            self._tr("update_auto_installing"),
            QSystemTrayIcon.MessageIcon.Information,
            5000,
        )
        QTimer.singleShot(700, self._quit_for_update)

    def _on_auto_update_failed(self, error):
        self._auto_updating = False
        self.tray.showMessage(
            self._tr("update_available"),
            self._tr("update_auto_error"),
            QSystemTrayIcon.MessageIcon.Warning,
            9000,
        )

    def _quit_for_update(self):
        self.app.quit()

    def quit(self):
        self.app.quit()

    def shutdown(self):
        self.uninstall_hotkey("toggle")
        self.uninstall_hotkey("output")
        self.tray.hide()


def instance_server_name():
    user = os.environ.get("USERNAME") or "user"
    safe = "".join(
        ch if (ch.isalnum() or ch in "._-") else "_" for ch in user
    )
    return f"SoundPop-{safe}"


def send_to_running_instance(server_name, message):
    socket = QLocalSocket()
    socket.connectToServer(server_name)
    if not socket.waitForConnected(250):
        return False
    if message:
        socket.write(message.encode("utf-8"))
        socket.flush()
        socket.waitForBytesWritten(400)
    socket.disconnectFromServer()
    return True


def _read_local_socket(server, command_queue):
    while server.hasPendingConnections():
        socket = server.nextPendingConnection()
        if socket is None:
            continue
        buffer = {"data": b""}

        def on_ready(sock=socket, buf=buffer):
            try:
                if sock.bytesAvailable():
                    buf["data"] += bytes(sock.readAll())
            except RuntimeError:
                pass

        def on_closed(sock=socket, buf=buffer):
            try:
                if sock.bytesAvailable():
                    buf["data"] += bytes(sock.readAll())
            except RuntimeError:
                pass
            command = buf["data"].decode("utf-8", "ignore").strip().lower()
            if command and command != "noop":
                command_queue.put(command)
            sock.deleteLater()

        socket.readyRead.connect(on_ready)
        socket.disconnected.connect(on_closed)
        if socket.bytesAvailable():
            on_ready()


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    args = [arg.lower() for arg in sys.argv[1:]]

    icon_path = resource_path(os.path.join("assets", "icon.ico"))
    if os.path.exists(icon_path):
        app_icon = QIcon(icon_path)
    else:
        app_icon = app.style().standardIcon(QStyle.SP_MediaVolume)
    app.setWindowIcon(app_icon)

    server_name = instance_server_name()
    if "--minimized" in args:
        second_message = "noop"
    elif "--settings" in args:
        second_message = "settings"
    elif "--toggle" in args:
        second_message = "toggle"
    else:
        second_message = "show"
    if send_to_running_instance(server_name, second_message):
        return

    controller = MixerController(app, app_icon)
    server = QLocalServer(app)
    QLocalServer.removeServer(server_name)
    server.listen(server_name)
    server.newConnection.connect(
        lambda: _read_local_socket(server, controller._commands)
    )
    app.aboutToQuit.connect(controller.shutdown)

    controller.setup_hotkeys()
    controller.setup_updates()

    minimized = "--minimized" in args
    if "--settings" in args:
        controller.open_settings(0)
    elif "--show" in args or not minimized:
        controller.show_window()

    print(controller._tr("active_msg"))
    print(
        controller._tr(
            "hotkey_line",
            hotkey=display_hotkey(controller.config.get("hotkey", "")),
        )
    )
    print(controller._tr("quit_hint"))
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
