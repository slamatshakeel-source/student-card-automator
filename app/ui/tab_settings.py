"""Tab 5: Browser engine settings, delays, retries, login persistence, and raw JSON editor."""

from __future__ import annotations

from typing import Callable

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.config import PortalConfig, Profile


class SettingsTab(QWidget):
    """Advanced customization for browser choice, timing, login sessions, and JSON profile."""

    def __init__(
        self,
        get_profile_fn: Callable[[], Profile],
        apply_profile_fn: Callable[[Profile], None],
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._get_profile = get_profile_fn
        self._apply_profile = apply_profile_fn
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(12)

        browser_box = QGroupBox("Browser & Timing Settings")
        bg = QGridLayout(browser_box)
        bg.setSpacing(9)

        bg.addWidget(QLabel("Browser:"), 0, 0)
        self.combo_browser = QComboBox()
        self.combo_browser.addItem("Auto (Chrome -> Edge -> Chromium)", "auto")
        self.combo_browser.addItem("Google Chrome", "chrome")
        self.combo_browser.addItem("Microsoft Edge", "msedge")
        self.combo_browser.addItem("Playwright Chromium", "chromium")
        bg.addWidget(self.combo_browser, 0, 1)

        bg.addWidget(QLabel("Field Timeout (ms):"), 0, 2)
        self.spin_timeout = QSpinBox()
        self.spin_timeout.setRange(1000, 120000)
        self.spin_timeout.setSingleStep(1000)
        self.spin_timeout.setValue(10000)
        bg.addWidget(self.spin_timeout, 0, 3)

        bg.addWidget(QLabel("Step Delay (ms):"), 1, 0)
        self.spin_step_delay = QSpinBox()
        self.spin_step_delay.setRange(0, 15000)
        self.spin_step_delay.setValue(150)
        bg.addWidget(self.spin_step_delay, 1, 1)

        bg.addWidget(QLabel("Post-Save Wait (ms):"), 1, 2)
        self.spin_post_wait = QSpinBox()
        self.spin_post_wait.setRange(0, 30000)
        self.spin_post_wait.setValue(1200)
        bg.addWidget(self.spin_post_wait, 1, 3)

        bg.addWidget(QLabel("Max Retries per Student:"), 2, 0)
        self.spin_retries = QSpinBox()
        self.spin_retries.setRange(0, 10)
        self.spin_retries.setValue(2)
        bg.addWidget(self.spin_retries, 2, 1)

        self.chk_headless = QCheckBox("Run headless (hidden browser)")
        self.chk_keep_open = QCheckBox("Keep browser open after batch finishes")
        self.chk_keep_open.setChecked(True)
        bg.addWidget(self.chk_headless, 2, 2)
        bg.addWidget(self.chk_keep_open, 2, 3)

        bg.addWidget(QLabel("Persistent Browser Profile Folder:"), 3, 0)
        self.edit_user_data = QLineEdit()
        self.edit_user_data.setPlaceholderText("Optional folder — remembers portal login & cookies across runs")
        bg.addWidget(self.edit_user_data, 3, 1, 1, 2)
        btn_browse = QPushButton("Browse...")
        btn_browse.clicked.connect(self._browse_user_data)
        bg.addWidget(btn_browse, 3, 3)

        bg.addWidget(QLabel("Login Prompt Message:"), 4, 0)
        self.edit_login_prompt = QLineEdit()
        bg.addWidget(self.edit_login_prompt, 4, 1, 1, 3)

        root.addWidget(browser_box)

        # Raw JSON editor
        json_box = QGroupBox("Advanced Profile JSON (Full Customization)")
        jv = QVBoxLayout(json_box)
        jbar = QHBoxLayout()
        info = QLabel("Edit any setting, mapping, selector, or default directly as JSON and click Apply.")
        info.setStyleSheet("color: #475569; font-size: 12px;")
        jbar.addWidget(info)
        jbar.addStretch()
        btn_refresh = QPushButton("Refresh JSON from UI")
        btn_refresh.clicked.connect(self.refresh_json)
        btn_apply = QPushButton("Apply JSON to App")
        btn_apply.setObjectName("PrimaryBtn")
        btn_apply.clicked.connect(self._apply_json)
        jbar.addWidget(btn_refresh)
        jbar.addWidget(btn_apply)
        jv.addLayout(jbar)

        self.json_editor = QPlainTextEdit()
        self.json_editor.setStyleSheet(
            "font-family: 'Consolas', 'Cascadia Mono', monospace; font-size: 12px;"
        )
        jv.addWidget(self.json_editor, stretch=1)
        root.addWidget(json_box, stretch=1)

    def _browse_user_data(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choose Browser Profile Folder")
        if folder:
            self.edit_user_data.setText(folder)

    def apply_portal_settings(self, portal: PortalConfig) -> None:
        idx = self.combo_browser.findData(portal.browser_channel)
        if idx >= 0:
            self.combo_browser.setCurrentIndex(idx)
        self.spin_timeout.setValue(portal.field_timeout_ms)
        self.spin_step_delay.setValue(portal.step_delay_ms)
        self.spin_post_wait.setValue(portal.post_save_wait_ms)
        self.spin_retries.setValue(portal.max_retries)
        self.chk_headless.setChecked(portal.headless)
        self.chk_keep_open.setChecked(portal.keep_browser_open)
        self.edit_user_data.setText(portal.user_data_dir)
        self.edit_login_prompt.setText(portal.login_prompt_text)

    def write_portal_settings(self, portal: PortalConfig) -> PortalConfig:
        portal.browser_channel = str(self.combo_browser.currentData() or "auto")
        portal.field_timeout_ms = self.spin_timeout.value()
        portal.step_delay_ms = self.spin_step_delay.value()
        portal.post_save_wait_ms = self.spin_post_wait.value()
        portal.max_retries = self.spin_retries.value()
        portal.headless = self.chk_headless.isChecked()
        portal.keep_browser_open = self.chk_keep_open.isChecked()
        portal.user_data_dir = self.edit_user_data.text().strip()
        portal.login_prompt_text = self.edit_login_prompt.text().strip()
        return portal

    def refresh_json(self) -> None:
        self.json_editor.setPlainText(self._get_profile().to_json(indent=2))

    def _apply_json(self) -> None:
        try:
            updated = Profile.from_json(self.json_editor.toPlainText())
        except Exception as exc:
            QMessageBox.warning(self, "Invalid JSON", f"Could not parse profile JSON:\n{exc}")
            return
        self._apply_profile(updated)
        QMessageBox.information(self, "Profile Updated", f"Applied JSON settings for '{updated.name}'.")
