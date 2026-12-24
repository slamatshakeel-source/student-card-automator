"""Download student photos (Google Drive / direct URL / local path) and convert background to pure white."""

from __future__ import annotations

import io
import re
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import requests
from PIL import Image, ImageColor, ImageOps

from app.config import PhotoConfig, ensure_dirs, sanitize_filename


class ImageProcessError(RuntimeError):
    """Raised when downloading or processing a photo fails."""


@dataclass
class ProcessedPhoto:
    """Paths and metadata for a processed photo."""

    source: str
    output_path: Path
    original_bytes: bytes
    processed_bytes: bytes
    width: int
    height: int
    engine_used: str


# Cache rembg ONNX sessions per model name so batch runs stay fast
_REMBG_SESSIONS: dict[str, object] = {}


def extract_google_drive_file_id(url: str) -> str | None:
    """Extract file ID from any common Google Drive sharing link."""
    patterns = [
        r"drive\.google\.com/file/d/([a-zA-Z0-9_-]{10,})",
        r"drive\.google\.com/open\?[^#]*id=([a-zA-Z0-9_-]{10,})",
        r"drive\.google\.com/uc\?[^#]*id=([a-zA-Z0-9_-]{10,})",
        r"drive\.usercontent\.google\.com/download\?[^#]*id=([a-zA-Z0-9_-]{10,})",
        r"docs\.google\.com/uc\?[^#]*id=([a-zA-Z0-9_-]{10,})",
        r"lh3\.googleusercontent\.com/d/([a-zA-Z0-9_-]{10,})",
    ]
    for pat in patterns:
        match = re.search(pat, url)
        if match:
            return match.group(1)
    return None


def normalize_image_url(url: str) -> tuple[str, str | None]:
    """Normalize sharing links (Google Drive, Dropbox) into direct download URLs."""
    raw = url.strip()
    drive_id = extract_google_drive_file_id(raw)
    if drive_id:
        return f"https://drive.google.com/uc?export=download&id={drive_id}", drive_id

    if "dropbox.com/" in raw:
        if "dl=0" in raw:
            return raw.replace("dl=0", "dl=1"), None
        sep = "&" if "?" in raw else "?"
        if "dl=1" not in raw:
            return f"{raw}{sep}dl=1", None

    return raw, None


def _looks_like_html(content_type: str, data: bytes) -> bool:
    ct = content_type.lower()
    if "text/html" in ct:
        return True
    head = data[:256].lstrip().lower()
    return head.startswith(b"<!doctype html") or head.startswith(b"<html")


