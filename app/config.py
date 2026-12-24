"""Profile and configuration management for customizable automation workflows."""

from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


def get_base_dir() -> Path:
    """Return writable app base directory (handles PyInstaller frozen exe)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_resource_dir() -> Path:
    """Return read-only bundled resource directory (handles PyInstaller _MEIPASS)."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent.parent


PROFILES_DIR = get_base_dir() / "profiles"
OUTPUT_DIR = get_base_dir() / "output"
REPORTS_DIR = OUTPUT_DIR / "reports"
PHOTOS_DIR = OUTPUT_DIR / "photos"
HISTORY_DIR = OUTPUT_DIR / "history"


FIELD_TYPES = [
    "text",
    "textarea",
    "select_label",
    "select_value",
    "date",
    "checkbox",
    "radio",
    "photo_upload",
    "file_upload",
    "click",
    "fixed_value",
    "wait_ms",
]


@dataclass
class FieldMapping:
    """Single customizable mapping from a sheet column (or fixed value) to a portal element."""

    enabled: bool = True
    sheet_column: str = ""
    field_type: str = "text"
    selector: str = ""
    default_value: str = ""
    clear_first: bool = True
    use_paste: bool = False
    delay_ms: int = 100
    notes: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FieldMapping":
        return cls(
            enabled=bool(data.get("enabled", True)),
            sheet_column=str(data.get("sheet_column", "")),
            field_type=str(data.get("field_type", "text")),
            selector=str(data.get("selector", "")),
            default_value=str(data.get("default_value", "")),
            clear_first=bool(data.get("clear_first", True)),
            use_paste=bool(data.get("use_paste", False)),
            delay_ms=int(data.get("delay_ms", 100)),
            notes=str(data.get("notes", "")),
        )


@dataclass
class DataSourceConfig:
    """Configuration for Google Sheet URL or local Excel/CSV file."""

    source_type: str = "google_sheet"  # "google_sheet" | "local_file"
    google_sheet_url: str = ""
    local_file_path: str = ""
    sheet_name: str = ""  # Excel sheet tab name (optional)
    header_row: int = 1  # 1-indexed header row
    start_row: int = 1  # 1-indexed data row (after header)
    end_row: int = 0  # 0 = all rows
    id_column: str = ""  # Optional unique student ID/roll number column for tracking & photo naming
    skip_completed: bool = True

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "DataSourceConfig":
        return cls(
            source_type=str(data.get("source_type", "google_sheet")),
            google_sheet_url=str(data.get("google_sheet_url", "")),
            local_file_path=str(data.get("local_file_path", "")),
            sheet_name=str(data.get("sheet_name", "")),
            header_row=max(1, int(data.get("header_row", 1))),
            start_row=max(1, int(data.get("start_row", 1))),
            end_row=max(0, int(data.get("end_row", 0))),
            id_column=str(data.get("id_column", "")),
            skip_completed=bool(data.get("skip_completed", True)),
        )


@dataclass
class PhotoConfig:
    """Offline AI white-background photo processing settings."""

    enabled: bool = True
    photo_column: str = "Photo"
    engine: str = "rembg"  # "rembg" | "threshold" | "none"
    rembg_model: str = "u2netp"  # "u2netp" (fast) | "u2net" (accurate) | "isnet-general-use"
    background_color: str = "#FFFFFF"
    white_threshold: int = 235  # Used when engine == "threshold"
    resize_enabled: bool = True
    output_width: int = 413  # ~35mm @ 300 DPI (passport style)
    output_height: int = 531  # ~45mm @ 300 DPI (passport style)
    fit_mode: str = "cover_top"  # "cover_top" | "cover_center" | "contain"
    trim_transparent: bool = True
    padding_percent: int = 8  # Extra headroom/margin when trimming
    output_format: str = "JPEG"  # "JPEG" | "PNG"
    jpeg_quality: int = 92
    max_file_size_kb: int = 500  # 0 = no limit
    filename_pattern: str = "{row}_{id}"
    save_dir: str = str(PHOTOS_DIR)
    keep_originals: bool = False
    download_timeout_sec: int = 30
    required: bool = False  # If True, missing/failed photo marks row as Failed

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PhotoConfig":
        return cls(
            enabled=bool(data.get("enabled", True)),
            photo_column=str(data.get("photo_column", "Photo")),
            engine=str(data.get("engine", "rembg")),
            rembg_model=str(data.get("rembg_model", "u2netp")),
            background_color=str(data.get("background_color", "#FFFFFF")),
            white_threshold=max(100, min(255, int(data.get("white_threshold", 235)))),
            resize_enabled=bool(data.get("resize_enabled", True)),
            output_width=max(64, int(data.get("output_width", 413))),
            output_height=max(64, int(data.get("output_height", 531))),
            fit_mode=str(data.get("fit_mode", "cover_top")),
            trim_transparent=bool(data.get("trim_transparent", True)),
            padding_percent=max(0, min(40, int(data.get("padding_percent", 8)))),
            output_format=str(data.get("output_format", "JPEG")).upper(),
            jpeg_quality=max(30, min(100, int(data.get("jpeg_quality", 92)))),
            max_file_size_kb=max(0, int(data.get("max_file_size_kb", 500))),
            filename_pattern=str(data.get("filename_pattern", "{row}_{id}")),
            save_dir=str(data.get("save_dir", str(PHOTOS_DIR))),
            keep_originals=bool(data.get("keep_originals", False)),
            download_timeout_sec=max(5, int(data.get("download_timeout_sec", 30))),
            required=bool(data.get("required", False)),
        )


