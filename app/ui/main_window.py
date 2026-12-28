"""Main desktop window coordinating profiles and all five workflow tabs."""

from __future__ import annotations

import copy
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStatusBar,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app import __app_name__, __version__
from app.config import (
    PROFILES_DIR,
    Profile,
    create_default_sample_profile,
    ensure_dirs,
    list_profile_paths,
    load_profile,
    save_profile,
)
from app.data_loader import SheetData
from app.ui.tab_data_source import DataSourceTab
from app.ui.tab_mapping import MappingTab
from app.ui.tab_photo_lab import PhotoLabTab
from app.ui.tab_runner import RunnerTab
from app.ui.tab_settings import SettingsTab


class MainWindow(QMainWindow):
    """Primary window for Student Card Data Entry Automator."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{__app_name__} v{__version__}")
        self.resize(1280, 820)
        self.setMinimumSize(1024, 680)

        self._current_profile_path: Path | None = None
        self._current_profile: Profile = create_default_sample_profile()

        self._build_ui()
        self._init_profiles()

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Top profile header bar
        topbar = QFrame()
        topbar.setObjectName("TopBar")
        tb = QHBoxLayout(topbar)
        tb.setContentsMargins(16, 10, 16, 10)
        tb.setSpacing(10)

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        lbl_title = QLabel(__app_name__)
        lbl_title.setObjectName("AppTitle")
        lbl_sub = QLabel("Google Sheet / Excel -> Offline AI White-Background Photo -> Customizable Portal Data Entry")
        lbl_sub.setObjectName("AppSubtitle")
        title_col.addWidget(lbl_title)
        title_col.addWidget(lbl_sub)
        tb.addLayout(title_col)
        tb.addStretch()

        tb.addWidget(QLabel("Profile:"))
        self.combo_profile = QComboBox()
        self.combo_profile.setMinimumWidth(220)
        self.combo_profile.currentIndexChanged.connect(self._on_profile_selected)
        tb.addWidget(self.combo_profile)

        btn_new = QPushButton("New")
        btn_new.clicked.connect(self._new_profile)
        btn_save = QPushButton("Save Profile")
        btn_save.setObjectName("PrimaryBtn")
        btn_save.clicked.connect(self._save_current_profile)
        btn_import = QPushButton("Import JSON")
        btn_import.clicked.connect(self._import_profile)
        btn_export = QPushButton("Export JSON")
        btn_export.clicked.connect(self._export_profile)

        for b in (btn_new, btn_save, btn_import, btn_export):
            tb.addWidget(b)

        main_layout.addWidget(topbar)

        # Tabs container
        content = QWidget()
        cv = QVBoxLayout(content)
        cv.setContentsMargins(12, 12, 12, 8)

        self.tabs = QTabWidget()
        self.tab_data = DataSourceTab()
        self.tab_mapping = MappingTab()
        self.tab_photo = PhotoLabTab()
        self.tab_runner = RunnerTab(
            get_profile_fn=self.collect_profile,
            get_rows_fn=lambda: self.tab_data.get_sheet_data().rows if self.tab_data.get_sheet_data() else [],
            on_history_changed=self.tab_data.refresh_history_label,
        )
        self.tab_settings = SettingsTab(
            get_profile_fn=self.collect_profile,
            apply_profile_fn=self.apply_profile,
        )

        self.tab_data.data_loaded.connect(self._on_data_loaded)

        self.tabs.addTab(self.tab_data, "1. Data Source")
        self.tabs.addTab(self.tab_mapping, "2. Field Mapping & Portal")
        self.tabs.addTab(self.tab_photo, "3. Photo Lab (White BG)")
        self.tabs.addTab(self.tab_runner, "4. Run Automation")
        self.tabs.addTab(self.tab_settings, "5. Advanced Settings")
        self.tabs.currentChanged.connect(self._on_tab_changed)

        cv.addWidget(self.tabs)
        main_layout.addWidget(content, stretch=1)

        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("Ready. Select or customize a profile and load your student data.")

    def _init_profiles(self) -> None:
        ensure_dirs()
        paths = list_profile_paths()
        if not paths:
            default_profile = create_default_sample_profile()
            save_profile(default_profile, PROFILES_DIR / "default_student_card.json")
            paths = list_profile_paths()

        self._reload_profile_combo(paths, select_index=0)

    def _reload_profile_combo(self, paths: list[Path], select_path: Path | None = None, select_index: int = 0) -> None:
        self.combo_profile.blockSignals(True)
        self.combo_profile.clear()
        chosen_idx = select_index
        for idx, p in enumerate(paths):
            try:
                name = load_profile(p).name
            except Exception:
                name = p.stem
            self.combo_profile.addItem(name, str(p))
            if select_path and p.resolve() == select_path.resolve():
                chosen_idx = idx
        if self.combo_profile.count() > 0:
            self.combo_profile.setCurrentIndex(max(0, min(chosen_idx, self.combo_profile.count() - 1)))
        self.combo_profile.blockSignals(False)
        self._load_selected_profile()

    def _load_selected_profile(self) -> None:
        data = self.combo_profile.currentData()
        if not data:
            return
        path = Path(data)
        try:
            profile = load_profile(path)
        except Exception as exc:
            QMessageBox.warning(self, "Profile Error", f"Could not load profile {path.name}:\n{exc}")
            return
        self._current_profile_path = path
        self.apply_profile(profile)
        self.status_bar.showMessage(f"Loaded profile: {profile.name} ({path.name})")

    def _on_profile_selected(self, _index: int) -> None:
        self._load_selected_profile()

    def _on_data_loaded(self, sheet_data: SheetData) -> None:
        self.tab_mapping.set_columns(sheet_data.columns)
        self.tab_photo.set_columns(sheet_data.columns)
        self.status_bar.showMessage(
            f"Data ready: {sheet_data.source_label} — {len(sheet_data.columns)} columns synced to Mapping & Photo Lab."
        )

    def _on_tab_changed(self, idx: int) -> None:
        if idx == 4:
            self.tab_settings.refresh_json()

    def apply_profile(self, profile: Profile) -> None:
        self._current_profile = profile
        self.tab_data.set_profile_name(profile.name)
        self.tab_data.apply_config(profile.data_source)
        self.tab_mapping.apply_portal_and_mappings(profile.portal, profile.mappings)
        self.tab_photo.apply_config(profile.photo)
        self.tab_settings.apply_portal_settings(profile.portal)
        self.tab_settings.refresh_json()

    def collect_profile(self) -> Profile:
        portal = copy.deepcopy(self._current_profile.portal)
        portal = self.tab_mapping.write_portal_fields(portal)
        portal = self.tab_settings.write_portal_settings(portal)
        return Profile(
            name=self._current_profile.name,
            description=self._current_profile.description,
            data_source=self.tab_data.to_config(),
            photo=self.tab_photo.to_config(),
            portal=portal,
            mappings=self.tab_mapping.to_mappings(),
        )

    def _new_profile(self) -> None:
        name, ok = QInputDialog.getText(self, "New Profile", "Enter a name for the new customizable profile:")
        if not ok or not name.strip():
            return
        profile = create_default_sample_profile()
        profile.name = name.strip()
        profile.description = f"Custom profile: {profile.name}"
        saved_path = save_profile(profile)
        self._reload_profile_combo(list_profile_paths(), select_path=saved_path)

    def _save_current_profile(self) -> None:
        profile = self.collect_profile()
        saved_path = save_profile(profile, self._current_profile_path)
        self._current_profile_path = saved_path
        self._reload_profile_combo(list_profile_paths(), select_path=saved_path)
        self.status_bar.showMessage(f"Saved profile to {saved_path}")

    def _import_profile(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import Profile JSON", "", "JSON Files (*.json)")
        if not path:
            return
        try:
            profile = load_profile(path)
        except Exception as exc:
            QMessageBox.warning(self, "Import Failed", str(exc))
            return
        saved_path = save_profile(profile)
        self._reload_profile_combo(list_profile_paths(), select_path=saved_path)

    def _export_profile(self) -> None:
        profile = self.collect_profile()
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Profile JSON",
            f"{profile.name.lower().replace(' ', '_')}.json",
            "JSON Files (*.json)",
        )
        if not path:
            return
        out = save_profile(profile, path)
        QMessageBox.information(self, "Profile Exported", f"Exported profile to:\n{out}")

    def closeEvent(self, event) -> None:
        # Stop any active background worker cleanly
        if self.tab_runner._worker and self.tab_runner._worker.isRunning():
            ans = QMessageBox.question(
                self,
                "Automation Running",
                "An automation run is currently active. Stop it and close the app?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if ans != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.tab_runner._worker.request_stop()
            self.tab_runner._worker.wait(5000)
        event.accept()