def download_image_bytes(source: str, timeout_sec: int = 30) -> bytes:
    """Read image bytes from a local path, Google Drive link, or HTTP(S) URL."""
    cleaned = source.strip()
    if not cleaned:
        raise ImageProcessError("Photo link is empty.")

    # Handle file:// URI or local disk path
    if cleaned.lower().startswith("file://"):
        from urllib.parse import unquote, urlparse

        parsed = urlparse(cleaned)
        path_str = unquote(parsed.path)
        # Windows file:///C:/... compatibility
        if re.match(r"^/[a-zA-Z]:/", path_str):
            path_str = path_str[1:]
        local_path = Path(path_str)
        if not local_path.exists():
            raise ImageProcessError(f"Local image file not found: {local_path}")
        return local_path.read_bytes()

    if not re.match(r"^https?://", cleaned, re.IGNORECASE):
        local_path = Path(cleaned)
        if not local_path.exists():
            from app.config import get_base_dir

            alt_path = get_base_dir() / cleaned
            if alt_path.exists():
                local_path = alt_path
        if local_path.exists():
            return local_path.read_bytes()
        raise ImageProcessError(f"Invalid photo path or URL: {cleaned}")

    target_url, drive_id = normalize_image_url(cleaned)
    session = requests.Session()
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) StudentCardAutomator/1.0"}

    try:
        resp = session.get(target_url, headers=headers, timeout=timeout_sec, allow_redirects=True)
    except requests.RequestException as exc:
        raise ImageProcessError(f"Failed to download photo: {exc}") from exc

    if resp.status_code != 200:
        raise ImageProcessError(f"Photo download returned HTTP {resp.status_code}.")

    # Handle Google Drive virus-scan confirmation HTML or lh3 fallback
    if drive_id and _looks_like_html(resp.headers.get("Content-Type", ""), resp.content):
        html_text = resp.text
        confirm_match = re.search(r"confirm=([0-9A-Za-z_-]+)", html_text)
        uuid_match = re.search(r'name="uuid"\s+value="([^"]+)"', html_text)
        fallback_urls = []
        if confirm_match:
            params = f"export=download&id={drive_id}&confirm={confirm_match.group(1)}"
            if uuid_match:
                params += f"&uuid={uuid_match.group(1)}"
            fallback_urls.append(f"https://drive.usercontent.google.com/download?{params}")
        fallback_urls.append(f"https://drive.google.com/thumbnail?id={drive_id}&sz=w1600")
        fallback_urls.append(f"https://lh3.googleusercontent.com/d/{drive_id}=w1600")

        downloaded = False
        for fb_url in fallback_urls:
            try:
                fb_resp = session.get(fb_url, headers=headers, timeout=timeout_sec, allow_redirects=True)
            except requests.RequestException:
                continue
            if fb_resp.status_code == 200 and not _looks_like_html(
                fb_resp.headers.get("Content-Type", ""), fb_resp.content
            ):
                resp = fb_resp
                downloaded = True
                break
        if not downloaded:
            raise ImageProcessError(
                "Could not download image from Google Drive. Verify the file sharing is set to "
                "'Anyone with the link can view' and that the link points directly to an image."
            )

    if _looks_like_html(resp.headers.get("Content-Type", ""), resp.content):
        raise ImageProcessError("Photo URL returned a web page instead of an image file.")

    # Verify bytes decode as a valid image
    try:
        with Image.open(io.BytesIO(resp.content)) as test_img:
            test_img.verify()
    except Exception as exc:
        raise ImageProcessError(f"Downloaded file is not a valid image: {exc}") from exc

    return resp.content


def _get_rembg_session(model_name: str):
    """Lazily initialize and cache a rembg ONNX session."""
    if model_name not in _REMBG_SESSIONS:
        try:
            from rembg import new_session
        except ImportError as exc:
            raise ImageProcessError(
                "Offline AI background removal requires 'rembg' and 'onnxruntime'. "
                "Install them via `pip install rembg onnxruntime`, or switch Engine to 'Fast White Threshold'."
            ) from exc
        _REMBG_SESSIONS[model_name] = new_session(model_name)
    return _REMBG_SESSIONS[model_name]


def remove_background_rembg(image: Image.Image, model_name: str = "u2netp") -> Image.Image:
    """Remove background offline using rembg ONNX model, returning RGBA image."""
    from rembg import remove

    session = _get_rembg_session(model_name)
    rgba = image.convert("RGBA")
    out = remove(rgba, session=session)
    if isinstance(out, bytes):
        return Image.open(io.BytesIO(out)).convert("RGBA")
    return out.convert("RGBA")


def remove_background_threshold(image: Image.Image, threshold: int = 235) -> Image.Image:
    """Fast edge flood-fill background removal for light/uniform backgrounds (no AI model needed)."""
    rgba = image.convert("RGBA")
    width, height = rgba.size
    pixels = rgba.load()
    if pixels is None:
        return rgba

    # Estimate border color from top corners
    corners = [
        pixels[0, 0][:3],
        pixels[width - 1, 0][:3],
        pixels[0, height - 1][:3],
        pixels[width - 1, height - 1][:3],
    ]
    avg_r = sum(c[0] for c in corners) / 4
    avg_g = sum(c[1] for c in corners) / 4
    avg_b = sum(c[2] for c in corners) / 4
    tolerance = max(12, 255 - threshold + 18)

    def is_bg(r: int, g: int, b: int) -> bool:
        dist = ((r - avg_r) ** 2 + (g - avg_g) ** 2 + (b - avg_b) ** 2) ** 0.5
        is_bright = r >= threshold and g >= threshold and b >= threshold
        return is_bright or dist <= tolerance

    visited = bytearray(width * height)
    queue: deque[tuple[int, int]] = deque()
    for x in range(width):
        queue.append((x, 0))
        queue.append((x, height - 1))
    for y in range(height):
        queue.append((0, y))
        queue.append((width - 1, y))

    while queue:
        x, y = queue.popleft()
        idx = y * width + x
        if visited[idx]:
            continue
        visited[idx] = 1
        r, g, b, _ = pixels[x, y]
        if is_bg(r, g, b):
            pixels[x, y] = (r, g, b, 0)
            if x > 0:
                queue.append((x - 1, y))
            if x + 1 < width:
                queue.append((x + 1, y))
            if y > 0:
                queue.append((x, y - 1))
            if y + 1 < height:
                queue.append((x, y + 1))

    return rgba


