"""Compose A5 manga pages: panel art + deterministic Chinese lettering."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont, ImageOps

from . import lettering
from .project import Project
from .storyboard import load_chapter
from .util import FontManager, cover_crop, now_iso, open_image, read_json, write_json

PAGE_BG = (247, 244, 236)
INK = (17, 17, 17)
BORDER = 5


class RenderError(RuntimeError):
    pass


def _abs_rect(project: Project, rect: list[float], bleed: bool = False) -> tuple[int, int, int, int]:
    page_w, page_h = project.page_size
    if bleed:
        x, y, w, h = 0, 0, page_w, page_h
    else:
        margin = int(project.spec.get("margin_px", 120))
        x, y = margin, margin
        w, h = page_w - margin * 2, page_h - margin * 2
    return (
        int(round(x + float(rect[0]) * w)),
        int(round(y + float(rect[1]) * h)),
        max(1, int(round(float(rect[2]) * w))),
        max(1, int(round(float(rect[3]) * h))),
    )


def _placeholder_art(w: int, h: int, label: str, sub: str, fonts: FontManager) -> Image.Image:
    w, h = max(32, w), max(32, h)
    # Fast vertical gradient without per-pixel Python loops.
    base = Image.linear_gradient("L").resize((w, h), Image.Resampling.BILINEAR)
    img = ImageOps.colorize(base, (38, 52, 72), (120, 143, 160)).convert("RGB")
    draw = ImageDraw.Draw(img)
    # Hatch pattern makes it unmistakably a placeholder.
    step = max(24, min(w, h) // 18)
    for x in range(-h, w, step * 2):
        draw.line((x, 0, x + h, h), fill=(255, 255, 255, 30), width=2)
    draw.rectangle((8, 8, w - 8, h - 8), outline=(230, 80, 70), width=max(3, min(w, h) // 120))
    # Simple silhouette so layout/readability can be judged.
    cx = w // 2
    head_r = max(12, min(w, h) // 12)
    draw.ellipse((cx - head_r, int(h * 0.30) - head_r, cx + head_r, int(h * 0.30) + head_r), fill=(32, 38, 46))
    draw.rounded_rectangle((cx - head_r * 2, int(h * 0.30) + head_r, cx + head_r * 2, int(h * 0.78)),
                           radius=head_r, fill=(32, 38, 46))
    font_big = fonts.font(max(20, min(w, h) // 12))
    font_small = fonts.font(max(14, min(w, h) // 26))
    _center_text(draw, w // 2, int(h * 0.10), "PLACEHOLDER", font_big, (255, 230, 220))
    _center_text(draw, w // 2, int(h * 0.86), "非最终画面 / DEMO", font_small, (255, 230, 220))
    _center_text(draw, w // 2, int(h * 0.92), f"{label} · {sub}", font_small, (255, 230, 220))
    return img


def _center_text(draw: ImageDraw.ImageDraw, cx: int, cy: int, text: str,
                 font: ImageFont.FreeTypeFont, fill: tuple[int, int, int]) -> None:
    bbox = draw.textbbox((0, 0), text, font=font)
    draw.text((cx - (bbox[2] - bbox[0]) / 2, cy - (bbox[3] - bbox[1]) / 2), text, font=font, fill=fill)


def _load_art(project: Project, panel: dict[str, Any], page: dict[str, Any],
              chapter: int, fonts: FontManager, placeholder: bool) -> tuple[Image.Image | None, bool, str]:
    """Returns (image, is_placeholder, issue)."""
    spread_art = page.get("spread_art")
    if page.get("type") == "spread" and spread_art and (project.root / spread_art).exists():
        try:
            wide = open_image(project.root / spread_art)
            half = wide.width // 2
            side = page.get("spread_side", "left")
            crop = (0, 0, half, wide.height) if side == "left" else (half, 0, wide.width, wide.height)
            return wide.crop(crop), False, ""
        except Exception as exc:
            return None, True, f"跨页图读取失败：{exc}"
    art = panel.get("art")
    if art and (project.root / art).exists():
        try:
            return open_image(project.root / art), False, ""
        except Exception as exc:
            return None, True, f"画格读取失败：{art} ({exc})"
    if placeholder:
        return None, True, "缺少画格，已用占位图"
    return None, True, f"缺少画格：{art or '(未指定)'}"


def _draw_missing(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int],
                  fonts: FontManager, label: str) -> None:
    x, y, w, h = box
    draw.rectangle((x, y, x + w, y + h), fill=(210, 205, 195), outline=(180, 40, 40), width=6)
    font = fonts.font(max(16, min(30, w // 12)))
    _center_text(draw, x + w // 2, y + h // 2, "MISSING ART", font, (140, 20, 20))
    _center_text(draw, x + w // 2, y + h // 2 + 40, label, fonts.font(18), (80, 50, 50))


def _page_number(project: Project, draw: ImageDraw.ImageDraw, page_no: int,
                 fonts: FontManager) -> None:
    page_w, page_h = project.page_size
    margin = int(project.spec.get("margin_px", 120))
    font = fonts.font(max(20, int(project.dpi * 0.075)))
    text = str(page_no)
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    ltr = project.direction == "ltr"
    outer_right = (page_no % 2 == 1) if ltr else (page_no % 2 == 0)
    x = page_w - margin - tw if outer_right else margin
    y = page_h - margin + max(18, (margin - th) // 2)
    draw.text((x, y), text, font=font, fill=(70, 70, 70))


def _draw_chapter_title(project: Project, page: dict[str, Any], chapter: int,
                        fonts: FontManager) -> Image.Image:
    page_w, page_h = project.page_size
    img = Image.new("RGB", (page_w, page_h), PAGE_BG)
    draw = ImageDraw.Draw(img)
    title = str(page.get("title") or page.get("scene") or "")
    # A restrained editorial chapter divider, not a poster.
    draw.rectangle((0, 0, page_w, page_h), fill=(30, 38, 48))
    draw.rectangle((70, 70, page_w - 70, page_h - 70), outline=(235, 226, 208), width=3)
    num_font = fonts.font(120)
    title_font = fonts.font(64)
    small = fonts.font(26)
    _center_text(draw, page_w // 2, int(page_h * 0.30), f"{chapter:02d}", num_font, (235, 226, 208))
    _center_text(draw, page_w // 2, int(page_h * 0.45), title, title_font, (255, 255, 255))
    _center_text(draw, page_w // 2, int(page_h * 0.56), "NOVEL TO MANGA", small, (190, 200, 210))
    return img


def _draw_sfx(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int],
              texts: list[str], fonts: FontManager, seed: int) -> list[dict[str, Any]]:
    return lettering.draw_sfx(draw, box, texts, fonts, seed)


def render_page(project: Project, chapter: int, page_no: int,
                placeholder: bool = False, force: bool = False) -> dict[str, Any]:
    data = load_chapter(project, chapter)
    page = next((p for p in data.get("pages", []) if int(p.get("page", 0)) == page_no), None)
    if not page:
        raise RenderError(f"第{chapter}章没有第{page_no}页")
    out_path = project.page_path(chapter, page_no)
    if out_path.exists() and not force:
        return {"skipped": True, "path": out_path.relative_to(project.root).as_posix()}
    fonts = FontManager(project.data.get("font"))
    if not fonts.available:
        raise RenderError("没有可用的 CJK 字体；请运行 ntm doctor，或设置 NTM_FONT")

    page_w, page_h = project.page_size
    if page.get("type") == "chapter_title":
        img = _draw_chapter_title(project, {**page, "title": data.get("title", "")}, chapter, fonts)
        lettering_data = {"issues": [], "balloons": [], "panels": []}
        placeholder_flag = False
        missing = False
    else:
        img = Image.new("RGB", (page_w, page_h), PAGE_BG)
        draw = ImageDraw.Draw(img)
        lettering_data = {"issues": [], "balloons": [], "panels": []}
        placeholder_flag = False
        missing = False
        layout = page.get("layout", "tier_1_2")
        for index, panel in enumerate(page.get("panels", [])):
            rect = panel.get("rect")
            if not isinstance(rect, list) or len(rect) != 4:
                from .layouts import rects_for
                rects = rects_for(layout)
                rect = rects[min(index, len(rects) - 1)]
            bleed = bool(panel.get("bleed"))
            box = _abs_rect(project, rect, bleed=bleed)
            x, y, w, h = box
            art, is_ph, issue = _load_art(project, panel, page, chapter, fonts, placeholder)
            if issue:
                lettering_data["issues"].append(issue)
            if art is None:
                _draw_missing(draw, box, fonts, f"{panel.get('id','?')}")
                placeholder_flag = True
                missing = True
            else:
                focal = panel.get("focal", [0.5, 0.5])
                if not (isinstance(focal, list) and len(focal) == 2):
                    focal = [0.5, 0.5]
                cropped = cover_crop(art, (w, h), (float(focal[0]), float(focal[1])))
                img.paste(cropped, (x, y))
                if is_ph:
                    placeholder_flag = True
            if panel.get("border", True) and not bleed:
                draw.rectangle((x, y, x + w, y + h), outline=INK, width=BORDER)
            # Lettering inside the panel, clipped by drawing after the art.
            balloons, issues = lettering.plan_panel(
                box, panel.get("dialogue", []) or [], fonts,
                base_px=int(project.spec.get("dialogue_px", 36)),
                min_px=int(project.spec.get("min_font_px", 26)),
            )
            for balloon in balloons:
                lettering.draw_balloon(draw, balloon)
            sfx = _draw_sfx(draw, box, panel.get("sfx", []) or [], fonts, index)
            lettering_data["issues"].extend(issues)
            lettering_data["balloons"].extend(lettering.plan_to_json(balloons, [])["balloons"])
            lettering_data["panels"].append({
                "id": panel.get("id"), "box": list(box),
                "art": panel.get("art"), "placeholder": is_ph,
                "sfx": sfx,
            })
        if page.get("type") != "cover":
            _page_number(project, draw, page_no, fonts)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "PNG", optimize=True)
    sidecar = out_path.with_suffix(".lettering.json")
    write_json(sidecar, {**lettering_data, "chapter": chapter, "page": page_no, "rendered_at": now_iso()})
    renders_path = project.path("state", "renders.json")
    renders = read_json(renders_path, {"pages": {}}) or {"pages": {}}
    key = f"{chapter:03d}:{page_no:03d}"
    renders.setdefault("pages", {})[key] = {
        "chapter": chapter, "page": page_no,
        "path": out_path.relative_to(project.root).as_posix(),
        "placeholder": placeholder_flag,
        "missing_art": missing,
        "issues": lettering_data["issues"],
        "width": page_w, "height": page_h,
        "rendered_at": now_iso(),
        "sha256": hashlib.sha256(out_path.read_bytes()).hexdigest() if out_path.exists() else "",
    }
    renders["updated_at"] = now_iso()
    write_json(renders_path, renders)
    return {
        "ok": True, "path": out_path.relative_to(project.root).as_posix(),
        "placeholder": placeholder_flag, "issues": lettering_data["issues"],
    }


def render_all(project: Project, chapter: int | None = None,
               placeholder: bool = False, force: bool = False) -> list[dict[str, Any]]:
    from .storyboard import load_chapter_files
    results = []
    for path in load_chapter_files(project):
        data = read_json(path, {}) or {}
        ch = int(data.get("chapter", 0))
        if chapter is not None and ch != chapter:
            continue
        for page in data.get("pages", []):
            results.append(render_page(project, ch, int(page.get("page", 1)), placeholder, force))
    return results
