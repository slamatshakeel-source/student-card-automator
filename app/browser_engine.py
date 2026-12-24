"""Playwright browser engine for portal automation and interactive CSS selector picking."""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Callable

from app.config import FieldMapping, PortalConfig


class BrowserEngineError(RuntimeError):
    """Raised when browser startup, navigation, or field interaction fails."""


# JavaScript injected into the portal during interactive "Pick Selector" mode
SELECTOR_PICKER_JS = r"""
(() => {
  if (window.__scaPickerActive) return;
  window.__scaPickerActive = true;

  function buildSelector(el) {
    if (!el || el.nodeType !== 1) return "";
    if (el.id) {
      const idSel = "#" + CSS.escape(el.id);
      if (document.querySelectorAll(idSel).length === 1) return idSel;
    }
    const nameAttr = el.getAttribute("name");
    if (nameAttr) {
      const sel = `${el.tagName.toLowerCase()}[name="${nameAttr.replace(/"/g, '\\"')}"]`;
      if (document.querySelectorAll(sel).length === 1) return sel;
    }
    const testId = el.getAttribute("data-testid") || el.getAttribute("data-test");
    if (testId) {
      const sel = `[data-testid="${testId.replace(/"/g, '\\"')}"]`;
      if (document.querySelectorAll(sel).length === 1) return sel;
    }
    const parts = [];
    let cur = el;
    while (cur && cur.nodeType === 1 && cur.tagName.toLowerCase() !== "html") {
      let part = cur.tagName.toLowerCase();
      if (cur.id) {
        part += "#" + CSS.escape(cur.id);
        parts.unshift(part);
        break;
      }
      const parent = cur.parentElement;
      if (parent) {
        const sameTag = Array.from(parent.children).filter(c => c.tagName === cur.tagName);
        if (sameTag.length > 1) {
          part += `:nth-of-type(${sameTag.indexOf(cur) + 1})`;
        }
      }
      parts.unshift(part);
      cur = parent;
      if (parts.length >= 4) break;
    }
    return parts.join(" > ");
  }

  const banner = document.createElement("div");
  banner.id = "__sca-picker-banner";
  banner.textContent = "SELECTOR PICKER ACTIVE — Hover & click any input, dropdown, upload, or button (ESC to cancel)";
  Object.assign(banner.style, {
    position: "fixed",
    top: "0",
    left: "0",
    right: "0",
    zIndex: "2147483647",
    background: "#4f46e5",
    color: "#ffffff",
    padding: "10px 16px",
    fontFamily: "Segoe UI, Arial, sans-serif",
    fontSize: "13px",
    fontWeight: "600",
    textAlign: "center",
    boxShadow: "0 2px 12px rgba(0,0,0,0.35)"
  });
  document.body.appendChild(banner);

  let prevEl = null;
  let prevOutline = "";

  function cleanup() {
    window.__scaPickerActive = false;
    if (prevEl) prevEl.style.outline = prevOutline;
    banner.remove();
    document.removeEventListener("mouseover", onHover, true);
    document.removeEventListener("click", onClick, true);
    document.removeEventListener("keydown", onKey, true);
  }

  function onHover(e) {
    if (e.target === banner) return;
    if (prevEl) prevEl.style.outline = prevOutline;
    prevEl = e.target;
    prevOutline = prevEl.style.outline;
    prevEl.style.outline = "3px solid #22c55e";
  }

  function onClick(e) {
    if (e.target === banner) return;
    e.preventDefault();
    e.stopPropagation();
    const sel = buildSelector(e.target);
    cleanup();
    if (window.__scaOnPicked) {
      window.__scaOnPicked(sel);
    }
  }

  function onKey(e) {
    if (e.key === "Escape") {
      cleanup();
      if (window.__scaOnPicked) window.__scaOnPicked("");
    }
  }

  document.addEventListener("mouseover", onHover, true);
  document.addEventListener("click", onClick, true);
  document.addEventListener("keydown", onKey, true);
})();
"""