@dataclass
class PortalConfig:
    """Portal URL, actions, timing, and save mode."""

    portal_url: str = ""
    open_in_new_tab: bool = True
    require_manual_login: bool = False
    login_prompt_text: str = "Please log in to the portal in the browser window, then click Resume/Start."
    entry_mode: str = "auto"  # "auto" | "review_before_save"
    new_entry_button_selector: str = ""  # Clicked before each student (optional)
    save_button_selector: str = "button[type='submit']"
    success_text: str = ""  # Optional text confirmation after save
    success_selector: str = ""  # Optional CSS selector confirming save
    post_save_action: str = "wait"  # "wait" | "reload_portal" | "click_new_entry" | "none"
    post_save_wait_ms: int = 1200
    field_timeout_ms: int = 10000
    step_delay_ms: int = 150
    max_retries: int = 2
    browser_channel: str = "auto"  # "auto" | "chrome" | "msedge" | "chromium"
    headless: bool = False
    keep_browser_open: bool = True
    user_data_dir: str = ""  # Optional persistent browser profile dir (keeps login session!)
    window_width: int = 1366
    window_height: int = 860

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PortalConfig":
        return cls(
            portal_url=str(data.get("portal_url", "")),
            open_in_new_tab=bool(data.get("open_in_new_tab", True)),
            require_manual_login=bool(data.get("require_manual_login", False)),
            login_prompt_text=str(
                data.get(
                    "login_prompt_text",
                    "Please log in to the portal in the browser window, then click Resume/Start.",
                )
            ),
            entry_mode=str(data.get("entry_mode", "auto")),
            new_entry_button_selector=str(data.get("new_entry_button_selector", "")),
            save_button_selector=str(data.get("save_button_selector", "button[type='submit']")),
            success_text=str(data.get("success_text", "")),
            success_selector=str(data.get("success_selector", "")),
            post_save_action=str(data.get("post_save_action", "wait")),
            post_save_wait_ms=max(0, int(data.get("post_save_wait_ms", 1200))),
            field_timeout_ms=max(1000, int(data.get("field_timeout_ms", 10000))),
            step_delay_ms=max(0, int(data.get("step_delay_ms", 150))),
            max_retries=max(0, int(data.get("max_retries", 2))),
            browser_channel=str(data.get("browser_channel", "auto")),
            headless=bool(data.get("headless", False)),
            keep_browser_open=bool(data.get("keep_browser_open", True)),
            user_data_dir=str(data.get("user_data_dir", "")),
            window_width=max(640, int(data.get("window_width", 1366))),
            window_height=max(480, int(data.get("window_height", 860))),
        )


@dataclass
class Profile:
    """Complete customizable workflow profile saved as JSON."""

    name: str = "Default Student Card Profile"
    description: str = "Customizable profile for student card portal data entry."
    data_source: DataSourceConfig = field(default_factory=DataSourceConfig)
    photo: PhotoConfig = field(default_factory=PhotoConfig)
    portal: PortalConfig = field(default_factory=PortalConfig)
    mappings: list[FieldMapping] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Profile":
        mappings = [FieldMapping.from_dict(m) for m in data.get("mappings", [])]
        return cls(
            name=str(data.get("name", "Untitled Profile")),
            description=str(data.get("description", "")),
            data_source=DataSourceConfig.from_dict(data.get("data_source", {})),
            photo=PhotoConfig.from_dict(data.get("photo", {})),
            portal=PortalConfig.from_dict(data.get("portal", {})),
            mappings=mappings,
        )

    @classmethod
    def from_json(cls, raw: str) -> "Profile":
        return cls.from_dict(json.loads(raw))


