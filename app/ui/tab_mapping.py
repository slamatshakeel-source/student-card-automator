"""Tab 2: Portal URL, Save/Review actions, and customizable Field Mapping editor."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.config import FIELD_TYPES, FieldMapping, PortalConfig
from app.worker import SelectorPickerWorker


class MappingTab(QWidget):
    """Customize portal URL, login/save actions, and column-to-selector mappings."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._sheet_columns: list[str] = []
        self._picker_worker: SelectorPickerWorker | None = None
        self._portal_extra: dict = {}
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(12)

        # Portal config group
        portal_box = QGroupBox("1. Target Portal & Save Workflow")
        pg = QGridLayout(portal_box)
        pg.setSpacing(9)

        pg.addWidget(QLabel("Portal URL:"), 0, 0)
        self.edit_portal_url = QLineEdit()
        self.edit_portal_url.setPlaceholderText("https://your-portal.example.com/student-entry")
        pg.addWidget(self.edit_portal_url, 0, 1, 1, 3)

        self.chk_new_tab = QCheckBox("Open portal in a new tab")
        self.chk_new_tab.setChecked(True)
        pg.addWidget(self.chk_new_tab, 0, 4)

        pg.addWidget(QLabel("Save Mode:"), 1, 0)
        self.combo_entry_mode = QComboBox()
        self.combo_entry_mode.addItem("Semi-Auto (Fill form & wait for my review before Save)", "review_before_save")
        self.combo_entry_mode.addItem("Full Auto (Fill form & click Save automatically)", "auto")
        pg.addWidget(self.combo_entry_mode, 1, 1, 1, 2)

        self.chk_manual_login = QCheckBox("Pause at start for manual portal login")
        pg.addWidget(self.chk_manual_login, 1, 3, 1, 2)

        pg.addWidget(QLabel("New Entry Btn Selector:"), 2, 0)
        self.edit_new_entry_sel = QLineEdit()
        self.edit_new_entry_sel.setPlaceholderText("Optional (clicked before next student, e.g. #btn-new-entry)")
        pg.addWidget(self.edit_new_entry_sel, 2, 1)
        btn_pick_new = QPushButton("Pick")
        btn_pick_new.clicked.connect(lambda: self._start_picker_for_line(self.edit_new_entry_sel))
        pg.addWidget(btn_pick_new, 2, 2)

        pg.addWidget(QLabel("Save / Submit Selector:"), 2, 3)
        save_row = QHBoxLayout()
        self.edit_save_sel = QLineEdit()
        self.edit_save_sel.setPlaceholderText("e.g. #btn-save or button[type='submit']")
        btn_pick_save = QPushButton("Pick")
        btn_pick_save.clicked.connect(lambda: self._start_picker_for_line(self.edit_save_sel))
        save_row.addWidget(self.edit_save_sel)
        save_row.addWidget(btn_pick_save)
        pg.addLayout(save_row, 2, 4)

        pg.addWidget(QLabel("After Save Action:"), 3, 0)
        self.combo_post_save = QComboBox()
        self.combo_post_save.addItem("Wait briefly (portal resets itself)", "wait")
        self.combo_post_save.addItem("Click 'New Entry' button", "click_new_entry")
        self.combo_post_save.addItem("Reload portal URL", "reload_portal")
        self.combo_post_save.addItem("Do nothing", "none")
        pg.addWidget(self.combo_post_save, 3, 1)

        pg.addWidget(QLabel("Confirm Selector (opt):"), 3, 2)
        self.edit_success_sel = QLineEdit()
        self.edit_success_sel.setPlaceholderText("e.g. #status-toast")
        pg.addWidget(self.edit_success_sel, 3, 3)
        self.edit_success_text = QLineEdit()
        self.edit_success_text.setPlaceholderText("Confirm text (e.g. saved)")
        pg.addWidget(self.edit_success_text, 3, 4)

        root.addWidget(portal_box)

        # Mapping table group
        map_box = QGroupBox("2. Customizable Field Mapping (Sheet Column -> Portal Field)")
        mv = QVBoxLayout(map_box)

        help_lbl = QLabel(
            "Selectors support CSS (#id, [name='x'], .class), xpath=..., label=..., placeholder=..., or text=... "
            "Select any row and click 'Pick Selector on Portal' to click directly on the real website field."
        )
        help_lbl.setWordWrap(True)
        help_lbl.setStyleSheet("color: #475569; font-size: 12px;")
        mv.addWidget(help_lbl)

        toolbar = QHBoxLayout()
        btn_add = QPushButton("+ Add Field")
        btn_add.setObjectName("PrimaryBtn")
        btn_add.clicked.connect(lambda: self._add_row())
        btn_dup = QPushButton("Duplicate")
        btn_dup.clicked.connect(self._duplicate_row)
        btn_up = QPushButton("Move Up")
        btn_up.clicked.connect(lambda: self._move_row(-1))
        btn_down = QPushButton("Move Down")
        btn_down.clicked.connect(lambda: self._move_row(1))
        btn_del = QPushButton("Delete")
        btn_del.setObjectName("DangerBtn")
        btn_del.clicked.connect(self._delete_row)
        btn_auto = QPushButton("Auto-Map Loaded Columns")
        btn_auto.clicked.connect(self._auto_map_columns)
        self.btn_pick_row = QPushButton("Pick Selector on Portal")
        self.btn_pick_row.setObjectName("SuccessBtn")
        self.btn_pick_row.clicked.connect(self._start_picker_for_selected_row)

        for b in (btn_add, btn_dup, btn_up, btn_down, btn_del, btn_auto):
            toolbar.addWidget(b)
        toolbar.addStretch()
        toolbar.addWidget(self.btn_pick_row)
        mv.addLayout(toolbar)

        self.table = QTableWidget(0, 9)
        self.table.setHorizontalHeaderLabels([
            "On",
            "Sheet Column",
            "Field Type",
            "Portal Selector",
            "Default / Fixed Value",
            "Clear",
            "Paste",
            "Delay ms",
            "Notes",
        ])
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(6, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(7, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(8, QHeaderView.ResizeMode.Interactive)
        self.table.setColumnWidth(1, 150)
        self.table.setColumnWidth(4, 140)
        self.table.setColumnWidth(8, 150)
        mv.addWidget(self.table, stretch=1)

        self.lbl_picker_status = QLabel("")
        self.lbl_picker_status.setStyleSheet("color: #4f46e5; font-weight: 600;")
        mv.addWidget(self.lbl_picker_status)

        root.addWidget(map_box, stretch=1)

    def _make_checkbox_widget(self, checked: bool) -> QWidget:
        holder = QWidget()
        layout = QHBoxLayout(holder)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cb = QCheckBox()
        cb.setChecked(checked)
        layout.addWidget(cb)
        return holder

    @staticmethod
    def _get_checkbox_state(widget: QWidget | None) -> bool:
        if widget is None:
            return False
        cb = widget.findChild(QCheckBox)
        return bool(cb and cb.isChecked())

    def _add_row(self, mapping: FieldMapping | None = None, insert_at: int | None = None) -> int:
        m = mapping or FieldMapping()
        r = self.table.rowCount() if insert_at is None else insert_at
        self.table.insertRow(r)

        self.table.setCellWidget(r, 0, self._make_checkbox_widget(m.enabled))

        col_combo = QComboBox()
        col_combo.setEditable(True)
        col_combo.addItem("")
        col_combo.addItems(self._sheet_columns)
        col_combo.setCurrentText(m.sheet_column)
        self.table.setCellWidget(r, 1, col_combo)

        type_combo = QComboBox()
        type_combo.addItems(FIELD_TYPES)
        type_combo.setCurrentText(m.field_type if m.field_type in FIELD_TYPES else "text")
        self.table.setCellWidget(r, 2, type_combo)

        self.table.setItem(r, 3, QTableWidgetItem(m.selector))
        self.table.setItem(r, 4, QTableWidgetItem(m.default_value))
        self.table.setCellWidget(r, 5, self._make_checkbox_widget(m.clear_first))
        self.table.setCellWidget(r, 6, self._make_checkbox_widget(m.use_paste))

        delay_spin = QSpinBox()
        delay_spin.setRange(0, 30000)
        delay_spin.setValue(m.delay_ms)
        self.table.setCellWidget(r, 7, delay_spin)

        self.table.setItem(r, 8, QTableWidgetItem(m.notes))
        return r

    def _row_to_mapping(self, r: int) -> FieldMapping:
        col_combo = self.table.cellWidget(r, 1)
        type_combo = self.table.cellWidget(r, 2)
        delay_spin = self.table.cellWidget(r, 7)
        sel_item = self.table.item(r, 3)
        def_item = self.table.item(r, 4)
        note_item = self.table.item(r, 8)
        return FieldMapping(
            enabled=self._get_checkbox_state(self.table.cellWidget(r, 0)),
            sheet_column=col_combo.currentText().strip() if isinstance(col_combo, QComboBox) else "",
            field_type=type_combo.currentText().strip() if isinstance(type_combo, QComboBox) else "text",
            selector=sel_item.text().strip() if sel_item else "",
            default_value=def_item.text() if def_item else "",
            clear_first=self._get_checkbox_state(self.table.cellWidget(r, 5)),
            use_paste=self._get_checkbox_state(self.table.cellWidget(r, 6)),
            delay_ms=delay_spin.value() if isinstance(delay_spin, QSpinBox) else 100,
            notes=note_item.text() if note_item else "",
        )

    def _duplicate_row(self) -> None:
        r = self.table.currentRow()
        if r < 0:
            return
        m = self._row_to_mapping(r)
        new_r = self._add_row(m, insert_at=r + 1)
        self.table.selectRow(new_r)

    def _delete_row(self) -> None:
        r = self.table.currentRow()
        if r >= 0:
            self.table.removeRow(r)

    def _move_row(self, direction: int) -> None:
        r = self.table.currentRow()
        target = r + direction
        if r < 0 or target < 0 or target >= self.table.rowCount():
            return
        m = self._row_to_mapping(r)
        self.table.removeRow(r)
        new_r = self._add_row(m, insert_at=target)
        self.table.selectRow(new_r)

    def _auto_map_columns(self) -> None:
        if not self._sheet_columns:
            QMessageBox.information(self, "Auto-Map", "Load a Google Sheet or Excel/CSV file in Tab 1 first.")
            return
        existing = {self._row_to_mapping(r).sheet_column for r in range(self.table.rowCount())}
        added = 0
        for col in self._sheet_columns:
            if col in existing:
                continue
            low = col.lower()
            ftype = "text"
            if any(k in low for k in ("photo", "image", "pic", "picture", "avatar")):
                ftype = "photo_upload"
            elif "date" in low or "dob" in low:
                ftype = "date"
            elif "address" in low or "note" in low or "remark" in low:
                ftype = "textarea"
            slug = low.replace(" ", "_").replace("-", "_")
            self._add_row(FieldMapping(True, col, ftype, f"#{slug}", "", True, False, 100, "Auto-added"))
            added += 1
        QMessageBox.information(
            self,
            "Auto-Map Complete",
            f"Added {added} new mapping row(s). Use 'Pick Selector on Portal' to match each real portal field.",
        )

    def _build_temp_portal_config(self) -> PortalConfig:
        cfg = PortalConfig(
            portal_url=self.edit_portal_url.text().strip(),
            open_in_new_tab=self.chk_new_tab.isChecked(),
            browser_channel=self._portal_extra.get("browser_channel", "auto"),
            user_data_dir=self._portal_extra.get("user_data_dir", ""),
            field_timeout_ms=int(self._portal_extra.get("field_timeout_ms", 10000)),
            headless=False,
        )
        return cfg

    def _start_picker_for_line(self, target_edit: QLineEdit) -> None:
        url = self.edit_portal_url.text().strip()
        if not url:
            QMessageBox.information(self, "Pick Selector", "Enter your Portal URL first.")
            return
        self._launch_picker(lambda sel: target_edit.setText(sel))

    def _start_picker_for_selected_row(self) -> None:
        r = self.table.currentRow()
        if r < 0:
            QMessageBox.information(self, "Pick Selector", "Click a row in the mapping table first.")
            return
        url = self.edit_portal_url.text().strip()
        if not url:
            QMessageBox.information(self, "Pick Selector", "Enter your Portal URL first.")
            return

        def _apply(sel: str) -> None:
            self.table.setItem(r, 3, QTableWidgetItem(sel))

        self._launch_picker(_apply)

    def _launch_picker(self, on_picked) -> None:
        if self._picker_worker and self._picker_worker.isRunning():
            QMessageBox.information(self, "Picker Active", "Finish clicking in the open browser window first.")
            return
        self.btn_pick_row.setEnabled(False)
        self.lbl_picker_status.setText("Launching browser... hover & click the target element (ESC to cancel).")
        self._picker_worker = SelectorPickerWorker(self._build_temp_portal_config(), self)
        self._picker_worker.status_signal.connect(lambda s: self.lbl_picker_status.setText(s))

        def _done(selector: str) -> None:
            self.btn_pick_row.setEnabled(True)
            if selector:
                on_picked(selector)
                self.lbl_picker_status.setText(f"Captured selector: {selector}")
            else:
                self.lbl_picker_status.setText("Selector picking canceled.")

        def _err(err: str) -> None:
            self.btn_pick_row.setEnabled(True)
            self.lbl_picker_status.setText(f"Picker error: {err}")
            QMessageBox.warning(self, "Selector Picker Error", err)

        self._picker_worker.picked_signal.connect(_done)
        self._picker_worker.error_signal.connect(_err)
        self._picker_worker.start()

    def set_columns(self, columns: list[str]) -> None:
        self._sheet_columns = list(columns)
        for r in range(self.table.rowCount()):
            combo = self.table.cellWidget(r, 1)
            if isinstance(combo, QComboBox):
                cur = combo.currentText()
                combo.clear()
                combo.addItem("")
                combo.addItems(self._sheet_columns)
                combo.setCurrentText(cur)

    def apply_portal_and_mappings(self, portal: PortalConfig, mappings: list[FieldMapping]) -> None:
        self._portal_extra = {
            "browser_channel": portal.browser_channel,
            "user_data_dir": portal.user_data_dir,
            "field_timeout_ms": portal.field_timeout_ms,
        }
        self.edit_portal_url.setText(portal.portal_url)
        self.chk_new_tab.setChecked(portal.open_in_new_tab)
        idx_mode = self.combo_entry_mode.findData(portal.entry_mode)
        if idx_mode >= 0:
            self.combo_entry_mode.setCurrentIndex(idx_mode)
        self.chk_manual_login.setChecked(portal.require_manual_login)
        self.edit_new_entry_sel.setText(portal.new_entry_button_selector)
        self.edit_save_sel.setText(portal.save_button_selector)
        idx_post = self.combo_post_save.findData(portal.post_save_action)
        if idx_post >= 0:
            self.combo_post_save.setCurrentIndex(idx_post)
        self.edit_success_sel.setText(portal.success_selector)
        self.edit_success_text.setText(portal.success_text)

        self.table.setRowCount(0)
        for m in mappings:
            self._add_row(m)

    def write_portal_fields(self, portal: PortalConfig) -> PortalConfig:
        portal.portal_url = self.edit_portal_url.text().strip()
        portal.open_in_new_tab = self.chk_new_tab.isChecked()
        portal.entry_mode = str(self.combo_entry_mode.currentData() or "review_before_save")
        portal.require_manual_login = self.chk_manual_login.isChecked()
        portal.new_entry_button_selector = self.edit_new_entry_sel.text().strip()
        portal.save_button_selector = self.edit_save_sel.text().strip()
        portal.post_save_action = str(self.combo_post_save.currentData() or "wait")
        portal.success_selector = self.edit_success_sel.text().strip()
        portal.success_text = self.edit_success_text.text().strip()
        return portal

    def to_mappings(self) -> list[FieldMapping]:
        return [self._row_to_mapping(r) for r in range(self.table.rowCount())]