def _resolve_locator(page, selector: str):
    """Support CSS, xpath=, label=, placeholder=, text=, and role= prefixes."""
    raw = selector.strip()
    if not raw:
        raise BrowserEngineError("Empty selector configured.")
    lower = raw.lower()
    if lower.startswith("xpath="):
        return page.locator(f"xpath={raw[6:].strip()}")
    if lower.startswith("label="):
        return page.get_by_label(raw[6:].strip())
    if lower.startswith("placeholder="):
        return page.get_by_placeholder(raw[12:].strip())
    if lower.startswith("text="):
        return page.get_by_text(raw[5:].strip())
    if lower.startswith("css="):
        return page.locator(raw[4:].strip())
    return page.locator(raw)


def _normalize_date(value: str) -> str:
    """Best-effort convert common date strings (DD/MM/YYYY, DD-MM-YYYY) to YYYY-MM-DD for HTML date inputs."""
    raw = value.strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}$", raw):
        return raw
    m = re.match(r"^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$", raw)
    if m:
        day, month, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if month > 12 and day <= 12:
            day, month = month, day
        return f"{year:04d}-{month:02d}-{day:02d}"
    return raw


def _is_truthy(val: str) -> bool:
    return val.strip().lower() in ("1", "true", "yes", "y", "on", "checked")