def sanitize_filename(name: str) -> str:
    """Convert an arbitrary profile or student name into a safe filename stem."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", name.strip())
    cleaned = re.sub(r"\s+", "_", cleaned).strip("._")
    return cleaned or "item"


def ensure_dirs() -> None:
    """Ensure runtime folders exist."""
    for folder in (PROFILES_DIR, OUTPUT_DIR, REPORTS_DIR, PHOTOS_DIR, HISTORY_DIR):
        folder.mkdir(parents=True, exist_ok=True)


def list_profile_paths() -> list[Path]:
    """List saved profile JSON files sorted alphabetically."""
    ensure_dirs()
    return sorted(PROFILES_DIR.glob("*.json"))


def load_profile(path: str | Path) -> Profile:
    """Load a Profile from a JSON file path."""
    p = Path(path)
    return Profile.from_json(p.read_text(encoding="utf-8"))


def save_profile(profile: Profile, path: str | Path | None = None) -> Path:
    """Save a Profile to JSON and return the target path."""
    ensure_dirs()
    if path is None:
        filename = f"{sanitize_filename(profile.name).lower()}.json"
        target = PROFILES_DIR / filename
    else:
        target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(profile.to_json(indent=2), encoding="utf-8")
    return target


def create_default_sample_profile() -> Profile:
    """Return a ready-to-run default profile matching the bundled sample files."""
    base = get_resource_dir()
    sample_csv = str(base / "samples" / "sample_students.csv")
    sample_portal = (base / "samples" / "sample_portal.html").as_uri()
    return Profile(
        name="Default Student Card Profile",
        description="Ready-to-test profile using samples/sample_students.csv and samples/sample_portal.html.",
        data_source=DataSourceConfig(
            source_type="local_file",
            local_file_path=sample_csv if os.path.exists(sample_csv) else "",
            header_row=1,
            start_row=1,
            end_row=0,
            id_column="Roll Number",
            skip_completed=True,
        ),
        photo=PhotoConfig(
            enabled=True,
            photo_column="Photo Link",
            engine="rembg",
            rembg_model="u2netp",
            background_color="#FFFFFF",
            resize_enabled=True,
            output_width=413,
            output_height=531,
            fit_mode="cover_top",
            output_format="JPEG",
            jpeg_quality=92,
            max_file_size_kb=500,
            filename_pattern="{id}_{name}",
            save_dir=str(PHOTOS_DIR),
        ),
        portal=PortalConfig(
            portal_url=sample_portal,
            open_in_new_tab=True,
            require_manual_login=False,
            entry_mode="review_before_save",
            new_entry_button_selector="#btn-new-entry",
            save_button_selector="#btn-save",
            success_selector="#status-toast",
            success_text="saved",
            post_save_action="wait",
            post_save_wait_ms=1000,
            field_timeout_ms=8000,
            step_delay_ms=150,
            max_retries=2,
            browser_channel="auto",
        ),
        mappings=[
            FieldMapping(True, "Full Name", "text", "#full_name", "", True, False, 80, "Student full name"),
            FieldMapping(True, "Father Name", "text", "#father_name", "", True, False, 80, "Father / guardian name"),
            FieldMapping(True, "Roll Number", "text", "#roll_number", "", True, False, 80, "Unique student ID"),
            FieldMapping(True, "Class", "select_label", "#student_class", "", False, False, 80, "Class / program dropdown"),
            FieldMapping(True, "Section", "text", "#section", "", True, False, 80, "Section"),
            FieldMapping(True, "Phone", "text", "#phone", "", True, False, 80, "Contact number"),
            FieldMapping(True, "Date of Birth", "date", "#dob", "", True, False, 80, "YYYY-MM-DD"),
            FieldMapping(True, "Address", "textarea", "#address", "", True, False, 80, "Home address"),
            FieldMapping(True, "Photo Link", "photo_upload", "#student_photo", "", False, False, 150, "Auto white-BG photo upload"),
        ],
    )
