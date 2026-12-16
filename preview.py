"""Gera imagens PNG do SoundPop com temas, layouts, ondas de audio e configuracoes."""

import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication

from mixer_audio import collect_entries
from mixer_config import Config
from soundpop import SoundPop


def render(
    path,
    theme="wii",
    layout="wheel",
    size="medium",
    hover=-1,
    settings=False,
    active=0.0,
    anim_time=1.6,
):
    cfg = Config()
    cfg.data.update(
        {
            "theme": theme,
            "layout": layout,
            "size": size,
            "position": "center",
        }
    )
    window = SoundPop(cfg)
    window.entries = collect_entries()
    window._apply_theme()
    window._open_anim = 1.0
    window._anim_time = anim_time
    window._resize_and_position()

    if settings:
        window._set_show_settings(True)

    if hover >= 0:
        window.hover_index = hover
        window._hover_anim = {
            i: (1.0 if i == hover else 0.0)
            for i in range(len(window.entries))
        }

    if active > 0.0:
        for index, entry in enumerate(window.entries):
            entry.level = active * (1.0 - 0.18 * (index % 3))
            entry.peak = entry.level

    w, h = window.width(), window.height()
    pixmap = QPixmap(w, h)
    pixmap.fill(Qt.transparent)
    window.render(pixmap)
    pixmap.save(path)
    window.close()
    print(f"salvo {path} ({w}x{h}) apps={len(window.entries)}")


def main():
    app = QApplication(sys.argv)
    render("preview_soundpop.png", "wii", "wheel", "medium", hover=-1, active=0.0)
    render("preview_wii.png", "wii", "wheel", "medium", hover=0, active=0.85)
    render("preview_dark_grid.png", "dark", "grid", "medium", hover=1, active=0.80)
    render("preview_neon.png", "neon", "wheel", "medium", hover=0, active=0.90)
    render("preview_sakura_list.png", "sakura", "list", "medium", hover=2, active=0.85)
    render("preview_matrix.png", "matrix", "wheel", "medium", hover=0, active=0.95, anim_time=2.4)
    render("preview_matrix_list.png", "matrix", "list", "medium", hover=1, active=0.85, anim_time=2.4)
    render("preview_settings.png", "wii", "wheel", "medium", settings=True)
    render("preview_matrix_settings.png", "matrix", "wheel", "medium", settings=True, anim_time=2.4)


if __name__ == "__main__":
    main()
