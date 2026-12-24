"""Tab 4: Batch Runner Console with Auto & Semi-Auto Review controls, live previews, logs, and export."""

from __future__ import annotations

from datetime import datetime
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.config import Profile
from app.history_store import RunRecord, export_run_report
from app.worker import AutomationWorker


def _pix_from_bytes(data: bytes | None, w: int, h: int) -> QPixmap | None:
    if not data:
        return None
    p = QPixmap()
    if not p.loadFromData(data):
        return None
    return p.scaled(w, h, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)


def _stat_card(title: str, accent: str) -> tuple[QFrame, QLabel]:
    card = QFrame()
    card.setObjectName("StatCard")
    lay = QVBoxLayout(card)
    lay.setContentsMargins(12, 8, 12, 8)
    lay.setSpacing(2)
    lbl_t = QLabel(title)
    lbl_t.setObjectName("StatLabel")
    lbl_v = QLabel("0")
    lbl_v.setObjectName("StatValue")
    lbl_v.setStyleSheet(f"color: {accent}; font-size: 20px; font-weight: 700;")
    lay.addWidget(lbl_t)
    lay.addWidget(lbl_v)
    return card, lbl_v


class RunnerTab(QWidget):
    """Execute automation runs, review entries before save, monitor logs, and export reports."""

    def __init__(
        self,
        get_profile_fn: Callable[[], Profile],
        get_rows_fn: Callable[[], list[dict[str, str]]],
        on_history_changed: Callable[[], None],
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._get_profile = get_profile_fn
        self._get_rows = get_rows_fn
        self._on_history_changed = on_history_changed
        self._worker: AutomationWorker | None = None
        self._records: list[RunRecord] = []
        self._state = "idle"
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(10)

        # Control bar
        ctrl = QFrame()
        ctrl.setObjectName("Card")
        cl = QHBoxLayout(ctrl)
        cl.setContentsMargins(12, 10, 12, 10)
        cl.setSpacing(8)

        self.btn_start = QPushButton("Start Automation")
        self.btn_start.setObjectName("PrimaryBtn")
        self.btn_start.clicked.connect(lambda: self._start_run(None))

        self.btn_retry_failed = QPushButton("Retry Failed")
        self.btn_retry_failed.clicked.connect(self._retry_failed)
        self.btn_retry_failed.setEnabled(False)

        self.btn_pause = QPushButton("Pause")
        self.btn_pause.clicked.connect(self._toggle_pause)
        self.btn_pause.setEnabled(False)

        self.btn_approve = QPushButton("Approve & Save / Continue")
        self.btn_approve.setObjectName("SuccessBtn")
        self.btn_approve.clicked.connect(self._approve_or_continue)
        self.btn_approve.setEnabled(False)

        self.btn_skip = QPushButton("Skip Row")
        self.btn_skip.setObjectName("WarningBtn")
        self.btn_skip.clicked.connect(self._skip_row)
        self.btn_skip.setEnabled(False)

        self.btn_stop = QPushButton("Stop / Close Browser")
        self.btn_stop.setObjectName("DangerBtn")
        self.btn_stop.clicked.connect(self._stop_run)
        self.btn_stop.setEnabled(False)

        self.btn_export = QPushButton("Export Report")
        self.btn_export.clicked.connect(self._export_report)

        for b in (self.btn_start, self.btn_retry_failed, self.btn_pause, self.btn_approve, self.btn_skip, self.btn_stop):
            cl.addWidget(b)
        cl.addStretch()
        cl.addWidget(self.btn_export)
        root.addWidget(ctrl)

        # Progress + stat cards
        stats_row = QHBoxLayout()
        stats_row.setSpacing(10)
        for key, label, color in [
            ("total", "TOTAL IN BATCH", "#0f172a"),
            ("done", "PROCESSED", "#4f46e5"),
            ("ok", "SAVED", "#16a34a"),
            ("fail", "FAILED", "#dc2626"),
            ("skip", "SKIPPED", "#d97706"),
        ]:
            card, val_lbl = _stat_card(label, color)
            setattr(self, f"stat_{key}", val_lbl)
            stats_row.addWidget(card)
        root.addLayout(stats_row)

        self.progress = QProgressBar()
        self.progress.setValue(0)
        self.progress.setFormat("Idle — Ready to start (%p%)")
        root.addWidget(self.progress)

        self.lbl_banner = QLabel("State: Ready. Configure Data Source, Field Mapping, and Photo Lab, then click 'Start Automation'.")
        self.lbl_banner.setStyleSheet(
            "background-color: #e0e7ff; color: #312e81; padding: 8px 12px; border-radius: 6px; font-weight: 600;"
        )
        root.addWidget(self.lbl_banner)

        # Main splitter: top = current student + photo preview, bottom = logs & results
        splitter = QSplitter(Qt.Orientation.Vertical)

        live_widget = QWidget()
        lv = QHBoxLayout(live_widget)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.setSpacing(10)

        student_box = QGroupBox("Current Student Data")
        sv = QVBoxLayout(student_box)
        self.lbl_current_student = QLabel("Waiting to start...")
        self.lbl_current_student.setStyleSheet("font-weight: 700; color: #0f172a;")
        sv.addWidget(self.lbl_current_student)
        self.tbl_student = QTableWidget(0, 2)
        self.tbl_student.setHorizontalHeaderLabels(["Column", "Value"])
        self.tbl_student.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.tbl_student.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tbl_student.setAlternatingRowColors(True)
        self.tbl_student.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        sv.addWidget(self.tbl_student)
        lv.addWidget(student_box, stretch=5)

        photo_box = QGroupBox("Photo Before -> After (White Background)")
        ph = QHBoxLayout(photo_box)
        self.lbl_orig_photo = QLabel("Original")
        self.lbl_orig_photo.setObjectName("PhotoBox")
        self.lbl_orig_photo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_orig_photo.setMinimumSize(170, 200)
        self.lbl_proc_photo = QLabel("White BG")
        self.lbl_proc_photo.setObjectName("PhotoBox")
        self.lbl_proc_photo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_proc_photo.setMinimumSize(170, 200)
        ph.addWidget(self.lbl_orig_photo, stretch=1)
        ph.addWidget(self.lbl_proc_photo, stretch=1)
        lv.addWidget(photo_box, stretch=4)
        splitter.addWidget(live_widget)

        bottom_widget = QWidget()
        bv = QHBoxLayout(bottom_widget)
        bv.setContentsMargins(0, 0, 0, 0)
        bv.setSpacing(10)

        log_box = QGroupBox("Live Activity Log")
        log_l = QVBoxLayout(log_box)
        self.log_console = QPlainTextEdit()
        self.log_console.setObjectName("LogConsole")
        self.log_console.setReadOnly(True)
        log_l.addWidget(self.log_console)
        bv.addWidget(log_box, stretch=5)

        res_box = QGroupBox("Run Results")
        res_l = QVBoxLayout(res_box)
        self.tbl_results = QTableWidget(0, 5)
        self.tbl_results.setHorizontalHeaderLabels(["Row", "ID", "Student", "Status", "Message"])
        self.tbl_results.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.tbl_results.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.tbl_results.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        self.tbl_results.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.tbl_results.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.tbl_results.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tbl_results.setAlternatingRowColors(True)
        res_l.addWidget(self.tbl_results)
        bv.addWidget(res_box, stretch=5)
        splitter.addWidget(bottom_widget)

        splitter.setSizes([280, 260])
        root.addWidget(splitter, stretch=1)

    def _start_run(self, only_rows: set[int] | None) -> None:
        if self._worker and self._worker.isRunning():
            return
        rows = self._get_rows()
        if not rows:
            QMessageBox.information(self, "No Data", "Load your Google Sheet or Excel/CSV file in the Data Source tab first.")
            return
        profile = self._get_profile()
        if not profile.portal.portal_url.strip():
            QMessageBox.information(self, "No Portal URL", "Enter your target Portal URL in the Field Mapping tab first.")
            return

        if only_rows is None:
            self._records = []
            self.tbl_results.setRowCount(0)
            self.log_console.clear()

        self._worker = AutomationWorker(profile, rows, only_row_numbers=only_rows, parent=self)
        self._worker.log_signal.connect(self._append_log)
        self._worker.progress_signal.connect(self._update_progress)
        self._worker.state_signal.connect(self._update_state)
        self._worker.row_preview_signal.connect(self._update_preview)
        self._worker.record_signal.connect(self._append_record)
        self._worker.finished_summary_signal.connect(self._on_finished)
        self._worker.start()

    def _retry_failed(self) -> None:
        failed_rows = {r.row_number for r in self._records if r.status == "failed"}
        if not failed_rows:
            QMessageBox.information(self, "Retry Failed", "No failed rows to retry.")
            return
        self._append_log("info", f"Retrying {len(failed_rows)} failed row(s): {sorted(failed_rows)}")
        self._start_run(failed_rows)

    def _toggle_pause(self) -> None:
        if not self._worker:
            return
        if self._state == "paused":
            self._worker.request_resume()
            self.btn_pause.setText("Pause")
        else:
            self._worker.request_pause()
            self.btn_pause.setText("Resume")

    def _approve_or_continue(self) -> None:
        if not self._worker:
            return
        if self._state == "waiting_login":
            self._worker.request_resume()
        else:
            self._worker.request_approve_save()

    def _skip_row(self) -> None:
        if self._worker:
            self._worker.request_skip_row()

    def _stop_run(self) -> None:
        if self._worker:
            self._worker.request_stop()

    def _update_state(self, state: str) -> None:
        self._state = state
        is_active = state in ("running", "paused", "waiting_login", "waiting_review")
        self.btn_start.setEnabled(not is_active)
        self.btn_stop.setEnabled(is_active)
        self.btn_pause.setEnabled(state in ("running", "paused"))
        self.btn_approve.setEnabled(state in ("waiting_login", "waiting_review"))
        self.btn_skip.setEnabled(state == "waiting_review")
        if state != "paused":
            self.btn_pause.setText("Pause")

        banners = {
            "running": ("#dcfce7", "#14532d", "State: Running — automating portal data entry..."),
            "paused": ("#fef3c7", "#78350f", "State: Paused — click 'Resume' to continue."),
            "waiting_login": (
                "#dbeafe",
                "#1e3a8a",
                "Action Needed: Log in to the portal in the browser window, then click 'Approve & Save / Continue'.",
            ),
            "waiting_review": (
                "#fef9c3",
                "#713f12",
                "Action Needed: Review the filled form in the browser, then click 'Approve & Save / Continue' or 'Skip Row'.",
            ),
            "finished": ("#e0e7ff", "#312e81", "State: Finished. Review results below or export a CSV/Excel report."),
        }
        bg, fg, text = banners.get(state, ("#e0e7ff", "#312e81", f"State: {state}"))
        self.lbl_banner.setText(text)
        self.lbl_banner.setStyleSheet(
            f"background-color: {bg}; color: {fg}; padding: 8px 12px; border-radius: 6px; font-weight: 600;"
        )

    def _update_progress(self, done: int, total: int, ok: int, fail: int, skip: int) -> None:
        self.stat_total.setText(str(total))
        self.stat_done.setText(str(done))
        self.stat_ok.setText(str(ok))
        self.stat_fail.setText(str(fail))
        self.stat_skip.setText(str(skip))
        pct = int((done / total) * 100) if total > 0 else 0
        self.progress.setValue(pct)
        self.progress.setFormat(f"{done} / {total} processed ({pct}%)")

    def _update_preview(self, row_num: int, row_id: str, row_dict: dict, orig_bytes, proc_bytes) -> None:
        self.lbl_current_student.setText(f"Row #{row_num}  |  ID: {row_id}")
        self.tbl_student.setRowCount(len(row_dict))
        for i, (k, v) in enumerate(row_dict.items()):
            self.tbl_student.setItem(i, 0, QTableWidgetItem(str(k)))
            self.tbl_student.setItem(i, 1, QTableWidgetItem(str(v)))

        if orig_bytes is not None:
            pix_o = _pix_from_bytes(orig_bytes, 210, 230)
            if pix_o:
                self.lbl_orig_photo.setPixmap(pix_o)
        else:
            self.lbl_orig_photo.clear()
            self.lbl_orig_photo.setText("Original")

        if proc_bytes is not None:
            pix_p = _pix_from_bytes(proc_bytes, 210, 230)
            if pix_p:
                self.lbl_proc_photo.setPixmap(pix_p)
        else:
            self.lbl_proc_photo.clear()
            self.lbl_proc_photo.setText("White BG")

    def _append_log(self, level: str, msg: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        tag = level.upper()
        self.log_console.appendPlainText(f"[{stamp}] [{tag}] {msg}")
        self.log_console.verticalScrollBar().setValue(self.log_console.verticalScrollBar().maximum())

    def _append_record(self, rec: RunRecord) -> None:
        self._records.append(rec)
        r = self.tbl_results.rowCount()
        self.tbl_results.insertRow(r)
        self.tbl_results.setItem(r, 0, QTableWidgetItem(str(rec.row_number)))
        self.tbl_results.setItem(r, 1, QTableWidgetItem(rec.row_id))
        self.tbl_results.setItem(r, 2, QTableWidgetItem(rec.student_name))
        status_item = QTableWidgetItem(rec.status.upper())
        color_map = {
            "success": QColor("#16a34a"),
            "failed": QColor("#dc2626"),
            "skipped": QColor("#d97706"),
        }
        status_item.setForeground(color_map.get(rec.status, QColor("#0f172a")))
        self.tbl_results.setItem(r, 3, status_item)
        self.tbl_results.setItem(r, 4, QTableWidgetItem(rec.message))
        self.tbl_results.scrollToBottom()

    def _on_finished(self, _records: list[RunRecord]) -> None:
        has_failed = any(r.status == "failed" for r in self._records)
        self.btn_retry_failed.setEnabled(has_failed)
        self._on_history_changed()

    def _export_report(self) -> None:
        if not self._records:
            QMessageBox.information(self, "Export Report", "No run results to export yet.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Run Report",
            f"student_card_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx",
            "Excel Workbook (*.xlsx);;CSV File (*.csv)",
        )
        if not path:
            return
        profile = self._get_profile()
        out = export_run_report(self._records, profile.name, path)
        QMessageBox.information(self, "Report Saved", f"Saved run report to:\n{out}")
