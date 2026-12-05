"""Small, dependency-free helpers."""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from PIL import Image, ImageFont

from .constants import CJK_FONT_CANDIDATES

# ---------------------------------------------------------------- time / json

def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def read_json(path: Path, default: Any = None) -> Any:
    path = Path(path)
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def write_json(path: Path, data: Any) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def append_jsonl(path: Path, row: dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    path = Path(path)
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def write_text(path: Path, text: str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def read_text_auto(path: Path) -> str:
    data = Path(path).read_bytes()
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    for enc in ("utf-8", "gb18030", "big5", "utf-16-le", "utf-16-be"):
        try:
            text = data.decode(enc)
        except UnicodeDecodeError:
            continue
        # Heuristic: decoding mojibake usually yields many replacement chars.
        if text.count("\ufffd") <= max(1, len(text) // 1000):
            return text
    return data.decode("utf-8", errors="replace")


# ---------------------------------------------------------------- text

_WS_RE = re.compile(r"\s+")


def normalize_text(text: str) -> str:
    text = text.replace("\ufeff", "").replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\u3000", " ")
    text = "".join(ch for ch in text if ch in "\n\t" or not unicodedata.category(ch).startswith("C"))
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip() + ("\n" if text.strip() else "")


def compact(text: str) -> str:
    """Whitespace-free form used for quote verification."""
    return _WS_RE.sub("", text)


def contains_quote(chapter_text: str, quote: str) -> bool:
    if not quote:
        return False
    return compact(quote) in compact(chapter_text)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def slugify(value: str, fallback: str = "manga") -> str:
    original = str(value)
    value = unicodedata.normalize("NFKD", original)
    value = value.encode("ascii", "ignore").decode("ascii").lower()
    value = re.sub(r"[^a-z0-9]+", "-", value).strip("-")
    if not value:
        value = f"{fallback}-{sha256_text(original)[:6]}"
    return value[:60].rstrip("-")


def short_id(prefix: str, text: str, length: int = 6) -> str:
    return f"{prefix}_{sha256_text(text)[:length]}"


def human_size(num_bytes: int) -> str:
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.1f}{unit}"
        size /= 1024
    return f"{size:.1f}GB"


def chunk_chars(total: int, size: int, overlap: int = 0) -> Iterable[tuple[int, int]]:
    start = 0
    while start < total:
        end = min(total, start + size)
        yield start, end
        if end >= total:
            break
        start = max(start + 1, end - overlap)


# ---------------------------------------------------------------- fonts

class FontManager:
    """Locate a CJK font without bundling a 20MB+ font in the skill ZIP."""

    def __init__(self, explicit: str | None = None) -> None:
        self.explicit = explicit or os.environ.get("NTM_FONT")
        self.path: str | None = None
        self.index = 0
        self.display_path: str | None = None
        self.display_index = 0
        self._cache: dict[tuple[int, bool], ImageFont.FreeTypeFont] = {}
        self._discover()

    def _try(self, path: str, index: int) -> bool:
        try:
            font = ImageFont.truetype(path, 32, index=index)
        except Exception:
            return False
        try:
            if font.getbbox("漫画")[2] <= 0:
                return False
        except Exception:
            return False
        return True

    def _discover(self) -> None:
        candidates: list[tuple[str, int]] = []
        if self.explicit:
            candidates.append((self.explicit, 0))
            if self.explicit.lower().endswith(".ttc"):
                candidates.extend((self.explicit, i) for i in range(1, 6))
        candidates.extend(CJK_FONT_CANDIDATES)
        for path, index in candidates:
            if Path(path).exists() and self._try(path, index):
                self.path, self.index = path, index
                break
        display = [
            ("/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc", 0),
            ("/system/fonts/NotoSerifCJK-Bold.ttc", 0),
        ]
        for path, index in display:
            if Path(path).exists() and self._try(path, index):
                self.display_path, self.display_index = path, index
                break

    @property
    def available(self) -> bool:
        return self.path is not None

    def describe(self) -> dict[str, Any]:
        name = None
        if self.path:
            try:
                name = ImageFont.truetype(self.path, 24, index=self.index).getname()[0]
            except Exception:
                name = Path(self.path).name
        return {"available": self.available, "path": self.path, "index": self.index, "family": name}

    def font(self, px: int, display: bool = False) -> ImageFont.FreeTypeFont:
        px = max(8, int(px))
        key = (px, display)
        if key in self._cache:
            return self._cache[key]
        if display and self.display_path:
            font = ImageFont.truetype(self.display_path, px, index=self.display_index)
        elif self.path:
            font = ImageFont.truetype(self.path, px, index=self.index)
        else:
            # Pillow's built-in font cannot render CJK, but keeping the pipeline
            # inspectable is better than crashing before doctor can explain it.
            font = ImageFont.load_default()
        self._cache[key] = font
        return font


# ---------------------------------------------------------------- images

def cover_crop(img: Image.Image, size: tuple[int, int], focal: tuple[float, float] = (0.5, 0.5)) -> Image.Image:
    """Scale + crop to exactly size, honoring a normalized focal point."""
    img = img.convert("RGB")
    target_w, target_h = size
    if target_w <= 0 or target_h <= 0:
        return img.resize((max(1, target_w), max(1, target_h)))
    src_w, src_h = img.size
    scale = max(target_w / src_w, target_h / src_h)
    new_w, new_h = max(1, round(src_w * scale)), max(1, round(src_h * scale))
    resized = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
    fx, fy = focal
    fx = min(1.0, max(0.0, fx))
    fy = min(1.0, max(0.0, fy))
    left = round((new_w - target_w) * fx)
    top = round((new_h - target_h) * fy)
    left = max(0, min(new_w - target_w, left))
    top = max(0, min(new_h - target_h, top))
    return resized.crop((left, top, left + target_w, top + target_h))


def open_image(path: Path) -> Image.Image:
    img = Image.open(path)
    img.load()
    return img.convert("RGB")


def safe_relpath(path: str) -> str:
    """Reject absolute paths and traversal in project-relative asset paths."""
    p = Path(path)
    if p.is_absolute() or ".." in p.parts:
        raise ValueError(f"unsafe project-relative path: {path}")
    return p.as_posix()
