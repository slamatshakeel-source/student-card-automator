"""Tab 3: White-background offline AI photo settings and interactive Before/After Photo Lab."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.config import PhotoConfig
from app.image_processor import ProcessedPhoto
from app.worker import PhotoTestWorker


def _bytes_to_pixmap(data: bytes | None, max_w: int, max_h: int) -> QPixmap | None:
    if not data:
        return None
    pix = QPixmap()
    if not pix.loadFromData(data):
        return None
    return pix.scaled(max_w, max_h, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)


class PhotoLabTab(QWidget):
    """Configure offline AI background removal and test photos live."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._worker: PhotoTestWorker | None = None
        self._bg_hex = "#FFFFFF"
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(12)

        top = QHBoxLayout()
        top.setSpacing(12)

        # Left column: settings
        cfg_box = QGroupBox("White-Background Photo Settings")
        cg = QGridLayout(cfg_box)
        cg.setSpacing(9)

        self.chk_enabled = QCheckBox("Enable automatic photo download & background processing")
        self.chk_enabled.setChecked(True)
        cg.addWidget(self.chk_enabled, 0, 0, 1, 3)

        cg.addWidget(QLabel("Photo Link Column:"), 1, 0)
        self.combo_photo_col = QComboBox()
        self.combo_photo_col.setEditable(True)
        cg.addWidget(self.combo_photo_col, 1, 1, 1, 2)

        cg.addWidget(QLabel("Removal Engine:"), 2, 0)
        self.combo_engine = QComboBox()
        self.combo_engine.addItem("Offline AI — rembg (Free, Best Quality)", "rembg")
        self.combo_engine.addItem("Fast White Threshold (No AI model needed)", "threshold")
        self.combo_engine.addItem("None (Resize & convert only)", "none")
        cg.addWidget(self.combo_engine, 2, 1, 1, 2)

        cg.addWidget(QLabel("AI Model (rembg):"), 3, 0)
        self.combo_model = QComboBox()
        self.combo_model.addItem("u2netp (Fast & Lightweight)", "u2netp")
        self.combo_model.addItem("u2net (High Accuracy Portraits)", "u2net")
        self.combo_model.addItem("isnet-general-use (Sharp Edges)", "isnet-general-use")
        cg.addWidget(self.combo_model, 3, 1, 1, 2)

        cg.addWidget(QLabel("Background Color:"), 4, 0)
        self.btn_bg_color = QPushButton("#FFFFFF (Pure White)")
        self.btn_bg_color.clicked.connect(self._choose_bg_color)
        cg.addWidget(self.btn_bg_color, 4, 1)
        self.btn_reset_white = QPushButton("Reset White")
        self.btn_reset_white.clicked.connect(lambda: self._set_bg_color("#FFFFFF"))
        cg.addWidget(self.btn_reset_white, 4, 2)

        cg.addWidget(QLabel("Threshold (100-255):"), 5, 0)
        self.spin_threshold = QSpinBox()
        self.spin_threshold.setRange(100, 255)
        self.spin_threshold.setValue(235)
        cg.addWidget(self.spin_threshold, 5, 1)

        self.chk_trim = QCheckBox("Auto-crop around person")
        self.chk_trim.setChecked(True)
        cg.addWidget(self.chk_trim, 5, 2)

        cg.addWidget(QLabel("Size Preset:"), 6, 0)
        self.combo_preset = QComboBox()
        self.combo_preset.addItems([
            "Passport 35×45 mm (413×531 px)",
            "Square ID 600×600 px",
            "US Passport 2×2 in (600×600 px)",
            "ID Badge 300×400 px",
            "Custom",
        ])
        self.combo_preset.currentIndexChanged.connect(self._apply_preset)
        cg.addWidget(self.combo_preset, 6, 1, 1, 2)

        self.chk_resize = QCheckBox("Resize Output:")
        self.chk_resize.setChecked(True)
        cg.addWidget(self.chk_resize, 7, 0)
        dim_row = QHBoxLayout()
        self.spin_w = QSpinBox()
        self.spin_w.setRange(64, 4000)
        self.spin_w.setValue(413)
        self.spin_h = QSpinBox()
        self.spin_h.setRange(64, 4000)
        self.spin_h.setValue(531)
        dim_row.addWidget(self.spin_w)
        dim_row.addWidget(QLabel("×"))
        dim_row.addWidget(self.spin_h)
        dim_row.addWidget(QLabel("px"))
        cg.addLayout(dim_row, 7, 1, 1, 2)

        cg.addWidget(QLabel("Fit Mode / Headroom %:"), 8, 0)
        self.combo_fit = QComboBox()
        self.combo_fit.addItem("Cover (Keep Head Top)", "cover_top")
        self.combo_fit.addItem("Cover (Center)", "cover_center")
        self.combo_fit.addItem("Contain (No Crop)", "contain")
        cg.addWidget(self.combo_fit, 8, 1)
        self.spin_pad = QSpinBox()
        self.spin_pad.setRange(0, 40)
        self.spin_pad.setValue(8)
        self.spin_pad.setSuffix("%")
        cg.addWidget(self.spin_pad, 8, 2)

        cg.addWidget(QLabel("Format / Quality / Max KB:"), 9, 0)
        fmt_row = QHBoxLayout()
        self.combo_fmt = QComboBox()
        self.combo_fmt.addItems(["JPEG", "PNG"])
        self.spin_quality = QSpinBox()
        self.spin_quality.setRange(30, 100)
        self.spin_quality.setValue(92)
        self.spin_quality.setSuffix("%")
        self.spin_max_kb = QSpinBox()
        self.spin_max_kb.setRange(0, 10000)
        self.spin_max_kb.setValue(500)
        self.spin_max_kb.setSuffix(" KB")
        fmt_row.addWidget(self.combo_fmt)
        fmt_row.addWidget(self.spin_quality)
        fmt_row.addWidget(self.spin_max_kb)
        cg.addLayout(fmt_row, 9, 1, 1, 2)

        cg.addWidget(QLabel("Filename Pattern:"), 10, 0)
        self.edit_pattern = QLineEdit("{id}_{name}")
        self.edit_pattern.setToolTip("Supports {row}, {id}, {name}, or any spreadsheet column name in braces.")
        cg.addWidget(self.edit_pattern, 10, 1, 1, 2)

        cg.addWidget(QLabel("Save Folder:"), 11, 0)
        self.edit_save_dir = QLineEdit()
        cg.addWidget(self.edit_save_dir, 11, 1)
        self.btn_browse_dir = QPushButton("Browse...")
        self.btn_browse_dir.clicked.connect(self._browse_save_dir)
        cg.addWidget(self.btn_browse_dir, 11, 2)

        self.chk_keep_orig = QCheckBox("Keep downloaded original photo backup")
        self.chk_required = QCheckBox("Fail student row if photo download/processing fails")
        cg.addWidget(self.chk_keep_orig, 12, 0, 1, 3)
        cg.addWidget(self.chk_required, 13, 0, 1, 3)

        top.addWidget(cfg_box, stretch=5)

        # Right column: interactive Photo Lab preview
        lab_box = QGroupBox("Interactive Photo Lab (Test Single Link or File)")
        lv = QVBoxLayout(lab_box)

        src_row = QHBoxLayout()
        self.edit_test_url = QLineEdit()
        self.edit_test_url.setPlaceholderText("Paste Google Drive link, image URL, or local file path...")
        src_row.addWidget(self.edit_test_url)
        btn_pick_file = QPushButton("File...")
        btn_pick_file.clicked.connect(self._pick_test_file)
        src_row.addWidget(btn_pick_file)
        self.btn_test = QPushButton("Test White BG")
        self.btn_test.setObjectName("PrimaryBtn")
        self.btn_test.clicked.connect(self._run_test)
        src_row.addWidget(self.btn_test)
        lv.addLayout(src_row)

        previews = QHBoxLayout()
        left_p = QVBoxLayout()
        lbl_orig_title = QLabel("Original Photo")
        lbl_orig_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_orig_title.setStyleSheet("font-weight: 600; color: #334155;")
        self.lbl_orig = QLabel("No photo tested yet")
        self.lbl_orig.setObjectName("PhotoBox")
        self.lbl_orig.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_orig.setMinimumSize(210, 270)
        left_p.addWidget(lbl_orig_title)
        left_p.addWidget(self.lbl_orig, stretch=1)

        right_p = QVBoxLayout()
        lbl_proc_title = QLabel("Processed (White Background)")
        lbl_proc_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_proc_title.setStyleSheet("font-weight: 600; color: #16a34a;")
        self.lbl_proc = QLabel("Result will appear here")
        self.lbl_proc.setObjectName("PhotoBox")
        self.lbl_proc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_proc.setMinimumSize(210, 270)
        right_p.addWidget(lbl_proc_title)
        right_p.addWidget(self.lbl_proc, stretch=1)

        previews.addLayout(left_p)
        previews.addLayout(right_p)
        lv.addLayout(previews, stretch=1)

        self.lbl_test_status = QLabel(
            "Tip: First time using Offline AI ('rembg'), it downloads the free ONNX model once (~4-170 MB) and then runs 100% offline."
        )
        self.lbl_test_status.setWordWrap(True)
        self.lbl_test_status.setStyleSheet("color: #475569; font-size: 12px;")
        lv.addWidget(self.lbl_test_status)

        top.addWidget(lab_box, stretch=5)
        root.addLayout(top, stretch=1)

    def _set_bg_color(self, hex_color: str) -> None:
        self._bg_hex = hex_color.upper()
        label = f"{self._bg_hex} (Pure White)" if self._bg_hex == "#FFFFFF" else self._bg_hex
        self.btn_bg_color.setText(label)
        self.btn_bg_color.setStyleSheet(
            f"background-color: {self._bg_hex}; color: #0f172a; border: 1px solid #94a3b8;"
        )

    def _choose_bg_color(self) -> None:
        color = QColorDialog.getColor(QColor(self._bg_hex), self, "Select Photo Background Color")
        if color.isValid():
            self._set_bg_color(color.name())

    def _apply_preset(self, idx: int) -> None:
        presets = {0: (413, 531), 1: (600, 600), 2: (600, 600), 3: (300, 400)}
        if idx in presets:
            w, h = presets[idx]
            self.spin_w.setValue(w)
            self.spin_h.setValue(h)

    def _browse_save_dir(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choose Processed Photos Folder", self.edit_save_dir.text())
        if folder:
            self.edit_save_dir.setText(folder)

    def _pick_test_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Sample Photo",
            "",
            "Images (*.jpg *.jpeg *.png *.webp *.bmp);;All Files (*)",
        )
        if path:
            self.edit_test_url.setText(path)

    def set_columns(self, columns: list[str]) -> None:
        cur = self.combo_photo_col.currentText()
        self.combo_photo_col.clear()
        self.combo_photo_col.addItem("")
        self.combo_photo_col.addItems(columns)
        if cur:
            self.combo_photo_col.setCurrentText(cur)

    def apply_config(self, cfg: PhotoConfig) -> None:
        self.chk_enabled.setChecked(cfg.enabled)
        self.combo_photo_col.setCurrentText(cfg.photo_column)
        idx_e = self.combo_engine.findData(cfg.engine)
        if idx_e >= 0:
            self.combo_engine.setCurrentIndex(idx_e)
        idx_m = self.combo_model.findData(cfg.rembg_model)
        if idx_m >= 0:
            self.combo_model.setCurrentIndex(idx_m)
        self._set_bg_color(cfg.background_color)
        self.spin_threshold.setValue(cfg.white_threshold)
        self.chk_trim.setChecked(cfg.trim_transparent)
        self.chk_resize.setChecked(cfg.resize_enabled)
        self.spin_w.setValue(cfg.output_width)
        self.spin_h.setValue(cfg.output_height)
        idx_f = self.combo_fit.findData(cfg.fit_mode)
        if idx_f >= 0:
            self.combo_fit.setCurrentIndex(idx_f)
        self.spin_pad.setValue(cfg.padding_percent)
        self.combo_fmt.setCurrentText(cfg.output_format.upper())
        self.spin_quality.setValue(cfg.jpeg_quality)
        self.spin_max_kb.setValue(cfg.max_file_size_kb)
        self.edit_pattern.setText(cfg.filename_pattern)
        self.edit_save_dir.setText(cfg.save_dir)
        self.chk_keep_orig.setChecked(cfg.keep_originals)
        self.chk_required.setChecked(cfg.required)

    def to_config(self) -> PhotoConfig:
        return PhotoConfig(
            enabled=self.chk_enabled.isChecked(),
            photo_column=self.combo_photo_col.currentText().strip(),
            engine=str(self.combo_engine.currentData() or "rembg"),
            rembg_model=str(self.combo_model.currentData() or "u2netp"),
            background_color=self._bg_hex,
            white_threshold=self.spin_threshold.value(),
            resize_enabled=self.chk_resize.isChecked(),
            output_width=self.spin_w.value(),
            output_height=self.spin_h.value(),
            fit_mode=str(self.combo_fit.currentData() or "cover_top"),
            trim_transparent=self.chk_trim.isChecked(),
            padding_percent=self.spin_pad.value(),
            output_format=self.combo_fmt.currentText(),
            jpeg_quality=self.spin_quality.value(),
            max_file_size_kb=self.spin_max_kb.value(),
            filename_pattern=self.edit_pattern.text().strip() or "{row}_{id}",
            save_dir=self.edit_save_dir.text().strip(),
            keep_originals=self.chk_keep_orig.isChecked(),
            required=self.chk_required.isChecked(),
        )

    def _run_test(self) -> None:
        src = self.edit_test_url.text().strip()
        if not src:
            QMessageBox.information(self, "Photo Lab", "Enter a Google Drive link, image URL, or pick a local image file.")
            return
        self.btn_test.setEnabled(False)
        self.lbl_test_status.setText("Processing photo...")
        self._worker = PhotoTestWorker(src, self.to_config(), self)
        self._worker.log_signal.connect(lambda m: self.lbl_test_status.setText(m))
        self._worker.done_signal.connect(self._on_test_done)
        self._worker.error_signal.connect(self._on_test_error)
        self._worker.start()

    def _on_test_done(self, res: ProcessedPhoto) -> None:
        self.btn_test.setEnabled(True)
        orig_pix = _bytes_to_pixmap(res.original_bytes, 280, 340)
        proc_pix = _bytes_to_pixmap(res.processed_bytes, 280, 340)
        if orig_pix:
            self.lbl_orig.setPixmap(orig_pix)
        if proc_pix:
            self.lbl_proc.setPixmap(proc_pix)
        kb = len(res.processed_bytes) / 1024.0
        self.lbl_test_status.setText(
            f"Done! Saved {res.output_path} ({res.width}×{res.height}, {kb:.1f} KB, engine: {res.engine_used})."
        )

    def _on_test_error(self, err: str) -> None:
        self.btn_test.setEnabled(True)
        self.lbl_test_status.setText(f"Error: {err}")
        QMessageBox.warning(self, "Photo Test Failed", err)
