"""Shared test fixtures: synthetic novels, characters, storyboards and art."""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
NTM = ROOT / "scripts" / "ntm.py"
sys.path.insert(0, str(ROOT / "scripts"))

from ntm import characters as chars_mod  # noqa: E402
from ntm import ingest as ingest_mod  # noqa: E402
from ntm import storyboard as storyboard_mod  # noqa: E402
from ntm.layouts import rects_for  # noqa: E402
from ntm.project import Project  # noqa: E402
from ntm.util import FontManager, read_json, write_json  # noqa: E402

# Fonts are discovered the same way the CLI does (NTM_FONT, then well-known
# Linux/macOS/Windows paths), so fixtures also run on CI instead of only on
# the Android device this project was built on.
_FONTS = FontManager()


def fixture_font(size: int):
    """CJK font for the demo fixtures, or None when this machine has none."""
    if not _FONTS.available:
        return None
    try:
        return _FONTS.font(size)
    except Exception:
        return None


def run(*args: str, input_text: str | None = None, check: bool = True) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env.pop("ARK_API_KEY", None)
    env.pop("NTM_IMAGE_API_KEY", None)
    env["PYTHONPATH"] = str(ROOT / "scripts")
    proc = subprocess.run(
        [sys.executable, str(NTM), *args],
        cwd=str(ROOT), input=input_text, text=True,
        capture_output=True, env=env, timeout=180,
    )
    if check and proc.returncode != 0:
        raise AssertionError(f"command failed ({proc.returncode}): {args}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")
    return proc


def make_project(tmp: Path, title: str = "测试漫画", text: str = "") -> Project:
    project = Project.create(tmp / "project", title=title, author="测试作者")
    if text:
        ingest_mod.ingest_text(project, text, source_name="test.txt")
        reading = ingest_mod.load_reading(project)
        for chunk in reading.get("chunks", []):
            ingest_mod.mark_read(project, chunk["id"])
    return project


def novel_text(chapters: int = 2, paragraphs: int = 3) -> str:
    parts = []
    for c in range(1, chapters + 1):
        parts.append(f"第{c}章 测试章节{c}\n")
        for p in range(paragraphs):
            parts.append(
                f"这是第{c}章的第{p + 1}段。林晚沿着旧街走，雨落在铁皮雨棚上。"
                f"她想起母亲留下的铜钥匙，也想起地下室里那张旧照片。"
                f"街角的灯忽明忽暗，远处有人叫她的名字。\n"
            )
        parts.append("\n")
    return "\n".join(parts)


def make_character(project: Project, cid: str, name: str, tier: str = "S",
                   outfits: list[dict[str, Any]] | None = None,
                   chapters: list[int] | None = None) -> dict[str, Any]:
    outfits = outfits or [{
        "id": "default", "name": "深蓝校服",
        "desc": "深蓝外套、白衬衫、灰裙、黑皮鞋",
        "chapters": chapters or [1], "reason": "日常",
    }]
    data = {
        "id": cid, "name": name, "role": "protagonist" if tier == "S" else "supporting",
        "tier": tier, "aliases": [], "first_appearance": {"chapter": 1, "scene": "雨夜"},
        "evidence": {"explicit": ["黑发"], "inferred": [], "unknown": []},
        "visual": {
            "age_range": "16-18", "gender": "female",
            "face": "鹅蛋脸偏瘦，下颌线清晰", "skin": "冷白皮",
            "eyes": "深棕色，眼尾微垂", "hair": "黑色齐肩，中分，发尾微卷",
            "build": "纤细，肩窄", "height_cm": 165,
            "accessories": ["左耳银色小钉"], "marks": ["右手虎口浅疤"],
            "palette": ["#1E2430", "#E8DCCB"], "expressions": ["警惕", "疲惫"],
            "outfits": outfits,
        },
        "consistency_token": f"{name}，17岁亚洲少女，鹅蛋脸偏瘦，冷白皮，黑发齐肩中分微卷、深棕瞳，左耳银色小钉",
        "refs": {"sheet": "", "face": "", "outfits": {}},
        "approved": False, "version": 1, "notes": "",
    }
    chars_mod.add(project, data)
    sheet = project.path("art", "characters", cid, "sheet.png")
    sheet.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (900, 1200), "white")
    dr = ImageDraw.Draw(img)
    font = fixture_font(36)
    dr.rectangle((50, 80, 850, 1100), outline="#222", width=4)
    dr.ellipse((360, 220, 540, 400), fill="#f0d0bc", outline="#222", width=3)
    dr.rectangle((300, 400, 600, 900), fill="#243b66", outline="#222", width=3)
    if font:
        dr.text((70, 40), f"{name} / DEMO SHEET", font=font, fill="#222")
    img.save(sheet)
    chars_mod.add_ref(project, cid, "sheet", sheet)
    if tier in {"S", "A"}:
        chars_mod.approve(project, cid)
    return chars_mod.get(project, cid)


