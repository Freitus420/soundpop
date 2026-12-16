"""SoundPop - mixer de volume por aplicativo com temas, layouts e ondas de audio."""

import math
import os
import sys
import threading

from PySide6.QtCore import QFileInfo, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QBrush,
    QColor,
    QCursor,
    QFont,
    QGuiApplication,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QApplication,
    QMenu,
    QStyle,
    QSystemTrayIcon,
    QWidget,
)

from mixer_audio import AppEntry, collect_entries
from mixer_config import Config
from themes import THEME_ORDER, THEMES, color

HOTKEY = "ctrl+alt+m"

SETTINGS_MIN_SIZE = 400
CORNER_MARGIN = 24.0
CONTROL_SIZE = 28.0
CONTROL_MARGIN = 10.0
CONTROL_GAP = 6.0

DEFAULT_FONT_FAMILIES = ["Arial Rounded MT Bold", "Segoe UI", "Arial"]
SYMBOL_FONT_FAMILIES = ["Segoe UI Symbol", "Segoe UI"]

PANEL_THEME_LABELS = {
    "wii": "Wii",
    "dark": "Noite",
    "neon": "Neon",
    "classic": "Clássico",
    "sakura": "Sakura",
    "matrix": "Matrix",
}
PANEL_LAYOUT_LABELS = {"wheel": "Roda", "grid": "Grade", "list": "Lista"}
PANEL_SIZE_LABELS = {"small": "Pequeno", "medium": "Médio", "large": "Grande"}
PANEL_POSITIONS = (
    ("center", "Centro", 1.8, False),
    ("top-left", "↖", 1.0, True),
    ("top-right", "↗", 1.0, True),
    ("bottom-left", "↙", 1.0, True),
    ("bottom-right", "↘", 1.0, True),
)


def resource_path(relative):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, relative)


def ui_font(size, bold=False, families=None):
    font = QFont()
    font.setFamilies(families or DEFAULT_FONT_FAMILIES)
    font.setPointSize(size)
    font.setBold(bold)
    return font


