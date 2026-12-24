"""Tab 1: Load student data from a Google Sheet link or local Excel/CSV file."""

from __future__ import annotations

from PySide6.QtCore import Signal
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
    QPushButton,
    QRadioButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.config import DataSourceConfig
from app.data_loader import DataLoadError, SheetData, list_excel_sheets, load_data_source
from app.history_store import HistoryStore


class DataSourceTab(QWidget):
    """Configures and previews Google Sheet / Excel / CSV data source."""

    data_loaded = Signal(object)  # SheetData

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._sheet_data: SheetData | None = None
        self._profile_name: str = "Default"
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(12)

        # Source selector group
        src_group = QGroupBox("1. Data Source (Google Sheet Link or Local Excel/CSV)")
        grid = QGridLayout(src_group)
        grid.setSpacing(10)

        self.radio_gsheet = QRadioButton("Google Sheet Link (Shared: 'Anyone with the link can view')")
        self.radio_local = QRadioButton("Local Excel / CSV File (.xlsx, .csv, .tsv)")
        self.radio_gsheet.setChecked(True)
        self.radio_gsheet.toggled.connect(self._toggle_source_mode)

        mode_row = QHBoxLayout()
        mode_row.addWidget(self.radio_gsheet)
        mode_row.addSpacing(18)
        mode_row.addWidget(self.radio_local)
        mode_row.addStretch()
        grid.addLayout(mode_row, 0, 0, 1, 3)

        self.lbl_gsheet = QLabel("Google Sheet URL:")
        self.edit_gsheet_url = QLineEdit()
        self.edit_gsheet_url.setPlaceholderText("https://docs.google.com/spreadsheets/d/.../edit#gid=0")
        grid.addWidget(self.lbl_gsheet, 1, 0)
        grid.addWidget(self.edit_gsheet_url, 1, 1, 1, 2)

        self.lbl_local = QLabel("Local File Path:")
        self.edit_local_path = QLineEdit()
        self.edit_local_path.setPlaceholderText("Select an .xlsx, .csv, or .tsv file...")
        self.btn_browse = QPushButton("Browse...")
        self.btn_browse.clicked.connect(self._browse_file)
        grid.addWidget(self.lbl_local, 2, 0)
        grid.addWidget(self.edit_local_path, 2, 1)
        grid.addWidget(self.btn_browse, 2, 2)

        self.lbl_sheet_tab = QLabel("Excel Sheet Tab:")
        self.combo_sheet_tab = QComboBox()
        self.combo_sheet_tab.setEditable(True)
        self.combo_sheet_tab.setMinimumWidth(200)
        grid.addWidget(self.lbl_sheet_tab, 3, 0)
        grid.addWidget(self.combo_sheet_tab, 3, 1)

        self.btn_load = QPushButton("Load / Refresh Data")
        self.btn_load.setObjectName("PrimaryBtn")
        self.btn_load.clicked.connect(self.load_now)
        grid.addWidget(self.btn_load, 3, 2)

        root.addWidget(src_group)

        # Row range & tracking options
        opt_group = QGroupBox("2. Row Range & Completion Tracking")
        og = QGridLayout(opt_group)
        og.setSpacing(10)

        og.addWidget(QLabel("Header Row:"), 0, 0)
        self.spin_header = QSpinBox()
        self.spin_header.setRange(1, 50)
        self.spin_header.setValue(1)
        og.addWidget(self.spin_header, 0, 1)

        og.addWidget(QLabel("Start Data Row:"), 0, 2)
        self.spin_start = QSpinBox()
        self.spin_start.setRange(1, 100000)
        self.spin_start.setValue(1)
        og.addWidget(self.spin_start, 0, 3)

        og.addWidget(QLabel("End Data Row (0 = All):"), 0, 4)
        self.spin_end = QSpinBox()
        self.spin_end.setRange(0, 100000)
        self.spin_end.setValue(0)
        og.addWidget(self.spin_end, 0, 5)

        og.addWidget(QLabel("Unique ID / Roll # Column:"), 1, 0)
        self.combo_id_col = QComboBox()
        self.combo_id_col.setEditable(True)
        self.combo_id_col.setPlaceholderText("Optional (used for tracking & photo names)")
        og.addWidget(self.combo_id_col, 1, 1, 1, 2)

        self.chk_skip_completed = QCheckBox("Skip already completed students (resume support)")
        self.chk_skip_completed.setChecked(True)
        og.addWidget(self.chk_skip_completed, 1, 3, 1, 2)

        self.btn_clear_history = QPushButton("Reset Completed History")
        self.btn_clear_history.clicked.connect(self._clear_history)
        og.addWidget(self.btn_clear_history, 1, 5)

        root.addWidget(opt_group)

        # Preview table
        preview_group = QGroupBox("3. Data Preview")
        pv_layout = QVBoxLayout(preview_group)
        header_row = QHBoxLayout()
        self.lbl_status = QLabel("No data loaded yet. Paste a Google Sheet link or browse a file, then click 'Load / Refresh Data'.")
        self.lbl_status.setStyleSheet("color: #475569; font-weight: 500;")
        header_row.addWidget(self.lbl_status)
        header_row.addStretch()
        self.lbl_history_info = QLabel("Completed in history: 0")
        self.lbl_history_info.setStyleSheet("color: #16a34a; font-weight: 600;")
        header_row.addWidget(self.lbl_history_info)
        pv_layout.addLayout(header_row)

        self.table = QTableWidget()
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        pv_layout.addWidget(self.table)

        root.addWidget(preview_group, stretch=1)
        self._toggle_source_mode()

    def _toggle_source_mode(self) -> None:
        is_gs = self.radio_gsheet.isChecked()
        self.lbl_gsheet.setEnabled(is_gs)
        self.edit_gsheet_url.setEnabled(is_gs)
        self.lbl_local.setEnabled(not is_gs)
        self.edit_local_path.setEnabled(not is_gs)
        self.btn_browse.setEnabled(not is_gs)
        self.lbl_sheet_tab.setEnabled(not is_gs)
        self.combo_sheet_tab.setEnabled(not is_gs)

    def _browse_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Student Spreadsheet",
            "",
            "Spreadsheets (*.xlsx *.xlsm *.csv *.tsv);;All Files (*)",
        )
        if not path:
            return
        self.edit_local_path.setText(path)
        self.radio_local.setChecked(True)
        try:
            tabs = list_excel_sheets(path)
            self.combo_sheet_tab.clear()
            self.combo_sheet_tab.addItems(tabs)
        except Exception:
            pass

    def _clear_history(self) -> None:
        hist = HistoryStore(self._profile_name)
        count = hist.completed_count()
        if count == 0:
            QMessageBox.information(self, "History", "No completed records saved for this profile yet.")
            return
        ans = QMessageBox.question(
            self,
            "Reset History",
            f"Clear {count} completed record(s) for profile '{self._profile_name}'?\n"
            "Previously completed rows will be processed again on the next run.",
        )
        if ans == QMessageBox.StandardButton.Yes:
            hist.clear()
            self.refresh_history_label()

    def set_profile_name(self, name: str) -> None:
        self._profile_name = name
        self.refresh_history_label()

    def refresh_history_label(self) -> None:
        count = HistoryStore(self._profile_name).completed_count()
        self.lbl_history_info.setText(f"Completed in history: {count}")

    def apply_config(self, config: DataSourceConfig) -> None:
        if config.source_type == "google_sheet":
            self.radio_gsheet.setChecked(True)
        else:
            self.radio_local.setChecked(True)
        self.edit_gsheet_url.setText(config.google_sheet_url)
        self.edit_local_path.setText(config.local_file_path)
        self.combo_sheet_tab.setCurrentText(config.sheet_name)
        self.spin_header.setValue(config.header_row)
        self.spin_start.setValue(config.start_row)
        self.spin_end.setValue(config.end_row)
        self.combo_id_col.setCurrentText(config.id_column)
        self.chk_skip_completed.setChecked(config.skip_completed)
        self._toggle_source_mode()

    def to_config(self) -> DataSourceConfig:
        return DataSourceConfig(
            source_type="google_sheet" if self.radio_gsheet.isChecked() else "local_file",
            google_sheet_url=self.edit_gsheet_url.text().strip(),
            local_file_path=self.edit_local_path.text().strip(),
            sheet_name=self.combo_sheet_tab.currentText().strip(),
            header_row=self.spin_header.value(),
            start_row=self.spin_start.value(),
            end_row=self.spin_end.value(),
            id_column=self.combo_id_col.currentText().strip(),
            skip_completed=self.chk_skip_completed.isChecked(),
        )

    def load_now(self, silent: bool = False) -> bool:
        cfg = self.to_config()
        try:
            data = load_data_source(cfg)
        except DataLoadError as exc:
            if not silent:
                QMessageBox.warning(self, "Could Not Load Data", str(exc))
            self.lbl_status.setText(f"Error: {exc}")
            return False
        except Exception as exc:
            if not silent:
                QMessageBox.critical(self, "Unexpected Error", str(exc))
            self.lbl_status.setText(f"Error: {exc}")
            return False

        self._sheet_data = data
        self._populate_preview(data)
        self.refresh_history_label()
        self.data_loaded.emit(data)
        return True

    def _populate_preview(self, data: SheetData) -> None:
        current_id = self.combo_id_col.currentText()
        self.combo_id_col.clear()
        self.combo_id_col.addItem("")
        self.combo_id_col.addItems(data.columns)
        if current_id:
            self.combo_id_col.setCurrentText(current_id)

        if data.available_sheets and self.radio_local.isChecked():
            cur_tab = self.combo_sheet_tab.currentText()
            self.combo_sheet_tab.clear()
            self.combo_sheet_tab.addItems(data.available_sheets)
            if cur_tab in data.available_sheets:
                self.combo_sheet_tab.setCurrentText(cur_tab)

        self.table.clear()
        max_preview = min(len(data.rows), 200)
        self.table.setColumnCount(len(data.columns) + 1)
        self.table.setRowCount(max_preview)
        self.table.setHorizontalHeaderLabels(["Row #"] + data.columns)

        for r_idx in range(max_preview):
            row = data.rows[r_idx]
            self.table.setItem(r_idx, 0, QTableWidgetItem(str(r_idx + 1)))
            for c_idx, col_name in enumerate(data.columns, start=1):
                self.table.setItem(r_idx, c_idx, QTableWidgetItem(row.get(col_name, "")))

        self.table.resizeColumnsToContents()
        extra = f" (showing first {max_preview})" if len(data.rows) > max_preview else ""
        self.lbl_status.setText(
            f"Loaded {data.source_label} — {len(data.columns)} columns{extra}."
        )

    def get_sheet_data(self) -> SheetData | None:
        return self._sheet_data
