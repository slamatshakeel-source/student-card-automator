# Student Card Data Entry Automator (Windows Desktop App)

A customizable **Windows Desktop Application** built with **PySide6 + Playwright + Offline AI (`rembg`)** for automating student ID card data entry:

1. **Read Student Data** from a **Google Sheet Link** (*"Anyone with the link can view"*) **or** a local **Excel (`.xlsx`) / CSV** file.
2. **Download & Process Student Photo** (supports Google Drive share links, Dropbox, direct URLs, and local paths) — removes the background **offline using free AI (`rembg`)**, puts the student on a **pure white background (`#FFFFFF`)**, auto-crops & resizes to passport/ID card dimensions, and optionally enforces a max KB file size.
3. **Open Target Portal in a New Browser Tab**, fill all fields according to your customizable mapping, upload the white-background photo, and either:
   - **Semi-Auto Mode (Review Before Save):** fills the form and waits for you to inspect and click **Approve & Save**, or
   - **Full Auto Mode:** fills, clicks Save, verifies confirmation, and moves to the next student automatically.
4. **Resume & Reporting:** remembers completed students so interrupted batches can resume safely, retries failed rows, and exports an **Excel / CSV run report**.

---

## Fully Customizable (No Coding Needed!)

- **Multiple Profiles:** Create, Save, Import, and Export `.json` profiles for different portals, batches, or campuses from the top bar.
- **Field Mapping Editor (Tab 2):** Add, delete, duplicate, reorder, enable/disable fields, change field types (`text`, `textarea`, `select_label`, `select_value`, `date`, `checkbox`, `radio`, `photo_upload`, `file_upload`, `click`, `fixed_value`, `wait_ms`), set defaults, or paste values.
- **Interactive Selector Picker:** Click **Pick Selector on Portal** (or **Pick** next to New Entry / Save buttons), then hover and click directly on any input, dropdown, upload box, or button on your real portal to capture its CSS selector automatically.
- **Photo Lab (Tab 3):** Switch between **Offline AI (`rembg`)** models (`u2netp`, `u2net`, `isnet-general-use`) and **Fast White Threshold**, adjust background color, passport dimensions, headroom padding, JPEG quality, max file size KB, filename pattern (`{id}_{name}`), and preview Before/After on any photo link.
- **Advanced Settings & JSON Editor (Tab 5):** Choose Chrome / Edge / Playwright Chromium, save login sessions with a persistent browser profile folder, adjust delays/timeouts/retries, or edit the raw profile JSON directly.

---

## Quick Start on Windows

### Option A: Run Directly (Fastest)
1. Install **Python 3.10+** (check *"Add Python to PATH"* during setup).
2. Double-click **`run_windows.bat`**.

### Option B: Build Standalone Windows `.exe`
1. Install **Python 3.10+**.
2. Double-click **`build_windows.bat`**.
3. Your app will be built at:
   `dist\StudentCardAutomator\StudentCardAutomator.exe`

### Option C: Build Windows `.exe` via GitHub Actions
Push this folder to a GitHub repository — `.github/workflows/build-windows.yml` will automatically compile the Windows `.exe` and upload it as a downloadable artifact (`StudentCardAutomator-Windows`).

---

## Try It Safely First (Sample Portal Included)

1. Open Tab **1. Data Source** — the default profile is pre-configured with `samples/sample_students.csv`. Click **Load / Refresh Data**.
2. Open Tab **2. Field Mapping & Portal** — it points to `samples/sample_portal.html` (a local test portal).
3. Open Tab **4. Run Automation** and click **Start Automation**.
4. Once comfortable, swap in your real Google Sheet link and Portal URL, click **Pick Selector on Portal** for each field, and click **Save Profile**!

---

## Google Sheet & Google Drive Sharing Checklist

- **Google Sheet:** Click **Share** -> **General access** -> **Anyone with the link (Viewer)**. (Or download it as `.xlsx` / `.csv` and use **Local File** mode.)
- **Student Photo Links (Google Drive):** Make sure the folder/files are shared as **Anyone with the link (Viewer)**. The app automatically converts Drive share links to direct downloads and handles confirmation pages.

---

## Project Structure

```
student_card_automator/
├── main.py                       # App entry point
├── app/
│   ├── config.py                 # Profile & settings dataclasses
│   ├── data_loader.py            # Google Sheets CSV, Excel & CSV loader
│   ├── image_processor.py        # Drive download + offline AI white BG pipeline
│   ├── browser_engine.py         # Playwright automation + interactive selector picker
│   ├── history_store.py          # Resume tracking & CSV/Excel report export
│   ├── worker.py                 # Qt background worker threads
│   └── ui/                       # PySide6 GUI tabs & theme
├── profiles/                     # Saved customizable JSON profiles
├── samples/                      # Sample CSV & local HTML test portal
├── tests/test_core.py            # Automated tests
├── build_windows.bat             # One-click Windows EXE builder
├── run_windows.bat               # One-click Windows launcher
└── .github/workflows/build-windows.yml
```