class SoundPop(QWidget):
    def __init__(self, config=None):
        super().__init__(
            None,
            Qt.Popup | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint,
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.ArrowCursor)
        self.setWindowTitle("SoundPop")

        self.config = config or Config()
        self.theme = THEMES["wii"]
        self._theme_key = "wii"

        self.entries = []
        self.hover_index = -1
        self.drag_index = -1
        self.drag_mode = "vertical"
        self.dragged = False
        self.drag_start_x = 0.0
        self.drag_start_y = 0.0
        self.drag_start_volume = 1.0

        self.center = QPointF(0, 0)
        self.show_settings = False
        self._panel_buttons = []
        self._control_rects = {}
        self._hover_control = None
        self._hover_panel = -1

        self._window_drag = False
        self._window_drag_moved = False
        self._window_drag_start_global = None
        self._window_drag_start_pos = None

        self._anim_time = 0.0
        self._hover_anim = {}
        self._open_anim = 1.0
        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._tick)

        screen = QGuiApplication.primaryScreen()
        self._screen_geo = (
            screen.availableGeometry()
            if screen is not None
            else QRect(0, 0, 1920, 1080)
        )
        self._apply_theme()

    # ------------------------------------------------------------ config
    def _apply_theme(self):
        key = self.config.get("theme", "wii")
        if key not in THEMES:
            key = "wii"
        self._theme_key = key
        self.theme = THEMES[key]

    def _font(self, size, bold=False):
        return ui_font(
            size,
            bold=bold,
            families=self.theme.get("font_families", DEFAULT_FONT_FAMILIES),
        )

    def _wave_color(self):
        return color(self.theme.get("wave", self.theme["ring_hover"]))

    def open_on_screen(self, screen):
        geometry = screen.availableGeometry()
        self._screen_geo = geometry
        self.entries = collect_entries()
        self.show_settings = False
        self._panel_buttons = []
        self.hover_index = -1
        self.drag_index = -1
        self._window_drag = False
        self._hover_control = None
        self._hover_panel = -1
        self._open_anim = 0.0
        self._hover_anim = {}
        self._apply_theme()
        self._resize_and_position()
        self.setCursor(Qt.ArrowCursor)
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus()
        self._timer.start()

    def _tick(self):
        self._anim_time += 0.04
        self._open_anim = min(1.0, self._open_anim + 0.12)
        count = len(self.entries)
        if len(self._hover_anim) != count:
            self._hover_anim = {i: 0.0 for i in range(count)}
        animating = False
        for i in range(count):
            target = 1.0 if (i == self.hover_index or i == self.drag_index) else 0.0
            current = self._hover_anim.get(i, 0.0)
            nxt = current + (target - current) * 0.28
            if abs(nxt - target) < 0.01:
                nxt = target
            else:
                animating = True
            self._hover_anim[i] = nxt
        if self.show_settings:
            if self._theme_key == "matrix" or animating:
                self.update()
            return
        active = animating or self._theme_key == "matrix"
        for entry in self.entries:
            entry.update_level()
            if entry.level > 0.004 or entry.peak > 0.004:
                active = True
        if active:
            self.update()

    def showEvent(self, event):
        self._timer.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)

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

    def _resize_and_position(self, force_size=None):
        if force_size is not None:
            w, h = force_size
        else:
            w, h = self._compute_size()
        x, y = self._position_for_size(w, h)
        self.setFixedSize(int(w), int(h))
        self.move(int(x), int(y))
        self.center = QPointF(w / 2.0, h / 2.0)

    def _set_show_settings(self, value):
        if value == self.show_settings:
            return
        if value:
            w = min(
                max(self.width(), SETTINGS_MIN_SIZE),
                self._screen_geo.width(),
            )
            h = min(
                max(self.height(), SETTINGS_MIN_SIZE),
                self._screen_geo.height(),
            )
            self.show_settings = True
            self.hover_index = -1
            self.drag_index = -1
            self._window_drag = False
            self._hover_panel = -1
            self._resize_and_position(force_size=(w, h))
        else:
            self.show_settings = False
            self._hover_panel = -1
            self._hover_control = None
            self._resize_and_position()
        self._panel_buttons = []
        self.update()

    def _handle_panel_action(self, action):
        kind, value = action
        if kind == "back":
            self._set_show_settings(False)
            return
        if kind == "theme":
            self.config.set("theme", value)
            self._apply_theme()
            self.config.save()
            self.update()
            return
        if kind == "layout":
            self.config.set("layout", value)
            self.config.save()
            self.update()
            return
        if kind == "size":
            self.config.set("size", value)
            self.config.save()
            self.update()
            return
        if kind == "position":
            self.config.set("position", value)
            if value != "custom":
                self.config.set("x", None)
                self.config.set("y", None)
            self.config.save()
            w, h = self.width(), self.height()
            x, y = self._position_for_size(w, h)
            self.move(int(x), int(y))
            self.update()

    # ------------------------------------------------------------ layout
    def _wheel_positions(self):
        count = len(self.entries)
        if count == 0:
            return []
        short_side = min(self.width(), self.height())
        ring_radius = short_side * 0.30
        max_card = (2.0 * math.pi * ring_radius / count) * 0.34
        card_radius = max(22.0, min(46.0, max_card))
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

    def _panel_button_at(self, pos):
        for index, button in enumerate(self._panel_buttons):
            if button["rect"].contains(pos):
                return index
        return -1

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
        t = self._anim_time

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
        t = self._anim_time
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
            label_width = min(130.0, max(84.0, radius * 3.2))
        max_chars = max(7, min(14, int(radius / 3.3)))
        label = entry.name
        if len(label) > max_chars:
            label = label[: max_chars - 1] + "..."

        painter.setPen(
            color(self.theme["text_dark"] if hovered else self.theme["text"])
        )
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

        painter.setPen(
            color(self.theme["muted"] if entry.muted else self.theme["text_soft"])
        )
        painter.setFont(self._font(status_size, bold=True))
        status = (
            "MUDO" if entry.muted else f"{int(round(entry.volume * 100))}%"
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

    def _paint_center(self, painter):
        cx, cy = self.center.x(), self.center.y()
        positions = self._wheel_positions()
        if positions:
            ring_radius = math.hypot(positions[0][0] - cx, positions[0][1] - cy)
            card_radius = positions[0][2]
            radius = max(54.0, min(80.0, ring_radius - card_radius - 12.0))
        else:
            radius = 78.0

        self._paint_soft_shadow(painter, cx, cy, radius, offset=5.0, alpha=55)
        center_colors = self.theme["center"]
        gradient = QRadialGradient(cx, cy - radius * 0.35, radius * 1.25)
        gradient.setColorAt(0.0, color(center_colors[0]))
        gradient.setColorAt(1.0, color(center_colors[1]))
        painter.setPen(QPen(color(self.theme["center_border"]), 2.0))
        painter.setBrush(gradient)
        painter.drawEllipse(QPointF(cx, cy), radius, radius)

        gloss = QRadialGradient(
            cx - radius * 0.35, cy - radius * 0.45, radius
        )
        gloss.setColorAt(0.0, QColor(255, 255, 255, 75))
        gloss.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(gloss)
        painter.drawEllipse(QPointF(cx, cy), radius, radius)

        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(color(self.theme["center_outline"]), 1.5))
        painter.drawEllipse(QPointF(cx, cy), radius, radius)

        active_index = (
            self.drag_index if self.drag_index >= 0 else self.hover_index
        )
        if 0 <= active_index < len(self.entries):
            entry = self.entries[active_index]
            level = 0.0 if entry.muted else entry.volume

            painter.setPen(color(self.theme["text_dark"]))
            painter.setFont(self._font(9, bold=True))
            painter.drawText(
                QRectF(cx - 75, cy - 52, 150, 18),
                Qt.AlignCenter,
                entry.name,
            )

            painter.setPen(color(self.theme["accent_text"]))
            painter.setFont(self._font(22, bold=True))
            text = (
                "Mudo" if entry.muted else f"{int(round(entry.volume * 100))}%"
            )
            painter.drawText(
                QRectF(cx - 85, cy - 32, 170, 38),
                Qt.AlignCenter,
                text,
            )

            bar_width, bar_height = 100.0, 7.0
            bar_x = cx - bar_width / 2.0
            bar_y = cy + 10.0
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
            painter.setFont(self._font(6))
            painter.drawText(
                QRectF(cx - 80, cy + 22, 160, 16),
                Qt.AlignCenter,
                "arraste ou role para ajustar",
            )
        else:
            title = "MATRIX" if self._theme_key == "matrix" else "SoundPop"
            painter.setPen(color(self.theme["text"]))
            painter.setFont(self._font(15 if title == "SoundPop" else 17, bold=True))
            painter.drawText(
                QRectF(cx - 80, cy - 34, 160, 28),
                Qt.AlignCenter,
                title,
            )

            painter.setPen(color(self.theme["text_soft"]))
            painter.setFont(self._font(7))
            painter.drawText(
                QRectF(cx - 90, cy - 5, 180, 18),
                Qt.AlignCenter,
                "volume por aplicativo",
            )

            painter.setPen(color(self.theme["accent_text"]))
            painter.setFont(self._font(6))
            painter.drawText(
                QRectF(cx - 90, cy + 12, 180, 32),
                Qt.AlignCenter,
                "passe o mouse em um app\nrole ou arraste para ajustar",
            )

    def _paint_list_row(self, painter, index, item):
        entry = self.entries[index]
        anim = self._hover_anim.get(index, 0.0)
        hovered = anim > 0.02
        rect = item["rect"]
        t = self._anim_time
        level = 0.0 if entry.muted else entry.volume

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

        painter.setPen(
            color(self.theme["muted"] if entry.muted else self.theme["text_dark"])
        )
        painter.setFont(self._font(8, bold=True))
        status = "MUDO" if entry.muted else f"{int(round(entry.volume * 100))}%"
        painter.drawText(item["percent_rect"], Qt.AlignCenter, status)

    def _paint_empty(self, painter):
        cx, cy = self.center.x(), self.center.y()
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
            "Nenhum aplicativo\ncom audio ativo",
        )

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
        self._control_rects = {"settings": gear_rect, "close": close_rect}
        self._paint_control_button(
            painter, gear_rect, "settings", self._hover_control == "settings"
        )
        self._paint_control_button(
            painter, close_rect, "close", self._hover_control == "close"
        )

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

        offsets = (-5.0, 0.0, 5.0)
        knobs = (-3.5, 3.5, -1.0)
        for offset, knob in zip(offsets, knobs):
            y = cy + offset
            painter.setPen(pen)
            painter.drawLine(QPointF(cx - 7.0, y), QPointF(cx + 7.0, y))
            painter.setPen(Qt.NoPen)
            painter.setBrush(fg)
            painter.drawEllipse(QPointF(cx + knob, y), 2.3, 2.3)

    def _draw_button(
        self, painter, rect, text, active, action, font_size=8, symbol=False
    ):
        index = len(self._panel_buttons)
        hovered = index == self._hover_panel
        if active:
            bg = color(self.theme["option_active_bg"])
            fg = color(self.theme["option_active_fg"])
        else:
            bg = color(
                self.theme["control_hover"]
                if hovered
                else self.theme["option_bg"]
            )
            fg = color(self.theme["option_fg"])

        if active or hovered:
            glow = QColor(bg)
            glow.setAlpha(70)
            painter.setPen(Qt.NoPen)
            painter.setBrush(glow)
            painter.drawRoundedRect(rect.adjusted(-2, -2, 2, 2), 12, 12)

        painter.setPen(Qt.NoPen)
        painter.setBrush(bg)
        painter.drawRoundedRect(rect, 10, 10)

        outline = color(self.theme["card_outline"])
        outline.setAlpha(230 if (active or hovered) else 120)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(outline, 1.2))
        painter.drawRoundedRect(rect, 10, 10)

        painter.setPen(fg)
        if symbol:
            painter.setFont(ui_font(font_size, bold=True, families=SYMBOL_FONT_FAMILIES))
        else:
            painter.setFont(self._font(font_size, bold=True))
        painter.drawText(rect, Qt.AlignCenter, text)
        self._panel_buttons.append({"rect": QRectF(rect), "action": action})

    def _draw_option_section(
        self, painter, label, options, current, kind, y, left, usable,
        cols, font_size=8,
    ):
        painter.setPen(color(self.theme["text_soft"]))
        painter.setFont(self._font(8, bold=True))
        painter.drawText(
            QRectF(left, y, usable, 16.0),
            Qt.AlignLeft | Qt.AlignVCenter,
            label,
        )
        y += 18.0
        gap = 5.0 if cols >= 5 else 6.0
        width = (usable - gap * (cols - 1)) / cols
        for i, (value, text) in enumerate(options):
            rect = QRectF(left + i * (width + gap), y, width, 28.0)
            self._draw_button(
                painter,
                rect,
                text,
                active=(value == current),
                action=(kind, value),
                font_size=font_size,
            )
        return y + 28.0 + 12.0

    def _draw_position_section(self, painter, current, y, left, usable):
        painter.setPen(color(self.theme["text_soft"]))
        painter.setFont(self._font(8, bold=True))
        painter.drawText(
            QRectF(left, y, usable, 16.0),
            Qt.AlignLeft | Qt.AlignVCenter,
            "Posição",
        )
        y += 18.0
        gap = 6.0
        total_weight = sum(item[2] for item in PANEL_POSITIONS)
        free = usable - gap * (len(PANEL_POSITIONS) - 1)
        x = left
        for value, text, weight, symbol in PANEL_POSITIONS:
            width = free * weight / total_weight
            rect = QRectF(x, y, width, 28.0)
            self._draw_button(
                painter,
                rect,
                text,
                active=(value == current),
                action=("position", value),
                font_size=8 if not symbol else 11,
                symbol=symbol,
            )
            x += width + gap
        return y + 28.0 + 12.0

    def _paint_settings(self, painter):
        self._panel_buttons = []
        panel = QRectF(self.rect()).adjusted(12.0, 12.0, -12.0, -12.0)

        shadow = self._shadow_color(45)
        painter.setPen(Qt.NoPen)
        painter.setBrush(shadow)
        painter.drawRoundedRect(panel.translated(0, 3.0), 20, 20)

        panel_bg = color(self.theme["panel_bg"])
        gradient = QLinearGradient(panel.left(), panel.top(), panel.left(), panel.bottom())
        gradient.setColorAt(0.0, panel_bg)
        darker = QColor(panel_bg)
        darker.setAlpha(min(255, panel_bg.alpha() + 10))
        gradient.setColorAt(1.0, darker)
        painter.setPen(QPen(color(self.theme["panel_border"]), 1.6))
        painter.setBrush(gradient)
        painter.drawRoundedRect(panel, 20, 20)

        left = panel.left() + 16.0
        usable = panel.width() - 32.0

        painter.setPen(color(self.theme["text_dark"]))
        painter.setFont(self._font(15, bold=True))
        title = "MATRIX // CONFIG" if self._theme_key == "matrix" else "Configurações"
        painter.drawText(
            QRectF(left, panel.top() + 12.0, usable, 28.0),
            Qt.AlignLeft | Qt.AlignVCenter,
            title,
        )

        y = panel.top() + 50.0
        theme_options = [
            (key, PANEL_THEME_LABELS.get(key, key)) for key in THEME_ORDER
        ]
        y = self._draw_option_section(
            painter,
            "Tema",
            theme_options,
            self.config.get("theme"),
            "theme",
            y,
            left,
            usable,
            cols=len(theme_options),
            font_size=7,
        )
        layout_options = [
            (key, PANEL_LAYOUT_LABELS[key]) for key in ("wheel", "grid", "list")
        ]
        y = self._draw_option_section(
            painter,
            "Layout",
            layout_options,
            self.config.get("layout"),
            "layout",
            y,
            left,
            usable,
            cols=3,
            font_size=8,
        )
        y = self._draw_position_section(
            painter, self.config.get("position"), y, left, usable
        )
        size_options = [
            (key, PANEL_SIZE_LABELS[key]) for key in ("small", "medium", "large")
        ]
        y = self._draw_option_section(
            painter,
            "Tamanho",
            size_options,
            self.config.get("size"),
            "size",
            y,
            left,
            usable,
            cols=3,
            font_size=8,
        )

        painter.setPen(color(self.theme["text_soft"]))
        painter.setFont(self._font(6))
        painter.drawText(
            QRectF(left, y, usable, 14.0),
            Qt.AlignCenter,
            "Arraste o fundo para mover a janela",
        )
        back_rect = QRectF(left, y + 18.0, usable, 30.0)
        self._draw_button(
            painter,
            back_rect,
            "Voltar",
            active=False,
            action=("back", None),
            font_size=8,
        )

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setOpacity(0.35 + 0.65 * self._open_anim)
        self._paint_window_background(painter)

        if self.show_settings:
            self._paint_settings(painter)
            self._paint_controls(painter)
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

    # ------------------------------------------------------------ events
    def _start_window_drag(self, event):
        self._window_drag = True
        self._window_drag_moved = False
        self._window_drag_start_global = event.globalPosition().toPoint()
        self._window_drag_start_pos = self.pos()

    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton:
            self.close()
            return
        if event.button() != Qt.LeftButton:
            return

        pos = event.position()
        control = self._control_at(pos)
        if control == "close":
            self.close()
            return
        if control == "settings":
            self._set_show_settings(not self.show_settings)
            return

        if self.show_settings:
            index = self._panel_button_at(pos)
            if index >= 0:
                self._handle_panel_action(self._panel_buttons[index]["action"])
                return
            self._start_window_drag(event)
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

        control = self._control_at(pos)
        if self.show_settings:
            panel_index = self._panel_button_at(pos)
            if control != self._hover_control or panel_index != self._hover_panel:
                self._hover_control = control
                self._hover_panel = panel_index
                self.setCursor(
                    Qt.PointingHandCursor
                    if (control is not None or panel_index >= 0)
                    else Qt.ArrowCursor
                )
                self.update()
            return

        if control is not None:
            if control != self._hover_control or self._hover_panel != -1:
                self._hover_control = control
                self._hover_panel = -1
                self.setCursor(Qt.PointingHandCursor)
                self.update()
            return

        if self._hover_control is not None:
            self._hover_control = None
            self.update()

        index = self.item_at(pos)
        if index != self.hover_index:
            self.hover_index = index
            self.setCursor(
                Qt.PointingHandCursor if index >= 0 else Qt.ArrowCursor
            )
            self.update()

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

        if self.drag_index >= 0:
            if not self.dragged and self.drag_mode != "slider":
                self.entries[self.drag_index].toggle_mute()
            self.drag_index = -1
            self.dragged = False
            self.update()

    def wheelEvent(self, event):
        if self.show_settings:
            return
        index = self.item_at(event.position())
        if index < 0:
            return
        entry = self.entries[index]
        steps = event.angleDelta().y() / 120.0
        entry.set_volume(entry.volume + steps * 0.05)
        self.update()

    def leaveEvent(self, event):
        if not self._window_drag and self.drag_index < 0:
            self.hover_index = -1
            self._hover_control = None
            self._hover_panel = -1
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
    def __init__(self):
        self.window = None

    def toggle(self):
        if self.window is not None and self.window.isVisible():
            self.window.close()
            return

        screen = QGuiApplication.screenAt(QCursor.pos())
        if screen is None:
            screen = QGuiApplication.primaryScreen()

        if self.window is None:
            self.window = SoundPop()
        self.window.open_on_screen(screen)

    def open_settings(self):
        if self.window is not None and self.window.isVisible():
            self.window._set_show_settings(True)
            self.window.raise_()
            self.window.activateWindow()
            return
        self.toggle()
        if self.window is not None:
            self.window._set_show_settings(True)


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    icon_path = resource_path(os.path.join("assets", "icon.ico"))
    if os.path.exists(icon_path):
        app_icon = QIcon(icon_path)
    else:
        app_icon = app.style().standardIcon(QStyle.SP_MediaVolume)
    app.setWindowIcon(app_icon)

    controller = MixerController()
    trigger = threading.Event()

    def request_toggle():
        trigger.set()

    hotkey_ok = False
    try:
        import keyboard

        keyboard.add_hotkey(HOTKEY, request_toggle)
        hotkey_ok = True
    except Exception as exc:
        print(f"[aviso] atalho global indisponivel: {exc}")

    timer = QTimer()
    timer.setInterval(50)

    def poll_trigger():
        if trigger.is_set():
            trigger.clear()
            controller.toggle()

    timer.timeout.connect(poll_trigger)
    timer.start()

    tray = QSystemTrayIcon(app_icon, app)
    tray.setToolTip("SoundPop - Ctrl+Alt+M")

    menu = QMenu()
    open_action = menu.addAction("Abrir SoundPop")
    open_action.triggered.connect(controller.toggle)
    settings_action = menu.addAction("Configurações")
    settings_action.triggered.connect(controller.open_settings)
    menu.addSeparator()
    quit_action = menu.addAction("Sair")
    quit_action.triggered.connect(app.quit)
    tray.setContextMenu(menu)

    def on_tray_activated(reason):
        if reason == QSystemTrayIcon.Trigger:
            controller.toggle()

    tray.activated.connect(on_tray_activated)
    tray.show()

    if "--show" in sys.argv or not hotkey_ok:
        controller.toggle()
    if "--settings" in sys.argv:
        controller.open_settings()

    print("SoundPop ativo.")
    if hotkey_ok:
        print("Atalho: Ctrl+Alt+M")
    print("Saia pelo icone na bandeja ou com Ctrl+C neste terminal.")

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
