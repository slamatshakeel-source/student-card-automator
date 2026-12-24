"""Qt background workers for batch automation and interactive selector picking."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QThread, Signal

from app.browser_engine import BrowserEngine
from app.config import Profile
from app.data_loader import get_row_identifier, slice_rows
from app.history_store import HistoryStore, RunRecord
from app.image_processor import ProcessedPhoto, download_and_process_photo


class AutomationWorker(QThread):
    """Runs the full Google Sheet -> White-BG Photo -> Portal Entry pipeline off the UI thread."""

    log_signal = Signal(str, str)  # (level, message)
    progress_signal = Signal(int, int, int, int, int)  # (done, total, ok, fail, skip)
    state_signal = Signal(str)  # "idle" | "running" | "waiting_login" | "waiting_review" | "paused" | "finished"
    row_preview_signal = Signal(int, str, dict, object, object)  # (row_num, row_id, row_dict, orig_bytes, proc_bytes)
    record_signal = Signal(object)  # RunRecord
    finished_summary_signal = Signal(list)  # list[RunRecord]

    def __init__(
        self,
        profile: Profile,
        rows: list[dict[str, str]],
        only_row_numbers: set[int] | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.profile = profile
        self.rows = rows
        self.only_row_numbers = only_row_numbers

        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._action_event = threading.Event()
        self._pending_action = ""  # "continue" | "approve" | "skip" | "stop"
        self.records: list[RunRecord] = []

    def request_pause(self) -> None:
        self._pause_event.set()
        self.state_signal.emit("paused")
        self.log_signal.emit("warn", "Paused. Click Resume to continue.")

    def request_resume(self) -> None:
        self._pause_event.clear()
        self._pending_action = "continue"
        self._action_event.set()
        self.state_signal.emit("running")

    def request_approve_save(self) -> None:
        self._pending_action = "approve"
        self._action_event.set()

    def request_skip_row(self) -> None:
        self._pending_action = "skip"
        self._action_event.set()

    def request_stop(self) -> None:
        self._stop_event.set()
        self._pause_event.clear()
        self._pending_action = "stop"
        self._action_event.set()

    def _wait_if_paused(self) -> bool:
        """Return False if stop requested while paused."""
        while self._pause_event.is_set() and not self._stop_event.is_set():
            time.sleep(0.15)
        return not self._stop_event.is_set()

    def _wait_for_user_action(self, state: str, prompt: str) -> str:
        """Wait for user to click Resume/Approve/Skip/Stop in GUI."""
        self._pending_action = ""
        self._action_event.clear()
        self.state_signal.emit(state)
        self.log_signal.emit("info", prompt)
        while not self._action_event.is_set() and not self._stop_event.is_set():
            time.sleep(0.1)
        if self._stop_event.is_set():
            return "stop"
        self.state_signal.emit("running")
        return self._pending_action

    def run(self) -> None:
        self.records = []
        history = HistoryStore(self.profile.name)
        items = slice_rows(
            self.rows,
            start_row=self.profile.data_source.start_row,
            end_row=self.profile.data_source.end_row,
        )
        if self.only_row_numbers is not None:
            items = [(rn, rd) for rn, rd in items if rn in self.only_row_numbers]

        total = len(items)
        ok_count = 0
        fail_count = 0
        skip_count = 0
        done_count = 0

        if total == 0:
            self.log_signal.emit("warn", "No rows match the current range/filter.")
            self.state_signal.emit("finished")
            self.finished_summary_signal.emit(self.records)
            return

        self.state_signal.emit("running")
        self.progress_signal.emit(0, total, 0, 0, 0)
        self.log_signal.emit("info", f"Starting batch for {total} student(s) using profile '{self.profile.name}'.")

        engine = BrowserEngine(
            self.profile.portal,
            log_fn=lambda msg: self.log_signal.emit("info", msg),
        )

        try:
            engine.start()
            if self.profile.portal.require_manual_login:
                action = self._wait_for_user_action(
                    "waiting_login",
                    self.profile.portal.login_prompt_text
                    or "Log in to the portal in the browser window, then click Resume / Continue.",
                )
                if action == "stop":
                    self.log_signal.emit("warn", "Stopped by user before processing rows.")
                    return

            processed_in_browser = 0
            for row_num, row in items:
                if self._stop_event.is_set() or not self._wait_if_paused():
                    self.log_signal.emit("warn", "Batch stopped by user.")
                    break

                row_id = get_row_identifier(row_num, row, self.profile.data_source.id_column)
                student_name = (
                    row.get("Full Name")
                    or row.get("Name")
                    or row.get("Student Name")
                    or row_id
                )

                if self.profile.data_source.skip_completed and history.is_completed(row_id):
                    skip_count += 1
                    done_count += 1
                    rec = RunRecord(row_num, row_id, student_name, "skipped", "Already completed earlier.")
                    self.records.append(rec)
                    self.record_signal.emit(rec)
                    self.log_signal.emit("warn", f"Row {row_num} ({student_name}): skipped (already completed).")
                    self.progress_signal.emit(done_count, total, ok_count, fail_count, skip_count)
                    continue

                self.log_signal.emit("info", f"--- Row {row_num} / {row_id}: {student_name} ---")
                self.row_preview_signal.emit(row_num, row_id, dict(row), None, None)

                # Step 1: Download & process white-background photo
                photo_result: ProcessedPhoto | None = None
                photo_error: str | None = None
                photo_col = self.profile.photo.photo_column.strip()
                if self.profile.photo.enabled and photo_col:
                    photo_source = row.get(photo_col, "").strip()
                    if photo_source:
                        try:
                            photo_result = download_and_process_photo(
                                photo_source,
                                self.profile.photo,
                                row_number=row_num,
                                row_id=row_id,
                                row_data=row,
                                log_fn=lambda m: self.log_signal.emit("info", m),
                            )
                            self.row_preview_signal.emit(
                                row_num,
                                row_id,
                                dict(row),
                                photo_result.original_bytes,
                                photo_result.processed_bytes,
                            )
                        except Exception as exc:
                            photo_error = str(exc)
                            self.log_signal.emit("error", f"Photo error (Row {row_num}): {photo_error}")
                    elif self.profile.photo.required:
                        photo_error = f"Photo link is empty in column '{photo_col}'."

                if photo_error and self.profile.photo.required:
                    fail_count += 1
                    done_count += 1
                    rec = RunRecord(row_num, row_id, student_name, "failed", f"Photo failed: {photo_error}")
                    self.records.append(rec)
                    history.mark(rec)
                    self.record_signal.emit(rec)
                    self.progress_signal.emit(done_count, total, ok_count, fail_count, skip_count)
                    continue

                # Step 2: Fill portal form with retries
                retries = self.profile.portal.max_retries
                success = False
                last_error = ""
                photo_path: Path | None = photo_result.output_path if photo_result else None

                for attempt in range(retries + 1):
                    if self._stop_event.is_set() or not self._wait_if_paused():
                        break
                    try:
                        engine.prepare_for_row(processed_in_browser)
                        engine.fill_row(self.profile.mappings, row, photo_path)

                        # Semi-auto / Review-Before-Save mode
                        if self.profile.portal.entry_mode == "review_before_save":
                            action = self._wait_for_user_action(
                                "waiting_review",
                                f"Row {row_num} ({student_name}) filled. Review in browser, then click 'Approve & Save' or 'Skip Row'.",
                            )
                            if action == "stop":
                                self._stop_event.set()
                                break
                            if action == "skip":
                                skip_count += 1
                                done_count += 1
                                rec = RunRecord(
                                    row_num,
                                    row_id,
                                    student_name,
                                    "skipped",
                                    "Skipped during review.",
                                    str(photo_path or ""),
                                )
                                self.records.append(rec)
                                self.record_signal.emit(rec)
                                self.progress_signal.emit(done_count, total, ok_count, fail_count, skip_count)
                                success = True  # Handled explicitly
                                processed_in_browser += 1
                                break

                        engine.click_save()
                        ok_count += 1
                        done_count += 1
                        processed_in_browser += 1
                        rec = RunRecord(
                            row_num,
                            row_id,
                            student_name,
                            "success",
                            "Saved to portal.",
                            str(photo_path or ""),
                        )
                        self.records.append(rec)
                        history.mark(rec)
                        self.record_signal.emit(rec)
                        self.log_signal.emit("success", f"Saved Row {row_num} ({student_name}) successfully.")
                        self.progress_signal.emit(done_count, total, ok_count, fail_count, skip_count)
                        success = True
                        break
                    except Exception as exc:
                        last_error = str(exc)
                        self.log_signal.emit(
                            "warn",
                            f"Attempt {attempt + 1}/{retries + 1} failed for Row {row_num}: {last_error}",
                        )
                        if attempt < retries and not self._stop_event.is_set():
                            time.sleep(0.8)

                if self._stop_event.is_set():
                    break

                if not success:
                    fail_count += 1
                    done_count += 1
                    rec = RunRecord(
                        row_num,
                        row_id,
                        student_name,
                        "failed",
                        last_error or "Unknown error.",
                        str(photo_path or ""),
                    )
                    self.records.append(rec)
                    history.mark(rec)
                    self.record_signal.emit(rec)
                    self.log_signal.emit("error", f"Failed Row {row_num} ({student_name}): {last_error}")
                    self.progress_signal.emit(done_count, total, ok_count, fail_count, skip_count)

        except Exception as exc:
            self.log_signal.emit("error", f"Fatal automation error: {exc}")
        finally:
            if not self.profile.portal.keep_browser_open or self._stop_event.is_set():
                engine.stop()
            else:
                # Keep browser visible briefly? Actually Playwright thread stops after return,
                # so stop cleanly to avoid zombie handles. Wait for user click if requested.
                if not self._stop_event.is_set():
                    self._wait_for_user_action(
                        "waiting_review",
                        "Batch complete! Browser is kept open so you can verify. Click 'Stop / Close Browser' when done.",
                    )
                engine.stop()

            self.state_signal.emit("finished")
            self.finished_summary_signal.emit(self.records)


class SelectorPickerWorker(QThread):
    """Launches portal in a visible browser window and captures one clicked element's CSS selector."""

    picked_signal = Signal(str)
    error_signal = Signal(str)
    status_signal = Signal(str)

    def __init__(self, portal_config, parent=None) -> None:
        super().__init__(parent)
        self.portal_config = portal_config

    def run(self) -> None:
        engine = BrowserEngine(self.portal_config, log_fn=lambda m: self.status_signal.emit(m))
        try:
            self.status_signal.emit("Opening portal for interactive selector picking...")
            selector = engine.pick_selector_interactive(timeout_sec=120)
            self.picked_signal.emit(selector)
        except Exception as exc:
            self.error_signal.emit(str(exc))
        finally:
            engine.stop()


class PhotoTestWorker(QThread):
    """Runs single-photo download + background removal preview in the Photo Lab tab."""

    done_signal = Signal(object)  # ProcessedPhoto
    error_signal = Signal(str)
    log_signal = Signal(str)

    def __init__(self, source: str, photo_config, parent=None) -> None:
        super().__init__(parent)
        self.source = source
        self.photo_config = photo_config

    def run(self) -> None:
        try:
            res = download_and_process_photo(
                self.source,
                self.photo_config,
                row_number=1,
                row_id="preview",
                row_data={"Full Name": "test_preview"},
                log_fn=lambda m: self.log_signal.emit(m),
            )
            self.done_signal.emit(res)
        except Exception as exc:
            self.error_signal.emit(str(exc))
