"""Shared constants for Novel to Manga."""
from __future__ import annotations

VERSION = "1.0.0"
SCHEMA_VERSION = 1

# A5 trim at 300 dpi: 148 x 210 mm -> 1748 x 2480 px (rounded).
MM_PER_INCH = 25.4
A5_WIDTH_MM = 148.0
A5_HEIGHT_MM = 210.0
DEFAULT_DPI = 300
DEFAULT_MARGIN_PX = 120          # ~10.2 mm at 300 dpi
DEFAULT_GUTTER_PX = 18
DEFAULT_BLEED_MM = 3.0

PAGE_TYPES = {"standard", "splash", "spread", "chapter_title", "silent", "cover"}
SHOTS = {
    "extreme_wide", "wide", "full", "medium", "medium_close", "close", "extreme_close",
}
ANGLES = {"eye", "low", "high", "birds", "over_shoulder", "dutch", "pov"}
DIALOGUE_KINDS = {"speech", "thought", "narration", "shout", "sfx"}
ANCHORS = {"tl", "tr", "bl", "br", "tc", "bc"}

# Soft limits from the lettering guide. They are warnings/errors, not art.
MAX_DIALOGUE_CHARS_PER_BUBBLE = 28
MAX_DIALOGUE_CHARS_PER_PAGE = 120
MAX_BALLOON_WIDTH_RATIO = 0.62
MAX_BALLOON_HEIGHT_RATIO = 0.48

# Seedream / 即梦 limits verified in references/platform-doubao.md.
MAX_IMAGE_REFS = 5
MAX_REF_BYTES = 10 * 1024 * 1024
MAX_PROMPT_CHARS = 300
IMAGE_MIN_SIDE = 1024
IMAGE_MAX_SIDE = 4096

STYLE_DEFAULT = "日式商业漫画线条 + 现代全彩赛璐璐上色"

CJK_FONT_CANDIDATES = [
    # (path, ttc_index) - index 2 is Noto Sans CJK SC in the common TTC.
    ("/system/fonts/NotoSansCJK-Regular.ttc", 2),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 2),
    ("/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc", 2),
    ("/usr/share/fonts/opentype/noto/NotoSansCJKsc-Regular.otf", 0),
    ("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", 0),
    ("/usr/share/fonts/truetype/arphic/uming.ttc", 0),
    ("C:/Windows/Fonts/msyh.ttc", 0),
    ("/System/Library/Fonts/PingFang.ttc", 0),
]
