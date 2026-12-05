"""Chinese lettering: wrapping, balloon fitting, placement and drawing."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from .constants import (
    ANCHORS,
    MAX_BALLOON_HEIGHT_RATIO,
    MAX_BALLOON_WIDTH_RATIO,
)
from .util import FontManager

INK = "#111111"
PAPER = "#FFFFFF"
NARRATION_FILL = "#F4EEDC"

NO_LINE_START = set("，。！？；：、）》」』】…—～,.!?;:%)]}")
NO_LINE_END = set("（《「『【([{")


class LetteringError(RuntimeError):
    pass


@dataclass
class TextLayout:
    lines: list[str]
    font: ImageFont.FreeTypeFont
    px: int
    line_height: int
    width: int
    height: int
    overflow: bool = False


@dataclass
class Balloon:
    text: str
    kind: str
    speaker: str
    box: tuple[int, int, int, int]
    text_box: tuple[int, int, int, int]
    tail: tuple[int, int] | None
    layout: TextLayout
    anchor: str = "tl"
    overlap: bool = False
    overflow: bool = False
    meta: dict[str, Any] = field(default_factory=dict)


def _text_size(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont) -> tuple[int, int]:
    if not text:
        return 0, 0
    bbox = draw.textbbox((0, 0), text, font=font)
    return max(0, bbox[2] - bbox[0]), max(0, bbox[3] - bbox[1])


def _tokens(text: str) -> list[str]:
    """Chinese per character, ASCII words kept together, spaces preserved."""
    out: list[str] = []
    buf = ""
    for ch in text:
        if ch.isascii() and (ch.isalnum() or ch in "_'’-"):
            buf += ch
        else:
            if buf:
                out.append(buf)
                buf = ""
            out.append(ch)
    if buf:
        out.append(buf)
    return out


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont,
              max_width: int) -> tuple[list[str], bool]:
    max_width = max(8, int(max_width))
    lines: list[str] = []
    overflow = False
    for paragraph in str(text).split("\n"):
        if not paragraph:
            lines.append("")
            continue
        line = ""
        for token in _tokens(paragraph):
            if token == " " and not line:
                continue
            candidate = line + token
            width, _ = _text_size(draw, candidate, font)
            if width <= max_width or not line:
                # A single token wider than the balloon: break it by characters.
                if width > max_width and not line and len(token) > 1:
                    for ch in token:
                        w2, _ = _text_size(draw, line + ch, font)
                        if w2 > max_width and line:
                            lines.append(line)
                            line = ch
                        else:
                            line += ch
                    continue
                line = candidate
                continue
            # Closing punctuation should not start a new line: keep it.
            if token and token[0] in NO_LINE_START:
                line = candidate
                overflow = overflow or _text_size(draw, line, font)[0] > max_width + font.size
                continue
            # Opening punctuation should not end a line: carry it down.
            if line and line[-1] in NO_LINE_END:
                carry = line[-1]
                line = line[:-1]
                if line:
                    lines.append(line)
                line = carry + token
                continue
            lines.append(line.rstrip())
            line = token.lstrip() if token.isspace() else token
        if line or not lines:
            lines.append(line.rstrip())
    # Remove blank leading/trailing lines caused by explicit newlines.
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    return (lines or [""]), overflow


def fit_text(draw: ImageDraw.ImageDraw, text: str, fonts: FontManager,
             max_width: int, max_height: int, base_px: int = 36,
             min_px: int = 26) -> TextLayout:
    if not fonts.available:
        raise LetteringError("没有可用的 CJK 字体；请运行 doctor 并安装/指定 --font")
    best: TextLayout | None = None
    px = max(min_px, base_px)
    while px >= min_px:
        font = fonts.font(px)
        lines, wrap_overflow = wrap_text(draw, text, font, max_width)
        line_height = int(round(px * 1.32))
        width = max((_text_size(draw, line, font)[0] for line in lines), default=0)
        height = line_height * max(1, len(lines))
        layout = TextLayout(lines, font, px, line_height, width, height, wrap_overflow)
        if width <= max_width and height <= max_height:
            return layout
        if best is None:
            best = layout
        px -= 2
    assert best is not None
    best.overflow = True
    return best


def _anchor_box(panel: tuple[int, int, int, int], bw: int, bh: int,
                anchor: str, margin: int = 12) -> tuple[int, int, int, int]:
    x, y, w, h = panel
    if anchor == "tl":
        return x + margin, y + margin, bw, bh
    if anchor == "tr":
        return x + w - margin - bw, y + margin, bw, bh
    if anchor == "bl":
        return x + margin, y + h - margin - bh, bw, bh
    if anchor == "br":
        return x + w - margin - bw, y + h - margin - bh, bw, bh
    if anchor == "tc":
        return x + (w - bw) // 2, y + margin, bw, bh
    if anchor == "bc":
        return x + (w - bw) // 2, y + h - margin - bh, bw, bh
    return x + margin, y + margin, bw, bh


def _clamp_box(box: tuple[int, int, int, int], panel: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    x, y, w, h = box
    px, py, pw, ph = panel
    x = max(px + 4, min(px + pw - w - 4, x))
    y = max(py + 4, min(py + ph - h - 4, y))
    return x, y, w, h


def _intersect(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> bool:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return not (ax + aw <= bx or bx + bw <= ax or ay + ah <= by or by + bh <= ay)


def _ellipse_edge(cx: float, cy: float, a: float, b: float,
                  target: tuple[float, float]) -> tuple[int, int]:
    dx = target[0] - cx
    dy = target[1] - cy
    if dx == 0 and dy == 0:
        return int(cx), int(cy + b)
    denom = math.sqrt((dx / max(1e-6, a)) ** 2 + (dy / max(1e-6, b)) ** 2)
    if denom == 0:
        return int(cx), int(cy)
    return int(cx + dx / denom), int(cy + dy / denom)


def _rect_edge(box: tuple[int, int, int, int], target: tuple[float, float]) -> tuple[int, int]:
    x, y, w, h = box
    cx, cy = x + w / 2, y + h / 2
    dx, dy = target[0] - cx, target[1] - cy
    if dx == 0 and dy == 0:
        return int(cx), y + h
    scale = min(
        (w / 2) / abs(dx) if dx else float("inf"),
        (h / 2) / abs(dy) if dy else float("inf"),
    )
    return int(cx + dx * scale), int(cy + dy * scale)


def _tail_target(panel: tuple[int, int, int, int], anchor: str,
                 explicit: tuple[float, float] | None) -> tuple[int, int]:
    x, y, w, h = panel
    if explicit:
        return int(x + max(0.0, min(1.0, explicit[0])) * w), int(y + max(0.0, min(1.0, explicit[1])) * h)
    if anchor in {"tl", "tc", "tr"}:
        return int(x + w * 0.5), int(y + h * 0.78)
    return int(x + w * 0.5), int(y + h * 0.28)


def plan_panel(panel_rect: tuple[int, int, int, int],
               dialogue: list[dict[str, Any]],
               fonts: FontManager,
               base_px: int = 36,
               min_px: int = 26) -> tuple[list[Balloon], list[str]]:
    """Fit and place all balloons for one panel. Coordinates are absolute."""
    issues: list[str] = []
    px, py, pw, ph = panel_rect
    if pw < 60 or ph < 60:
        return [], ["画格过小，无法排版"]
    # A throwaway draw is enough for measurement.
    measure = ImageDraw.Draw(Image.new("RGB", (8, 8), "white"))
    balloons: list[Balloon] = []
    for index, item in enumerate(dialogue):
        kind = item.get("kind", "speech")
        text = str(item.get("text", "")).strip()
        if kind == "sfx" or not text:
            continue
        ratio_w = 0.78 if kind == "narration" else MAX_BALLOON_WIDTH_RATIO
        ratio_h = 0.40 if kind == "narration" else MAX_BALLOON_HEIGHT_RATIO
        max_box_w = max(80, int(pw * ratio_w))
        max_box_h = max(60, int(ph * ratio_h))
        pad_x = 30 if kind == "narration" else 34
        pad_y = 22 if kind == "narration" else 26
        layout = fit_text(
            measure, text, fonts,
            max(40, max_box_w - pad_x * 2),
            max(40, max_box_h - pad_y * 2),
            base_px=base_px, min_px=min_px,
        )
        if kind == "narration":
            bw = layout.width + pad_x * 2
            bh = layout.height + pad_y * 2
        elif kind in {"shout"}:
            bw = int(layout.width * 1.35) + 56
            bh = int(layout.height * 1.45) + 54
        elif kind == "thought":
            bw = int(layout.width * 1.32) + 52
            bh = int(layout.height * 1.45) + 48
        else:
            # Ellipse: text rectangle must sit inside; generous factors avoid clipping.
            bw = int(layout.width * 1.38) + 46
            bh = int(layout.height * 1.55) + 40

        box_override = item.get("box")
        explicit_target = item.get("tail")
        if isinstance(box_override, list) and len(box_override) == 4:
            bx = int(px + float(box_override[0]) * pw)
            by = int(py + float(box_override[1]) * ph)
            bw = max(60, int(float(box_override[2]) * pw))
            bh = max(50, int(float(box_override[3]) * ph))
            chosen = None
            candidates = [(bx, by, bw, bh)]
        else:
            anchor = str(item.get("anchor", "")).strip()
            if anchor not in ANCHORS:
                if kind == "narration":
                    order = ["tc", "bc", "tl", "tr"]
                else:
                    order = ["tl", "tr", "bl", "br", "tc", "bc"]
                anchor = order[index % len(order)]
            candidates = [_anchor_box(panel_rect, bw, bh, a) for a in
                          ([anchor] + [a for a in ("tl", "tr", "bl", "br", "tc", "bc") if a != anchor])]
            chosen = anchor
        placed = None
        fallback = None
        for candidate in candidates:
            candidate = _clamp_box(candidate, panel_rect)
            overlap = any(_intersect(candidate, b.box) for b in balloons)
            if not overlap:
                placed = candidate
                break
            if fallback is None:
                fallback = candidate
        if placed is None:
            placed = fallback or _clamp_box((px + 8, py + 8, bw, bh), panel_rect)
            issues.append(f"气泡重叠：{text[:12]}")
        # For box overrides, shrink if it does not fit the requested area.
        if os_overflow := (placed[2] > pw - 8 or placed[3] > ph - 8):
            issues.append(f"气泡超出画格：{text[:12]}")
        target = _tail_target(panel_rect, chosen or "tl", explicit_target if isinstance(explicit_target, list) and len(explicit_target) == 2 else None)
        bx, by, bw, bh = placed
        # Store the target (mouth point), not an edge point; draw_balloon computes
        # the two edge intersections needed for a visible tail.
        tail = target if kind in {"speech", "shout", "thought"} else None
        # Text is centered inside the shape; for narration keep a little left padding.
        text_x = bx + (bw - layout.width) // 2
        text_y = by + (bh - layout.height) // 2
        overflow = layout.overflow or os_overflow or bw > pw or bh > ph
        if overflow:
            issues.append(f"文字溢出：{text[:12]}")
        balloons.append(Balloon(
            text=text, kind=kind, speaker=str(item.get("speaker", "")),
            box=(bx, by, bw, bh),
            text_box=(text_x, text_y, layout.width, layout.height),
            tail=tail, layout=layout, anchor=chosen or "box",
            overflow=overflow, overlap=any(_intersect(placed, b.box) for b in balloons),
            meta={"index": index},
        ))
    return balloons, issues


def _polygon_cloud(cx: float, cy: float, rx: float, ry: float, bumps: int = 14) -> list[tuple[int, int]]:
    points = []
    for i in range(bumps * 2):
        angle = math.pi * 2 * i / (bumps * 2)
        bump = 1.0 if i % 2 == 0 else 0.86
        points.append((int(cx + math.cos(angle) * rx * bump), int(cy + math.sin(angle) * ry * bump)))
    return points


def _polygon_burst(cx: float, cy: float, rx: float, ry: float, spikes: int = 12) -> list[tuple[int, int]]:
    points = []
    for i in range(spikes * 2):
        angle = math.pi * 2 * i / (spikes * 2) - math.pi / 2
        radius = 1.0 if i % 2 == 0 else 0.68
        points.append((int(cx + math.cos(angle) * rx * radius), int(cy + math.sin(angle) * ry * radius)))
    return points


def draw_balloon(draw: ImageDraw.ImageDraw, balloon: Balloon, outline: int = 4) -> None:
    x, y, w, h = balloon.box
    cx, cy = x + w / 2, y + h / 2
    kind = balloon.kind
    # Tail first, so the balloon body covers its base.
    if balloon.tail and kind in {"speech", "thought", "shout"}:
        tx, ty = balloon.tail
        if kind == "thought":
            # A short chain of bubbles toward the speaker, not a dotted line
            # across the whole panel.
            angle = math.atan2(ty - cy, tx - cx)
            ux, uy = math.cos(angle), math.sin(angle)
            edge = _ellipse_edge(cx, cy, w / 2, h / 2, (tx, ty))
            for radius, dist in ((9, 26), (7, 48), (5, 68)):
                bx = int(edge[0] + ux * dist)
                by = int(edge[1] + uy * dist)
                draw.ellipse((bx - radius, by - radius, bx + radius, by + radius),
                             fill=PAPER, outline=INK, width=max(2, outline - 1))
        else:
            # Two edge points around the direction to the mouth, so the tail has
            # a visible base. Using two nearly identical rays produces a hairline.
            angle = math.atan2(ty - cy, tx - cx)
            spread = 0.20 if kind == "shout" else 0.16
            if kind == "speech":
                ex1 = (int(cx + math.cos(angle - spread) * w / 2),
                       int(cy + math.sin(angle - spread) * h / 2))
                ex2 = (int(cx + math.cos(angle + spread) * w / 2),
                       int(cy + math.sin(angle + spread) * h / 2))
            else:
                # Rectangle: intersect the two rays with the box.
                def ray_edge(a: float) -> tuple[int, int]:
                    dx, dy = math.cos(a), math.sin(a)
                    scale = min(
                        (w / 2) / abs(dx) if abs(dx) > 1e-6 else float("inf"),
                        (h / 2) / abs(dy) if abs(dy) > 1e-6 else float("inf"),
                    )
                    return int(cx + dx * scale), int(cy + dy * scale)
                ex1, ex2 = ray_edge(angle - spread), ray_edge(angle + spread)
            # Keep the tail short: a manga tail points at the speaker, it does
            # not draw a spear across the panel to the mouth.
            bx0 = (ex1[0] + ex2[0]) / 2
            by0 = (ex1[1] + ex2[1]) / 2
            ux, uy = math.cos(angle), math.sin(angle)
            tip_len = 58 if kind == "shout" else 50
            tip = (int(bx0 + ux * tip_len), int(by0 + uy * tip_len))
            draw.polygon([ex1, tip, ex2], fill=PAPER, outline=INK)
            draw.line([ex1, tip, ex2], fill=INK, width=outline)
    if kind == "narration":
        draw.rectangle((x + 4, y + 5, x + w + 4, y + h + 5), fill="#D8D2C0")
        draw.rectangle((x, y, x + w, y + h), fill=NARRATION_FILL, outline=INK, width=max(3, outline - 1))
    elif kind == "thought":
        draw.polygon(_polygon_cloud(cx, cy, w / 2, h / 2), fill=PAPER, outline=INK)
        # PIL polygon outline is thin; add a second inset pass for a manga-weight line.
        draw.line(_polygon_cloud(cx, cy, w / 2 - 2, h / 2 - 2) + [_polygon_cloud(cx, cy, w / 2 - 2, h / 2 - 2)[0]],
                  fill=INK, width=max(2, outline - 1), joint="curve")
    elif kind == "shout":
        draw.polygon(_polygon_burst(cx, cy, w / 2, h / 2), fill=PAPER, outline=INK)
        draw.line(_polygon_burst(cx, cy, w / 2 - 3, h / 2 - 3) + [_polygon_burst(cx, cy, w / 2 - 3, h / 2 - 3)[0]],
                  fill=INK, width=max(2, outline - 2), joint="curve")
    else:
        draw.ellipse((x, y, x + w, y + h), fill=PAPER, outline=INK, width=outline)
    # Text
    lines = balloon.layout.lines
    line_height = balloon.layout.line_height
    total_h = line_height * len(lines)
    ty = cy - total_h / 2 + (line_height - balloon.layout.px) / 2
    for line in lines:
        tw, _ = _text_size(draw, line, balloon.layout.font)
        draw.text((cx - tw / 2, ty), line, font=balloon.layout.font, fill=INK)
        ty += line_height


def draw_sfx(draw: ImageDraw.ImageDraw, panel_rect: tuple[int, int, int, int],
             texts: list[str], fonts: FontManager, seed: int = 0) -> list[dict[str, Any]]:
    x, y, w, h = panel_rect
    out = []
    for i, text in enumerate(texts[:3]):
        text = str(text).strip()
        if not text:
            continue
        px = max(52, min(82, int(w * 0.09)))
        font = fonts.font(px, display=True)
        tw, th = _text_size(draw, text, font)
        left = x + int(w * (0.08 + 0.28 * ((i + seed) % 3)))
        top = y + int(h * (0.12 + 0.25 * ((i + seed) % 2)))
        left = max(x + 8, min(x + w - tw - 8, left))
        top = max(y + 8, min(y + h - th - 8, top))
        draw.text((left, top), text, font=font, fill=PAPER,
                  stroke_width=max(4, px // 10), stroke_fill=INK)
        out.append({"text": text, "box": [left, top, tw, th]})
    return out


def plan_to_json(balloons: list[Balloon], issues: list[str]) -> dict[str, Any]:
    return {
        "balloons": [
            {
                "text": b.text, "kind": b.kind, "speaker": b.speaker,
                "box": list(b.box), "tail": list(b.tail) if b.tail else None,
                "anchor": b.anchor, "overflow": b.overflow, "overlap": b.overlap,
                "font_px": b.layout.px, "lines": b.layout.lines,
            }
            for b in balloons
        ],
        "issues": issues,
    }