def _trim_transparent_subject(rgba: Image.Image, padding_percent: int) -> Image.Image:
    """Crop excess transparent borders around the detected person with gentle headroom padding."""
    alpha = rgba.getchannel("A")
    # Threshold faint halo pixels
    mask = alpha.point(lambda a: 255 if a > 20 else 0)
    bbox = mask.getbbox()
    if not bbox:
        return rgba

    left, top, right, bottom = bbox
    subj_w = max(1, right - left)
    subj_h = max(1, bottom - top)
    pad_x = int(subj_w * (padding_percent / 100.0))
    pad_top = int(subj_h * (padding_percent / 100.0))
    # Keep shoulders touching bottom cleanly
    pad_bottom = int(subj_h * max(0, padding_percent // 3) / 100.0)

    new_left = max(0, left - pad_x)
    new_top = max(0, top - pad_top)
    new_right = min(rgba.width, right + pad_x)
    new_bottom = min(rgba.height, bottom + pad_bottom)
    return rgba.crop((new_left, new_top, new_right, new_bottom))


def _fit_onto_background(
    img: Image.Image,
    target_w: int,
    target_h: int,
    bg_rgb: tuple[int, int, int],
    fit_mode: str,
) -> Image.Image:
    """Resize/place image onto a solid background canvas of exact target size."""
    canvas = Image.new("RGB", (target_w, target_h), bg_rgb)
    rgba = img.convert("RGBA")

    if fit_mode == "contain":
        fitted = ImageOps.contain(rgba, (target_w, target_h), Image.Resampling.LANCZOS)
        x = (target_w - fitted.width) // 2
        y = target_h - fitted.height  # Anchor slightly to bottom like portrait ID photo
        canvas.paste(fitted, (x, y), fitted)
        return canvas

    # Cover modes: fill frame while keeping aspect ratio
    src_ratio = rgba.width / max(1, rgba.height)
    dst_ratio = target_w / max(1, target_h)
    if src_ratio > dst_ratio:
        new_h = target_h
        new_w = max(target_w, int(round(new_h * src_ratio)))
    else:
        new_w = target_w
        new_h = max(target_h, int(round(new_w / src_ratio)))

    resized = rgba.resize((new_w, new_h), Image.Resampling.LANCZOS)
    x = (new_w - target_w) // 2
    if fit_mode == "cover_top":
        y = max(0, int((new_h - target_h) * 0.15))
    else:
        y = (new_h - target_h) // 2

    cropped = resized.crop((x, y, x + target_w, y + target_h))
    canvas.paste(cropped, (0, 0), cropped)
    return canvas


def _encode_image(img: Image.Image, output_format: str, quality: int, max_kb: int) -> tuple[bytes, str]:
    """Encode PIL Image to JPEG or PNG, auto-lowering JPEG quality if max_file_size_kb is set."""
    fmt = output_format.upper()
    if fmt in ("JPG", "JPEG"):
        fmt = "JPEG"
        ext = ".jpg"
        rgb = img.convert("RGB")
        current_q = quality
        while True:
            buf = io.BytesIO()
            rgb.save(buf, format="JPEG", quality=current_q, optimize=True)
            data = buf.getvalue()
            if max_kb <= 0 or len(data) <= max_kb * 1024 or current_q <= 35:
                return data, ext
            current_q = max(35, current_q - 6)

    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG", optimize=True)
    return buf.getvalue(), ".png"


def render_filename(pattern: str, row_number: int, row_id: str, row_data: dict[str, str]) -> str:
    """Resolve filename template placeholders like {row}, {id}, {name}, or any column name."""
    name_guess = (
        row_data.get("Full Name")
        or row_data.get("Name")
        or row_data.get("Student Name")
        or ""
    )
    tokens: dict[str, str] = {
        "row": str(row_number),
        "id": sanitize_filename(row_id or str(row_number)),
        "name": sanitize_filename(name_guess),
    }
    for k, v in row_data.items():
        tokens[k] = sanitize_filename(v)
        tokens[k.lower().replace(" ", "_")] = sanitize_filename(v)

    result = pattern.strip() or "{row}_{id}"
    for key, val in tokens.items():
        result = result.replace("{" + key + "}", val)
    # Remove any unresolved braces
    result = re.sub(r"\{[^}]+\}", "", result)
    return sanitize_filename(result)


def process_photo_bytes(
    original_bytes: bytes,
    config: PhotoConfig,
    log_fn: Callable[[str], None] | None = None,
) -> tuple[bytes, str, int, int, str]:
    """Process raw image bytes -> white background bytes, extension, width, height, engine used."""
    with Image.open(io.BytesIO(original_bytes)) as raw_img:
        oriented = ImageOps.exif_transpose(raw_img)
        img_rgba = oriented.convert("RGBA")

    engine_used = config.engine
    if config.engine == "rembg":
        if log_fn:
            log_fn(f"Removing background offline (AI model: {config.rembg_model})...")
        img_rgba = remove_background_rembg(img_rgba, model_name=config.rembg_model)
        if config.trim_transparent:
            img_rgba = _trim_transparent_subject(img_rgba, config.padding_percent)
    elif config.engine == "threshold":
        if log_fn:
            log_fn(f"Removing light background (threshold: {config.white_threshold})...")
        img_rgba = remove_background_threshold(img_rgba, threshold=config.white_threshold)
        if config.trim_transparent:
            img_rgba = _trim_transparent_subject(img_rgba, config.padding_percent)
    else:
        engine_used = "none"

    try:
        bg_rgb = ImageColor.getrgb(config.background_color)
    except ValueError:
        bg_rgb = (255, 255, 255)

    if config.resize_enabled:
        final_img = _fit_onto_background(
            img_rgba,
            target_w=config.output_width,
            target_h=config.output_height,
            bg_rgb=bg_rgb[:3],
            fit_mode=config.fit_mode,
        )
    else:
        final_img = Image.new("RGB", img_rgba.size, bg_rgb[:3])
        final_img.paste(img_rgba, (0, 0), img_rgba)

    processed_bytes, ext = _encode_image(
        final_img,
        output_format=config.output_format,
        quality=config.jpeg_quality,
        max_kb=config.max_file_size_kb,
    )
    return processed_bytes, ext, final_img.width, final_img.height, engine_used


def download_and_process_photo(
    source: str,
    config: PhotoConfig,
    row_number: int = 1,
    row_id: str = "",
    row_data: dict[str, str] | None = None,
    log_fn: Callable[[str], None] | None = None,
) -> ProcessedPhoto:
    """Full photo pipeline: download -> remove BG -> white canvas -> resize -> save to disk."""
    ensure_dirs()
    save_dir = Path(config.save_dir) if config.save_dir.strip() else Path("output/photos")
    save_dir.mkdir(parents=True, exist_ok=True)

    if log_fn:
        log_fn(f"Downloading photo: {source[:90]}")
    original_bytes = download_image_bytes(source, timeout_sec=config.download_timeout_sec)

    stem = render_filename(config.filename_pattern, row_number, row_id, row_data or {})
    if config.keep_originals:
        orig_dir = save_dir / "originals"
        orig_dir.mkdir(parents=True, exist_ok=True)
        (orig_dir / f"{stem}_orig.bin").write_bytes(original_bytes)

    processed_bytes, ext, width, height, engine_used = process_photo_bytes(
        original_bytes,
        config,
        log_fn=log_fn,
    )
    output_path = save_dir / f"{stem}{ext}"
    output_path.write_bytes(processed_bytes)

    if log_fn:
        kb = len(processed_bytes) / 1024.0
        log_fn(f"Photo ready: {output_path.name} ({width}x{height}, {kb:.1f} KB, engine: {engine_used})")

    return ProcessedPhoto(
        source=source,
        output_path=output_path,
        original_bytes=original_bytes,
        processed_bytes=processed_bytes,
        width=width,
        height=height,
        engine_used=engine_used,
    )