def make_art(project: Project, chapter: int, page: int, panel: dict[str, Any],
             index: int = 0) -> Path:
    rel = panel["art"]
    dest = project.root / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    w, h = (1100, 700) if index % 3 == 0 else (900, 900)
    top = (20 + index * 12, 30 + index * 5, 60)
    bottom = (190, 130 + index * 10, 80)
    img = Image.new("RGB", (w, h))
    dr = ImageDraw.Draw(img)
    for y in range(h):
        t = y / h
        dr.line((0, y, w, y), fill=tuple(int(top[j] * (1 - t) + bottom[j] * t) for j in range(3)))
    dr.rectangle((0, int(h * 0.55), w, h), fill=(18, 20, 26))
    dr.ellipse((w // 2 - 40, int(h * 0.42), w // 2 + 40, int(h * 0.42) + 80), fill=(225, 200, 185))
    dr.rectangle((w // 2 - 90, int(h * 0.55), w // 2 + 90, h), fill=(35, 50, 80))
    # Light "DEMO" mark: these are pipeline fixtures, not generated manga art.
    font = fixture_font(22)
    if font:
        dr.text((12, 10), "DEMO FIXTURE", font=font, fill=(230, 230, 230))
    img.save(dest)
    return dest


def make_storyboard(project: Project, chapter: int, title: str,
                    page_specs: list[dict[str, Any]],
                    source_chapters: list[int] | None = None) -> dict[str, Any]:
    pages = []
    for p_index, spec in enumerate(page_specs, start=1):
        layout = spec.get("layout", "tier_1_2")
        rects = rects_for(layout, spec.get("panel_count"))
        page_type = spec.get("type", "standard")
        page_chars = []
        panels = []
        for i, rect in enumerate(rects):
            p_spec = (spec.get("panels") or [{}] * len(rects))[i] if i < len(spec.get("panels", [])) else {}
            entries = p_spec.get("characters", [])
            for e in entries:
                if e["id"] not in page_chars:
                    page_chars.append(e["id"])
            pid = f"p{i + 1:02d}"
            panel = {
                "id": pid, "rect": rect,
                "shot": p_spec.get("shot", "medium"),
                "angle": p_spec.get("angle", "eye"),
                "composition": p_spec.get("composition", f"画格{i + 1}，人物居中偏左，右上留白"),
                "action": p_spec.get("action", "站在雨中"),
                "expression": p_spec.get("expression", "警惕"),
                "characters": entries,
                "dialogue": p_spec.get("dialogue", []),
                "sfx": p_spec.get("sfx", []),
                "palette": "冷蓝 + 暖黄",
                "lighting": "侧逆光",
                "continuity": "同场景，服装连续",
                "art": f"art/panels/ch{chapter:03d}-p{p_index:03d}-{pid}.png",
            }
            panels.append(panel)
        pages.append({
            "page": p_index, "type": page_type, "layout": layout,
            "scene": spec.get("scene", "旧宅门口，夜雨"),
            "time": "夜", "location": spec.get("location", "lin_home"),
            "characters": page_chars, "panels": panels,
        })
    data = {
        "chapter": chapter, "title": title,
        "source_chapters": source_chapters or [chapter],
        "summary": "测试章节摘要", "must_keep": ["铜钥匙"],
        "adaptation_notes": [], "pages": pages,
    }
    storyboard_mod.save_chapter(project, data)
    for page in pages:
        for i, panel in enumerate(page["panels"]):
            make_art(project, chapter, int(page["page"]), panel, i)
    return data


def set_outline(project: Project, chapters: list[int], page_target: int = 2) -> None:
    write_json(project.path("state", "outline.json"), {"chapters": [
        {"chapter": c, "title": f"第{c}章", "source_chapters": [c],
         "summary": "测试摘要", "page_target": page_target, "status": "scripted",
         "must_keep": ["铜钥匙"]}
        for c in chapters
    ]})


def pdf_count(path: Path) -> int:
    import re
    data = path.read_bytes()
    counts = [int(x) for x in re.findall(rb"/Count\s+(\d+)", data)]
    return max(counts) if counts else 0


def pdf_mediabox(path: Path) -> str:
    import re
    return re.findall(rb"/MediaBox\s*\[([^\]]+)\]", path.read_bytes())[0].decode()
