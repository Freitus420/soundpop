"""Painel de configuracoes do SoundPop (overlay interno com abas)."""

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QKeySequence
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QKeySequenceEdit,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from mixer_config import PROFILE_SLOTS
from startup import is_enabled as autostart_enabled
from themes import THEME_ORDER
from updater import UpdateChecker, UpdateDownloader

REPO_OWNER = "Freitus420"
REPO_NAME = "soundpop"

THEME_LABEL_KEYS = {
    "wii": "theme_wii",
    "minimal": "theme_minimal",
    "dark": "theme_dark",
    "neon": "theme_neon",
    "classic": "theme_classic",
    "sakura": "theme_sakura",
    "matrix": "theme_matrix",
}
LAYOUT_LABEL_KEYS = {
    "wheel": "layout_wheel",
    "grid": "layout_grid",
    "list": "layout_list",
}
SIZE_LABEL_KEYS = {
    "small": "size_small",
    "medium": "size_medium",
    "large": "size_large",
}
HOTKEY_FIELDS = {
    "toggle": "hotkey",
    "output": "hotkey_output",
}


class SettingsOverlay(QWidget):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self._tab_index = 0
        self._checker = None
        self._checking = False
        self._update_result = None
        self._download_message = ""
        self._downloading = False
        self._downloaded_path = ""
        self._downloader = None
        self._audio_message = ""
        self._profile_message = ""
        self._profile_message_slot = None
        self._apps_message = ""
        self._system_message = ""
        self._open_release_btn = None
        self._download_btn = None
        self._update_status_label = None
        self._download_status_label = None
        self._audio_status_label = None
        self._apps_status_label = None
        self._system_status_label = None
        self._content = None

        self.setObjectName("SoundPopOverlay")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFocusPolicy(Qt.StrongFocus)
        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(16, 14, 16, 14)
        self._root.setSpacing(0)
        self._build(0)

    # ------------------------------------------------------------ helpers
    def _t(self, key, **kwargs):
        return self.app.tr(key, **kwargs)

    def _label(self, text, role=None, wrap=False):
        label = QLabel(text, self._content)
        if role:
            label.setProperty("role", role)
        label.setWordWrap(wrap)
        return label

    def _section(self, text):
        return self._label(text, "section")

    def _hint(self, text, wrap=False):
        return self._label(text, "hint", wrap=wrap)

    def _action_button(self, text, callback, small=False, enabled=True):
        button = QPushButton(text, self._content)
        button.setCursor(Qt.PointingHandCursor)
        button.setEnabled(enabled)
        if small:
            button.setProperty("small", True)
        button.clicked.connect(lambda checked=False: callback())
        return button

    def _choice_holder(self, options, current, on_choose, columns=None):
        holder = QWidget(self._content)
        holder.setAttribute(Qt.WA_TranslucentBackground, True)
        if columns:
            grid = QGridLayout(holder)
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setHorizontalSpacing(6)
            grid.setVerticalSpacing(6)
        else:
            row = QHBoxLayout(holder)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(6)
        for position, (value, text) in enumerate(options):
            button = QPushButton(text, holder)
            button.setCheckable(True)
            button.setAutoExclusive(True)
            button.setChecked(value == current)
            button.setCursor(Qt.PointingHandCursor)
            button.setSizePolicy(
                QSizePolicy.Expanding, QSizePolicy.Fixed
            )
            button.clicked.connect(
                lambda checked=False, v=value: on_choose(v)
            )
            if columns:
                grid.addWidget(button, position // columns, position % columns)
            else:
                row.addWidget(button)
        return holder

    def _choice_row(self, label_text, options, current, on_choose, columns=None):
        holder = QWidget(self._content)
        holder.setAttribute(Qt.WA_TranslucentBackground, True)
        box = QVBoxLayout(holder)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(6)
        box.addWidget(self._hint(label_text))
        box.addWidget(self._choice_holder(options, current, on_choose, columns))
        return holder

    def _page(self, builder):
        page = QWidget()
        page.setObjectName("SoundPopPage")
        page.setAttribute(Qt.WA_TranslucentBackground, True)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)
        builder(layout)
        layout.addStretch(1)

        scroll = QScrollArea()
        scroll.setObjectName("SoundPopScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(page)
        scroll.viewport().setObjectName("SoundPopViewport")
        scroll.viewport().setAutoFillBackground(False)
        return scroll

    # ------------------------------------------------------------ build
    def _build(self, tab_index):
        self.setStyleSheet(self.app.overlay_stylesheet())
        self.setFont(self.app._font(9))
        self._open_release_btn = None
        self._download_btn = None
        self._update_status_label = None
        self._download_status_label = None
        self._audio_status_label = None
        self._apps_status_label = None
        self._system_status_label = None

        content = QWidget(self)
        content.setObjectName("SoundPopContent")
        content.setAttribute(Qt.WA_TranslucentBackground, True)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        header = QHBoxLayout()
        header.setSpacing(8)
        title = QLabel(self._t("settings_title"), content)
        title.setProperty("role", "title")
        header.addWidget(title)
        header.addStretch(1)
        version = QLabel(f"v{self.app.version}", content)
        version.setProperty("role", "hint")
        header.addWidget(version)
        close_btn = QPushButton("✕", content)
        close_btn.setObjectName("SoundPopClose")
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.setFixedSize(32, 28)
        close_btn.clicked.connect(self.app.close_overlay)
        header.addWidget(close_btn)
        layout.addLayout(header)

        tabs = QTabWidget(content)
        tabs.setObjectName("SoundPopTabs")
        tabs.setDocumentMode(True)
        tabs.addTab(self._page(self._build_visual), self._t("tab_visual"))
        tabs.addTab(self._page(self._build_audio), self._t("tab_audio"))
        tabs.addTab(self._page(self._build_system), self._t("tab_system"))
        tabs.addTab(self._page(self._build_profiles), self._t("tab_profiles"))
        tabs.addTab(self._page(self._build_apps), self._t("tab_apps"))
        tab_index = max(0, min(4, int(tab_index)))
        tabs.setCurrentIndex(tab_index)
        tabs.currentChanged.connect(self._on_tab_changed)
        self._tabs = tabs
        layout.addWidget(tabs, 1)

        self._root.addWidget(content)
        self._content = content

    def rebuild(self, tab_index=None):
        if tab_index is not None:
            self._tab_index = int(tab_index)
        old = self._content
        if old is not None:
            self._root.removeWidget(old)
            old.hide()
            old.setParent(None)
            old.deleteLater()
            self._content = None
        self._build(self._tab_index)

    def _on_tab_changed(self, index):
        self._tab_index = index

    def _later_rebuild(self):
        tab = self._tab_index
        QTimer.singleShot(0, lambda: self.rebuild(tab))

    def apply_theme(self):
        self.setStyleSheet(self.app.overlay_stylesheet())

    # ------------------------------------------------------------ visual
    def _build_visual(self, layout):
        theme_options = [
            (key, self._t(THEME_LABEL_KEYS[key])) for key in THEME_ORDER
        ]
        layout.addWidget(self._section(self._t("theme")))
        layout.addWidget(
            self._choice_holder(
                theme_options,
                self.app.config.get("theme"),
                self._choose_theme,
                columns=3,
            )
        )
        layout.addWidget(
            self._choice_row(
                self._t("layout"),
                [
                    (key, self._t(LAYOUT_LABEL_KEYS[key]))
                    for key in ("wheel", "grid", "list")
                ],
                self.app.config.get("layout"),
                self.app.change_layout,
            )
        )
        layout.addWidget(
            self._choice_row(
                self._t("size"),
                [
                    (key, self._t(SIZE_LABEL_KEYS[key]))
                    for key in ("small", "medium", "large")
                ],
                self.app.config.get("size"),
                self.app.change_size,
            )
        )
        layout.addWidget(
            self._choice_row(
                self._t("position"),
                [
                    ("center", self._t("pos_center")),
                    ("top-left", self._t("pos_top_left")),
                    ("top-right", self._t("pos_top_right")),
                    ("bottom-left", self._t("pos_bottom_left")),
                    ("bottom-right", self._t("pos_bottom_right")),
                ],
                self.app.config.get("position"),
                self.app.change_position,
            )
        )

        opacity_holder = QWidget(self._content)
        opacity_holder.setAttribute(Qt.WA_TranslucentBackground, True)
        box = QVBoxLayout(opacity_holder)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(6)
        top = QHBoxLayout()
        top.addWidget(self._hint(self._t("opacity")))
        top.addStretch(1)
        value = int(round(float(self.app.config.get("opacity", 1.0)) * 100))
        opacity_label = QLabel(f"{value}%", opacity_holder)
        opacity_label.setProperty("role", "value")
        top.addWidget(opacity_label)
        box.addLayout(top)
        slider = QSlider(Qt.Horizontal, opacity_holder)
        slider.setRange(55, 100)
        slider.setValue(value)
        slider.setCursor(Qt.PointingHandCursor)
        slider.valueChanged.connect(
            lambda v: self._change_opacity(v, opacity_label)
        )
        box.addWidget(slider)
        layout.addWidget(opacity_holder)

        reduce_box = QCheckBox(self._t("reduce_motion"), self._content)
        reduce_box.setCursor(Qt.PointingHandCursor)
        reduce_box.setChecked(bool(self.app.config.get("reduce_motion", False)))
        reduce_box.toggled.connect(self.app.set_reduce_motion)
        layout.addWidget(reduce_box)

        top_box = QCheckBox(self._t("always_on_top"), self._content)
        top_box.setCursor(Qt.PointingHandCursor)
        top_box.setChecked(bool(self.app.config.get("always_on_top", True)))
        top_box.toggled.connect(self.app.set_always_on_top)
        layout.addWidget(top_box)

    def _change_opacity(self, value, label):
        label.setText(f"{int(value)}%")
        self.app.set_opacity(value / 100.0)

    def _choose_theme(self, key):
        self.app.change_theme(key)
        self._later_rebuild()

    # ------------------------------------------------------------ audio
    def _build_audio(self, layout):
        layout.addWidget(self._section(self._t("audio_output")))
        layout.addWidget(self._hint(self._t("output_hint")))
        devices = self.app.refresh_devices()
        if devices:
            holder = QWidget(self._content)
            holder.setAttribute(Qt.WA_TranslucentBackground, True)
            box = QVBoxLayout(holder)
            box.setContentsMargins(0, 0, 0, 0)
            box.setSpacing(6)
            for device in devices:
                text = device.name
                if device.is_default:
                    text += f"   •  {self._t('default_badge')}"
                button = QPushButton(text, holder)
                button.setCheckable(True)
                button.setAutoExclusive(True)
                button.setChecked(device.is_default)
                button.setCursor(Qt.PointingHandCursor)
                button.clicked.connect(
                    lambda checked=False, dev=device: self._choose_device(dev)
                )
                box.addWidget(button)
            layout.addWidget(holder)
        else:
            layout.addWidget(self._hint(self._t("no_devices")))

        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(
            self._action_button(self._t("switch_next"), self._cycle_device)
        )
        row.addWidget(
            self._action_button(
                self._t("refresh"),
                lambda: self._refresh_devices(clear_message=True),
            )
        )
        row.addWidget(
            self._action_button(self._t("windows_sound"), self._open_windows_sound)
        )
        layout.addLayout(row)

        if self._audio_message:
            self._audio_status_label = self._hint(self._audio_message, wrap=True)
            layout.addWidget(self._audio_status_label)

        self.app.refresh_master_state()
        layout.addSpacing(4)
        layout.addWidget(self._section(self._t("master_volume")))
        layout.addWidget(self._hint(self._t("master_settings_hint"), wrap=True))
        master_card = QFrame(self._content)
        master_card.setObjectName("SoundPopCard")
        master_box = QVBoxLayout(master_card)
        master_box.setContentsMargins(10, 8, 10, 10)
        master_box.setSpacing(8)
        master_top = QHBoxLayout()
        master_top.setSpacing(8)
        master_percent = QLabel(master_card)
        master_percent.setProperty("role", "metric")
        if self.app.master_muted:
            master_percent.setText(self._t("muted_title"))
            master_percent.setProperty("muted", True)
        else:
            master_percent.setText(
                f"{int(round(self.app.master_volume * 100))}%"
            )
        master_top.addWidget(master_percent)
        master_top.addStretch(1)
        mute_master_btn = QPushButton(
            self._t("unmute") if self.app.master_muted else self._t("master_mute"),
            master_card,
        )
        mute_master_btn.setCursor(Qt.PointingHandCursor)
        mute_master_btn.clicked.connect(self._toggle_master_muted)
        master_top.addWidget(mute_master_btn)
        master_box.addLayout(master_top)
        master_slider = QSlider(Qt.Horizontal, master_card)
        master_slider.setRange(0, 100)
        master_slider.setValue(int(round(self.app.master_volume * 100)))
        master_slider.setCursor(Qt.PointingHandCursor)
        master_slider.valueChanged.connect(
            lambda value, label=master_percent: self._master_volume_changed(
                value, label
            )
        )
        master_box.addWidget(master_slider)
        layout.addWidget(master_card)

        layout.addWidget(self._section(self._t("quick_actions")))
        actions = QGridLayout()
        actions.setHorizontalSpacing(6)
        actions.setVerticalSpacing(6)
        mute_text = (
            self._t("unmute_all")
            if self.app.mute_all_active()
            else self._t("mute_all")
        )
        actions.addWidget(
            self._action_button(mute_text, self._toggle_mute_all), 0, 0
        )
        actions.addWidget(
            self._action_button(self._t("reset_all"), self._reset_all), 0, 1
        )
        actions.addWidget(
            self._action_button(
                self._t("end_solo"),
                self._end_solo,
                enabled=self.app.solo_process is not None,
            ),
            1,
            0,
        )
        layout.addLayout(actions)

    def _choose_device(self, device):
        ok, error = self.app.set_output_device(device.id)
        if ok:
            self._audio_message = self._t(
                "device_switched", name=device.short_name
            )
        else:
            self._audio_message = self._t("device_error")
        self._later_rebuild()

    def _cycle_device(self):
        ok, name, error = self.app.cycle_output_device()
        if ok:
            self._audio_message = self._t("device_switched", name=name)
        else:
            self._audio_message = self._t("device_error")
        self._later_rebuild()

    def _refresh_devices(self, clear_message=False):
        self.app.refresh_devices()
        if clear_message:
            self._audio_message = ""
        self._later_rebuild()

    def _open_windows_sound(self):
        QDesktopServices.openUrl(QUrl("ms-settings:sound"))

    def _toggle_mute_all(self):
        self.app.toggle_mute_all()
        self._audio_message = ""
        self._later_rebuild()

    def _toggle_master_muted(self):
        ok, _error = self.app.toggle_master_mute()
        self._audio_message = "" if ok else self._t("master_error")
        self._later_rebuild()

    def _master_volume_changed(self, value, label):
        ok, _error = self.app.change_master_volume(value / 100.0)
        if self.app.master_muted:
            return
        label.setText(f"{int(value)}%")
        if not ok:
            self._audio_message = self._t("master_error")

    def _reset_all(self):
        self.app.reset_all_volumes()
        self._audio_message = ""
        self._later_rebuild()

    def _end_solo(self):
        self.app.end_solo()
        self._audio_message = ""
        self._later_rebuild()

    # ------------------------------------------------------------ system
    def _hotkey_edit(self, kind, layout):
        field = HOTKEY_FIELDS[kind]
        edit = QKeySequenceEdit(self._content)
        edit.setMaximumSequenceLength(1)
        raw = str(self.app.config.get(field, ""))
        sequence = QKeySequence.fromString(raw, QKeySequence.PortableText)
        if sequence.isEmpty():
            sequence = QKeySequence(raw)
        if not sequence.isEmpty():
            edit.setKeySequence(sequence)
        edit.editingFinished.connect(
            lambda e=edit, k=kind: self._hotkey_edited(e, k)
        )
        layout.addWidget(edit)
        layout.addWidget(
            self._hint(
                self._t("hotkey_hint" if kind == "toggle" else "hotkey_output_hint")
            )
        )

    def _build_system(self, layout):
        layout.addWidget(self._section(self._t("hotkey")))
        self._hotkey_edit("toggle", layout)
        layout.addSpacing(4)
        layout.addWidget(self._section(self._t("hotkey_output")))
        self._hotkey_edit("output", layout)
        if self._system_message:
            self._system_status_label = self._hint(self._system_message, wrap=True)
            layout.addWidget(self._system_status_label)

        layout.addSpacing(4)
        autostart_box = QCheckBox(self._t("autostart"), self._content)
        autostart_box.setCursor(Qt.PointingHandCursor)
        autostart_box.setChecked(bool(autostart_enabled()))
        autostart_box.toggled.connect(
            lambda checked: self._autostart_toggled(autostart_box, checked)
        )
        layout.addWidget(autostart_box)

        minimized_box = QCheckBox(
            self._t("start_minimized"), self._content
        )
        minimized_box.setCursor(Qt.PointingHandCursor)
        minimized_box.setChecked(
            bool(self.app.config.get("start_minimized", False))
        )
        minimized_box.toggled.connect(self.app.set_start_minimized)
        layout.addWidget(minimized_box)

        layout.addWidget(
            self._choice_row(
                self._t("language"),
                [
                    ("auto", self._t("lang_auto")),
                    ("pt", self._t("lang_pt")),
                    ("en", self._t("lang_en")),
                ],
                self.app.config.get("language"),
                self._choose_language,
            )
        )

        layout.addWidget(self._section(self._t("updates")))
        status = QLabel(self._update_status_text(), self._content)
        status.setProperty("role", "hint")
        status.setWordWrap(True)
        self._update_status_label = status
        layout.addWidget(status)
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(
            self._action_button(self._t("check_updates"), self._check_updates)
        )
        self._open_release_btn = self._action_button(
            self._t("open_release"), self._open_release
        )
        self._open_release_btn.setVisible(
            bool(self._update_result and self._update_result.get("available"))
        )
        row.addWidget(self._open_release_btn)
        row.addStretch(1)
        layout.addLayout(row)

        auto_box = QCheckBox(self._t("auto_update"), self._content)
        auto_box.setCursor(Qt.PointingHandCursor)
        auto_box.setChecked(bool(self.app.config.get("auto_update", True)))
        auto_box.toggled.connect(self.app.set_auto_update)
        layout.addWidget(auto_box)
        layout.addWidget(self._hint(self._t("auto_update_hint"), wrap=True))

        if self._can_use_download():
            self._download_btn = self._action_button(
                self._download_button_text(), self._download_or_open
            )
            self._download_btn.setEnabled(not self._downloading)
            layout.addWidget(self._download_btn)
        if self._download_message:
            self._download_status_label = self._hint(
                self._download_message, wrap=True
            )
            layout.addWidget(self._download_status_label)

    def _hotkey_edited(self, edit, kind):
        field = HOTKEY_FIELDS[kind]
        old = str(self.app.config.get(field, ""))
        text = edit.keySequence().toString(QKeySequence.PortableText)
        ok, error = self.app.set_hotkey(text, kind=kind)
        if ok:
            self._system_message = ""
            normalized = QKeySequence.fromString(
                str(self.app.config.get(field, "")),
                QKeySequence.PortableText,
            )
            if not normalized.isEmpty():
                edit.setKeySequence(normalized)
        else:
            self._system_message = self._t("hotkey_error")
            old_seq = QKeySequence.fromString(old, QKeySequence.PortableText)
            if not old_seq.isEmpty():
                edit.setKeySequence(old_seq)
        self._later_rebuild()

    def _autostart_toggled(self, box, checked):
        ok, error = self.app.set_autostart(checked)
        if not ok:
            box.blockSignals(True)
            box.setChecked(not checked)
            box.blockSignals(False)
            self._system_message = self._t("autostart_error")
            self._later_rebuild()

    def _choose_language(self, value):
        self.app.set_language(value)
        self._later_rebuild()

    def _update_status_text(self):
        if self._checking:
            return self._t("update_checking")
        result = self._update_result
        if not result:
            return self._t("version_label", version=self.app.version)
        if result.get("available"):
            return self._t(
                "update_available_body", version=result.get("latest", "")
            )
        if result.get("error"):
            return self._t("update_error")
        return self._t("update_none", version=self.app.version)

    def _check_updates(self):
        if self._checking:
            return
        self._checking = True
        self._refresh_update_ui()
        if self._checker is None:
            self._checker = UpdateChecker(
                REPO_OWNER, REPO_NAME, self.app.version, self
            )
            self._checker.finished.connect(self._on_update_result)
        self._checker.check()

    def _on_update_result(self, result):
        self._checking = False
        self._update_result = result
        self._downloaded_path = ""
        self._download_message = ""
        self._downloading = False
        self._later_rebuild()

    def _can_use_download(self):
        result = self._update_result
        if not result or not result.get("available"):
            return False
        return bool(result.get("download_url")) or bool(self._downloaded_path)

    def _download_button_text(self):
        if self._downloaded_path:
            return self._t("open_installer")
        if self._downloading:
            return self._t("downloading_update")
        return self._t("download_update")

    def _download_or_open(self):
        if self._downloaded_path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self._downloaded_path))
            return
        result = self._update_result
        if not result or not result.get("download_url") or self._downloading:
            return
        self._downloading = True
        self._download_message = self._t("downloading_update")
        self._downloader = UpdateDownloader(
            result["download_url"],
            result.get("asset_name") or "SoundPop-Setup.exe",
            self,
        )
        self._downloader.finished.connect(self._on_download_finished)
        self._downloader.failed.connect(self._on_download_failed)
        self._refresh_update_ui()
        self._downloader.start()

    def _on_download_finished(self, path):
        self._downloading = False
        self._downloaded_path = str(path)
        self._download_message = self._t("update_downloaded", path=path)
        self._later_rebuild()

    def _on_download_failed(self, error):
        self._downloading = False
        self._download_message = self._t("download_error")
        self._later_rebuild()

    def _refresh_update_ui(self):
        try:
            if self._update_status_label is not None:
                self._update_status_label.setText(self._update_status_text())
            if self._open_release_btn is not None:
                self._open_release_btn.setVisible(
                    bool(
                        self._update_result
                        and self._update_result.get("available")
                    )
                )
            if self._download_btn is not None:
                self._download_btn.setVisible(self._can_use_download())
                self._download_btn.setText(self._download_button_text())
                self._download_btn.setEnabled(not self._downloading)
            if self._download_status_label is not None:
                self._download_status_label.setText(self._download_message)
        except RuntimeError:
            pass

    def _open_release(self):
        if self._update_result and self._update_result.get("url"):
            QDesktopServices.openUrl(QUrl(self._update_result["url"]))

    # ------------------------------------------------------------ profiles
    def _build_profiles(self, layout):
        layout.addWidget(self._hint(self._t("profiles_hint")))
        profiles = self.app.config.get("profiles", {})
        for slot in PROFILE_SLOTS:
            profile = profiles.get(slot) or {}
            card = QFrame(self._content)
            card.setObjectName("SoundPopCard")
            box = QVBoxLayout(card)
            box.setContentsMargins(10, 8, 10, 8)
            box.setSpacing(6)

            title_row = QHBoxLayout()
            title = QLabel(self._t("profile_slot", slot=slot), card)
            title.setProperty("role", "section")
            title_row.addWidget(title)
            title_row.addStretch(1)
            if self._profile_message and self._profile_message_slot == slot:
                status = QLabel(self._profile_message, card)
                status.setProperty("role", "hint")
                title_row.addWidget(status)
            box.addLayout(title_row)

            name_row = QHBoxLayout()
            name_row.setSpacing(6)
            name_label = QLabel(self._t("profile_name"), card)
            name_label.setProperty("role", "hint")
            name_row.addWidget(name_label)
            name_edit = QLineEdit(card)
            name_edit.setText(
                str(profile.get("name") or self._t("profile_slot", slot=slot))
            )
            name_edit.setMaxLength(40)
            name_row.addWidget(name_edit, 1)
            box.addLayout(name_row)

            button_row = QHBoxLayout()
            button_row.setSpacing(6)
            save_btn = QPushButton(self._t("save_current"), card)
            save_btn.setCursor(Qt.PointingHandCursor)
            save_btn.clicked.connect(
                lambda checked=False, s=slot, e=name_edit: self._save_profile(
                    s, e.text()
                )
            )
            button_row.addWidget(save_btn)
            apply_btn = QPushButton(self._t("apply"), card)
            apply_btn.setCursor(Qt.PointingHandCursor)
            apply_btn.setEnabled(bool(profile))
            apply_btn.clicked.connect(
                lambda checked=False, s=slot: self._apply_profile(s)
            )
            button_row.addWidget(apply_btn)
            button_row.addStretch(1)
            box.addLayout(button_row)

            note = QLabel(card)
            note.setProperty("role", "hint")
            note.setText(self._t("profile_device"))
            box.addWidget(note)
            layout.addWidget(card)

    def _save_profile(self, slot, name):
        self.app.save_profile(slot, name)
        self._profile_message = self._t("saved")
        self._profile_message_slot = slot
        self._later_rebuild()

    def _apply_profile(self, slot):
        ok, count = self.app.apply_profile(slot)
        if ok:
            self._profile_message = self._t("applied", count=count)
        else:
            self._profile_message = self._t("empty_profile")
        self._profile_message_slot = slot
        self._later_rebuild()

    # ------------------------------------------------------------ apps
    def _build_apps(self, layout):
        layout.addWidget(self._hint(self._t("apps_hint")))
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(
            self._action_button(self._t("refresh_apps"), self._refresh_apps)
        )
        row.addWidget(
            self._action_button(self._t("show_all_apps"), self._show_all_apps)
        )
        row.addStretch(1)
        layout.addLayout(row)
        if self._apps_message:
            self._apps_status_label = self._hint(self._apps_message, wrap=True)
            layout.addWidget(self._apps_status_label)

        entries = list(self.app.all_entries)
        if not entries:
            layout.addWidget(self._hint(self._t("empty").replace("\n", " ")))
            return

        favorites = set(self.app.config.get("favorites", []))
        hidden = set(self.app.config.get("hidden", []))
        for entry in entries:
            key = entry.process_name.lower()
            card = QFrame(self._content)
            card.setObjectName("SoundPopCard")
            box = QHBoxLayout(card)
            box.setContentsMargins(8, 6, 8, 6)
            box.setSpacing(8)

            icon_label = QLabel(card)
            if not entry.icon.isNull():
                icon_label.setPixmap(entry.icon.pixmap(20, 20))
            icon_label.setFixedSize(22, 22)
            box.addWidget(icon_label)

            name_label = QLabel(entry.name, card)
            name_label.setProperty("role", "normal")
            name_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            box.addWidget(name_label, 1)

            star = QToolButton(card)
            star.setText("★" if key in favorites else "☆")
            star.setProperty("favorite", key in favorites)
            star.setCursor(Qt.PointingHandCursor)
            star.setToolTip(
                self._t("unfavorite") if key in favorites else self._t("favorite")
            )
            star.clicked.connect(
                lambda checked=False, p=entry.process_name: self._toggle_favorite(
                    p
                )
            )
            box.addWidget(star)

            volume_btn = QPushButton(self._t("reset_volume"), card)
            volume_btn.setProperty("small", True)
            volume_btn.setCursor(Qt.PointingHandCursor)
            volume_btn.clicked.connect(
                lambda checked=False, p=entry.process_name: self._reset_app_volume(
                    p
                )
            )
            box.addWidget(volume_btn)

            show_btn = QPushButton(self._t("show_in_mixer"), card)
            show_btn.setProperty("small", True)
            show_btn.setCheckable(True)
            show_btn.setChecked(key not in hidden)
            show_btn.setCursor(Qt.PointingHandCursor)
            show_btn.setToolTip(
                self._t("hide_from_mixer")
                if key not in hidden
                else self._t("show_in_mixer")
            )
            show_btn.clicked.connect(
                lambda checked=False, p=entry.process_name: self._toggle_hidden(p)
            )
            box.addWidget(show_btn)

            layout.addWidget(card)

    def _toggle_favorite(self, process_name):
        self.app.toggle_favorite(process_name)
        self._apps_message = ""
        self._later_rebuild()

    def _reset_app_volume(self, process_name):
        key = str(process_name).lower()
        index = next(
            (
                i
                for i, entry in enumerate(self.app.entries)
                if entry.process_name.lower() == key
            ),
            -1,
        )
        if index >= 0:
            self.app.reset_entry_volume(index)
        self._apps_message = ""
        self._later_rebuild()

    def _toggle_hidden(self, process_name):
        self.app.toggle_hidden(process_name)
        self._apps_message = ""
        self._later_rebuild()

    def _show_all_apps(self):
        self.app.show_all_apps()
        self._apps_message = ""
        self._later_rebuild()

    def _refresh_apps(self):
        self.app.refresh_entries(force=True)
        self._apps_message = ""
        self._later_rebuild()