class BrowserEngine:
    """Manages a Playwright browser lifecycle and executes customizable portal actions."""

    def __init__(self, config: PortalConfig, log_fn: Callable[[str], None] | None = None) -> None:
        self.config = config
        self.log_fn = log_fn or (lambda msg: None)
        self._playwright = None
        self._browser = None
        self._context = None
        self.page = None

    def _log(self, msg: str) -> None:
        self.log_fn(msg)

    def start(self) -> None:
        """Launch Chromium/Chrome/Edge and open the portal (optionally in a new tab)."""
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            raise BrowserEngineError(
                "Playwright is not installed. Run `pip install playwright` and `playwright install chromium`."
            ) from exc

        self._playwright = sync_playwright().start()
        viewport = {"width": self.config.window_width, "height": self.config.window_height}
        launch_args = ["--start-maximized"] if not self.config.headless else []

        channel_order = self._build_channel_order(self.config.browser_channel)
        last_err: Exception | None = None

        for channel in channel_order:
            try:
                if self.config.user_data_dir.strip():
                    user_dir = Path(self.config.user_data_dir.strip())
                    user_dir.mkdir(parents=True, exist_ok=True)
                    kwargs = {
                        "user_data_dir": str(user_dir),
                        "headless": self.config.headless,
                        "args": launch_args,
                        "viewport": None if not self.config.headless else viewport,
                    }
                    if channel:
                        kwargs["channel"] = channel
                    self._context = self._playwright.chromium.launch_persistent_context(**kwargs)
                    self._browser = None
                else:
                    kwargs = {
                        "headless": self.config.headless,
                        "args": launch_args,
                    }
                    if channel:
                        kwargs["channel"] = channel
                    self._browser = self._playwright.chromium.launch(**kwargs)
                    self._context = self._browser.new_context(
                        viewport=None if not self.config.headless else viewport
                    )
                label = channel or "playwright-chromium"
                self._log(f"Browser launched using: {label}")
                break
            except Exception as exc:
                last_err = exc
                continue

        if self._context is None:
            self.stop()
            raise BrowserEngineError(
                f"Could not launch a browser (tried {', '.join(c or 'chromium' for c in channel_order)}). "
                f"Last error: {last_err}\n"
                "Tip: Install Google Chrome / Microsoft Edge or run `playwright install chromium`."
            )

        # Open portal in a new tab if requested (preserves any existing tab)
        if self.config.open_in_new_tab or not self._context.pages:
            self.page = self._context.new_page()
        else:
            self.page = self._context.pages[0]

        self.page.set_default_timeout(self.config.field_timeout_ms)
        if self.config.portal_url.strip():
            self.navigate_to_portal()

    @staticmethod
    def _build_channel_order(preference: str) -> list[str | None]:
        pref = preference.strip().lower()
        if pref == "chrome":
            return ["chrome", None]
        if pref == "msedge":
            return ["msedge", None]
        if pref == "chromium":
            return [None]
        # Auto: prefer installed Chrome, then Edge, then Playwright bundled Chromium
        return ["chrome", "msedge", None]

    def navigate_to_portal(self) -> None:
        if self.page is None:
            raise BrowserEngineError("Browser is not running.")
        url = self.config.portal_url.strip()
        if not url:
            raise BrowserEngineError("Portal URL is empty. Set it in Field Mapping / Portal tab.")
        self._log(f"Opening portal: {url}")
        self.page.goto(url, wait_until="domcontentloaded", timeout=max(15000, self.config.field_timeout_ms))

    def prepare_for_row(self, row_index: int) -> None:
        """Click 'New Entry' button before subsequent rows if configured."""
        if self.page is None:
            raise BrowserEngineError("Browser is not running.")
        if row_index > 0 and self.config.new_entry_button_selector.strip():
            sel = self.config.new_entry_button_selector.strip()
            self._log(f"Opening new entry form ({sel})...")
            loc = _resolve_locator(self.page, sel).first
            loc.wait_for(state="visible", timeout=self.config.field_timeout_ms)
            loc.click()
            self.page.wait_for_timeout(max(150, self.config.step_delay_ms))

    def apply_mapping(self, mapping: FieldMapping, row: dict[str, str], photo_path: Path | None) -> None:
        """Execute one customizable FieldMapping against the current portal page."""
        if self.page is None:
            raise BrowserEngineError("Browser is not running.")
        if not mapping.enabled:
            return

        ftype = mapping.field_type.strip().lower()
        if ftype == "wait_ms":
            ms = int(mapping.default_value.strip() or mapping.delay_ms or 500)
            self.page.wait_for_timeout(ms)
            return

        raw_val = ""
        if ftype == "fixed_value":
            raw_val = mapping.default_value
        elif mapping.sheet_column:
            raw_val = row.get(mapping.sheet_column, "").strip()
            if not raw_val and mapping.default_value:
                raw_val = mapping.default_value
        else:
            raw_val = mapping.default_value

        if ftype == "photo_upload":
            if photo_path is None or not photo_path.exists():
                self._log(f"Skipping photo upload ({mapping.selector}): no processed photo available.")
                return
            loc = _resolve_locator(self.page, mapping.selector).first
            loc.wait_for(state="attached", timeout=self.config.field_timeout_ms)
            loc.set_input_files(str(photo_path))
            self._log(f"Uploaded white-BG photo -> {mapping.selector}")
            self._sleep(mapping.delay_ms)
            return

        if ftype == "file_upload":
            if not raw_val:
                return
            file_p = Path(raw_val)
            if not file_p.exists():
                raise BrowserEngineError(f"File for upload not found: {file_p}")
            loc = _resolve_locator(self.page, mapping.selector).first
            loc.wait_for(state="attached", timeout=self.config.field_timeout_ms)
            loc.set_input_files(str(file_p))
            self._sleep(mapping.delay_ms)
            return

        if ftype == "click":
            loc = _resolve_locator(self.page, mapping.selector).first
            loc.wait_for(state="visible", timeout=self.config.field_timeout_ms)
            loc.click()
            self._sleep(mapping.delay_ms)
            return

        if not mapping.selector.strip():
            raise BrowserEngineError(f"Selector is blank for column '{mapping.sheet_column}'.")

        loc = _resolve_locator(self.page, mapping.selector).first
        loc.wait_for(state="visible", timeout=self.config.field_timeout_ms)

        if ftype in ("text", "textarea", "fixed_value"):
            if mapping.clear_first:
                loc.fill("")
            if mapping.use_paste and raw_val:
                loc.click()
                self.page.evaluate(
                    """(val) => {
                        const el = document.activeElement;
                        if (el && ('value' in el)) {
                            const proto = el.tagName === 'TEXTAREA'
                                ? window.HTMLTextAreaElement.prototype
                                : window.HTMLInputElement.prototype;
                            const setter = Object.getOwnPropertyDescriptor(proto, 'value')?.set;
                            if (setter) setter.call(el, val); else el.value = val;
                            el.dispatchEvent(new Event('input', { bubbles: true }));
                            el.dispatchEvent(new Event('change', { bubbles: true }));
                        }
                    }""",
                    raw_val,
                )
            else:
                loc.fill(raw_val)
        elif ftype == "date":
            norm_date = _normalize_date(raw_val)
            loc.fill(norm_date)
        elif ftype == "select_label":
            if raw_val:
                loc.select_option(label=raw_val)
        elif ftype == "select_value":
            if raw_val:
                loc.select_option(value=raw_val)
        elif ftype == "checkbox":
            should_check = _is_truthy(raw_val)
            if should_check:
                loc.check()
            else:
                loc.uncheck()
        elif ftype == "radio":
            if raw_val:
                # Allow selector containing {value} placeholder
                if "{value}" in mapping.selector:
                    _resolve_locator(self.page, mapping.selector.replace("{value}", raw_val)).first.check()
                else:
                    loc.check()
        else:
            loc.fill(raw_val)

        self._sleep(mapping.delay_ms)

    def fill_row(
        self,
        mappings: list[FieldMapping],
        row: dict[str, str],
        photo_path: Path | None,
    ) -> None:
        """Fill all enabled mappings for a single student row."""
        for mapping in mappings:
            if not mapping.enabled:
                continue
            self.apply_mapping(mapping, row, photo_path)
            self._sleep(self.config.step_delay_ms)

    def click_save(self) -> None:
        """Click the configured Save/Submit button and optionally verify success."""
        if self.page is None:
            raise BrowserEngineError("Browser is not running.")
        sel = self.config.save_button_selector.strip()
        if not sel:
            raise BrowserEngineError("Save button selector is empty.")

        self._log(f"Clicking Save button ({sel})...")
        loc = _resolve_locator(self.page, sel).first
        loc.wait_for(state="visible", timeout=self.config.field_timeout_ms)
        loc.click()

        if self.config.success_selector.strip():
            s_loc = _resolve_locator(self.page, self.config.success_selector.strip()).first
            s_loc.wait_for(state="visible", timeout=self.config.field_timeout_ms)
            if self.config.success_text.strip():
                text = (s_loc.text_content() or "").lower()
                if self.config.success_text.strip().lower() not in text:
                    raise BrowserEngineError(
                        f"Save confirmation text '{self.config.success_text}' not found in '{text[:120]}'."
                    )
        elif self.config.success_text.strip():
            self.page.get_by_text(self.config.success_text.strip()).first.wait_for(
                state="visible", timeout=self.config.field_timeout_ms
            )

        self._sleep(self.config.post_save_wait_ms)

        action = self.config.post_save_action
        if action == "reload_portal":
            self.navigate_to_portal()
        elif action == "click_new_entry" and self.config.new_entry_button_selector.strip():
            self._log("Clicking New Entry button after save...")
            n_loc = _resolve_locator(self.page, self.config.new_entry_button_selector.strip()).first
            n_loc.wait_for(state="visible", timeout=self.config.field_timeout_ms)
            n_loc.click()
            self._sleep(self.config.step_delay_ms)

    def _sleep(self, ms: int) -> None:
        if self.page is not None and ms > 0:
            self.page.wait_for_timeout(ms)

    def pick_selector_interactive(self, timeout_sec: int = 90) -> str:
        """Open portal (if needed), activate overlay picker, and return clicked element's CSS selector."""
        if self.page is None:
            self.start()
        assert self.page is not None
        picked: list[str] = []

        def _on_picked(selector: str) -> None:
            picked.append(selector)

        try:
            self.page.expose_function("__scaOnPicked", _on_picked)
        except Exception:
            # Already exposed on this page
            pass

        self.page.evaluate(SELECTOR_PICKER_JS)
        deadline = time.time() + timeout_sec
        while time.time() < deadline:
            if picked:
                return picked[0]
            self.page.wait_for_timeout(150)
        raise BrowserEngineError("Selector picker timed out without a click.")

    def stop(self) -> None:
        """Close browser cleanly."""
        try:
            if self._context is not None:
                self._context.close()
        except Exception:
            pass
        try:
            if self._browser is not None:
                self._browser.close()
        except Exception:
            pass
        try:
            if self._playwright is not None:
                self._playwright.stop()
        except Exception:
            pass
        self._context = None
        self._browser = None
        self._playwright = None
        self.page = None
