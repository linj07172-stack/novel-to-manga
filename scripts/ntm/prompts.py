"""Image-generation prompt packs for 即梦 / Seedream and external backends."""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from . import characters as chars_mod
from .constants import IMAGE_MAX_SIDE, IMAGE_MIN_SIDE, MAX_IMAGE_REFS, MAX_PROMPT_CHARS, MAX_REF_BYTES
from .layouts import rects_for, shot_zh
from .project import Project
from .util import human_size, now_iso, read_json, write_json, write_text

NEGATIVE = (
    "文字，汉字，英文，签名，水印，logo，对白框，旁白框，漫画分格，多格拼图，边框，"
    "低清晰度，模糊，噪点，畸形手指，多余手指，多余手臂，肢体融合，重复人物，换脸，"
    "服装变色，发型变化，比例错误，透视错误，纯黑白，灰度，过度曝光，塑料皮肤，"
    "3D渲染，照片，写实，浓妆"
)


class PromptError(RuntimeError):
    pass


def _page_data(project: Project, chapter: int, page_no: int) -> tuple[dict[str, Any], dict[str, Any]]:
    from .storyboard import load_chapter
    data = load_chapter(project, chapter)
    page = next((p for p in data.get("pages", []) if int(p.get("page", 0)) == page_no), None)
    if not page:
        raise PromptError(f"第{chapter}章没有第{page_no}页")
    return data, page


def _rect_for(panel: dict[str, Any], layout: str, index: int) -> list[float]:
    rect = panel.get("rect")
    if isinstance(rect, list) and len(rect) == 4:
        return [float(x) for x in rect]
    rects = rects_for(layout)
    if index < len(rects):
        return rects[index]
    return [0.0, 0.0, 1.0, 1.0]


def _style_phrase(style: dict[str, Any]) -> str:
    name = style.get("style_name") or "现代彩色漫画"
    line = style.get("line") or "干净线稿"
    color = style.get("color") or "赛璐璐上色，肤色自然"
    # Keep this short: it is repeated in every 300-character prompt.
    return f"{name}，{line.split('，')[0]}，{color.split('，')[0]}"


def _location(project: Project, loc_id: str) -> dict[str, Any]:
    data = read_json(project.path("state", "locations.json"), {"locations": []})
    for loc in data.get("locations", []):
        if loc.get("id") == loc_id:
            return loc
    return {}


def _ref_size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0


def select_refs(project: Project, char_entries: list[dict[str, Any]], chapter: int,
                location_id: str = "", previous_panel: str = "") -> tuple[list[dict[str, str]], list[str]]:
    style = read_json(project.path("state", "style.json"), {}) or {}
    style_rel = style.get("refs", {}).get("style_board") or "art/style/style-board.png"
    candidates: list[dict[str, str]] = []
    if (project.root / style_rel).exists():
        candidates.append({"path": style_rel, "why": "全书画风 reference"})
    for entry in char_entries[:2]:
        cid = entry.get("id")
        if not cid:
            continue
        try:
            char = chars_mod.get(project, cid)
        except Exception:
            continue
        outfit = chars_mod.outfit_for(char, chapter)
        refs = char.get("refs", {}) or {}
        if refs.get("sheet"):
            candidates.append({"path": refs["sheet"], "why": f"{char.get('name')} 三视图/设定页"})
        oid = entry.get("outfit") or outfit.get("id")
        outfit_ref = (refs.get("outfits", {}) or {}).get(oid)
        if outfit_ref:
            candidates.append({"path": outfit_ref, "why": f"{char.get('name')} 服装 {oid}"})
        if refs.get("face"):
            candidates.append({"path": refs["face"], "why": f"{char.get('name')} 脸部特写"})
    loc = _location(project, location_id)
    if loc.get("ref") and (project.root / loc["ref"]).exists():
        candidates.append({"path": loc["ref"], "why": f"场景 {loc.get('name', location_id)}"})
    if previous_panel and (project.root / previous_panel).exists():
        candidates.append({"path": previous_panel, "why": "上一格同场景画面（锁空间/色调）"})
    # Deduplicate by path, keep priority.
    seen = set()
    unique = []
    for item in candidates:
        if item["path"] not in seen:
            seen.add(item["path"])
            unique.append(item)
    selected: list[dict[str, str]] = []
    total = 0
    warnings: list[str] = []
    for item in unique:
        size = _ref_size(project.root / item["path"])
        if len(selected) >= MAX_IMAGE_REFS:
            warnings.append(f"参考图超过 {MAX_IMAGE_REFS} 张，已丢弃：{item['path']}")
            continue
        if total + size > MAX_REF_BYTES:
            warnings.append(f"参考图总大小超过 10MB，已丢弃：{item['path']} ({human_size(size)})")
            continue
        selected.append(item)
        total += size
    return selected, warnings


def _image_size(rect: list[float]) -> tuple[str, str]:
    ratio = max(0.2, min(5.0, rect[2] / max(1e-6, rect[3])))
    if ratio >= 1:
        w = 2048
        h = int(round(w / ratio / 8) * 8)
        if h < IMAGE_MIN_SIDE:
            h = IMAGE_MIN_SIDE
            w = min(IMAGE_MAX_SIDE, int(round(h * ratio / 8) * 8))
    else:
        h = 2048
        w = int(round(h * ratio / 8) * 8)
        if w < IMAGE_MIN_SIDE:
            w = IMAGE_MIN_SIDE
            h = min(IMAGE_MAX_SIDE, int(round(w / ratio / 8) * 8))
    w = max(IMAGE_MIN_SIDE, min(IMAGE_MAX_SIDE, w))
    h = max(IMAGE_MIN_SIDE, min(IMAGE_MAX_SIDE, h))
    # Common ratio label (approx).
    common = {"1:1": 1.0, "4:3": 4 / 3, "3:4": 3 / 4, "16:9": 16 / 9, "9:16": 9 / 16}
    label = min(common, key=lambda k: abs(math.log(ratio / common[k])))
    return f"{w}x{h}", label


def _char_phrase(project: Project, entry: dict[str, Any], chapter: int, budget: int) -> str:
    cid = entry.get("id")
    try:
        char = chars_mod.get(project, cid)
    except Exception:
        return ""
    requested = entry.get("outfit")
    outfits = char.get("visual", {}).get("outfits", [])
    outfit = next((o for o in outfits if o.get("id") == requested), None) if requested else None
    if outfit is None:
        outfit = chars_mod.outfit_for(char, chapter)
    token = str(char.get("consistency_token") or chars_mod.build_token(char))
    token = token[:max(30, budget)]
    return f"{token}{chars_mod.outfit_prompt(char, outfit)}"


def build_panel_prompt(project: Project, chapter: int, page: dict[str, Any], panel: dict[str, Any],
                       index: int) -> dict[str, Any]:
    style = read_json(project.path("state", "style.json"), {}) or {}
    page_scene = page.get("scene", "")
    panel_chars = panel.get("characters", []) or []
    char_budget = max(35, 110 // max(1, len(panel_chars)))
    char_phrases = [p for p in (_char_phrase(project, e, chapter, char_budget) for e in panel_chars) if p]
    composition = panel.get("composition", "")
    action = panel.get("action", "")
    expression = panel.get("expression", "")
    if not expression:
        expression = "；".join(
            str(e.get("expression")) for e in panel_chars if e.get("expression")
        )
    lighting = panel.get("lighting", "")
    palette = panel.get("palette", "")
    shot = shot_zh(panel.get("shot", "medium"), panel.get("angle", "eye"))
    subject = "；".join(char_phrases) if char_phrases else "无人物，纯场景"
    body_parts = [
        _style_phrase(style) + "。",
        f"{shot}。",
        subject + "。",
        f"动作：{action}。" if action else "",
        f"表情：{expression}。" if expression else "",
        f"场景：{page_scene}。" if page_scene else "",
        f"构图：{composition}。" if composition else "",
        f"光线：{lighting}。" if lighting else "",
        f"色彩：{palette}。" if palette else "",
    ]
    body = "".join(p for p in body_parts if p)
    suffix = "人物与背景同一光源，精细透视，全彩，无文字，无对白框，无水印。"
    full = body + suffix
    truncated = False
    if len(full) > MAX_PROMPT_CHARS:
        body = body[: max(0, MAX_PROMPT_CHARS - len(suffix))]
        # Do not cut in the middle of the no-text suffix; body may end mid-phrase.
        body = body.rstrip("，。；：、 ")
        full = body + suffix
        truncated = True
    refs, ref_warnings = select_refs(project, panel_chars, chapter, page.get("location", ""), "")
    rect = _rect_for(panel, page.get("layout", "grid_2x2"), index)
    size, aspect = _image_size(rect)
    return {
        "id": panel.get("id", f"p{index + 1:02d}"),
        "prompt": full,
        "prompt_chars": len(full),
        "truncated": truncated,
        "negative": NEGATIVE,
        "refs": refs,
        "ref_warnings": ref_warnings,
        "size": size,
        "aspect": aspect,
        "shot": shot,
        "characters": [e.get("id") for e in panel_chars],
        "art": panel.get("art") or f"art/panels/ch{chapter:03d}-p{int(page.get('page', 1)):03d}-{panel.get('id','p01')}.png",
    }


def build_page_pack(project: Project, chapter: int, page_no: int) -> dict[str, Any]:
    data, page = _page_data(project, chapter, page_no)
    panels = []
    for i, panel in enumerate(page.get("panels", [])):
        panels.append(build_panel_prompt(project, chapter, page, panel, i))
    pack = {
        "chapter": chapter,
        "page": page_no,
        "title": data.get("title", ""),
        "scene": page.get("scene", ""),
        "layout": page.get("layout", ""),
        "type": page.get("type", "standard"),
        "generated_at": now_iso(),
        "panels": panels,
    }
    if page.get("type") == "spread":
        pack["spread"] = {
            "group": page.get("spread_group", ""),
            "side": page.get("spread_side", ""),
            "art": page.get("spread_art", ""),
            "note": "只生成一张 2:1 宽图，左右两页共享；不要分别生成两张。",
            "size": "4096x2048",
        }
    return pack


def render_pack_md(pack: dict[str, Any]) -> str:
    lines = [
        f"# 生图提示词 — 第{pack['chapter']}章 第{pack['page']}页",
        "",
        f"- 场景：{pack.get('scene','')}",
        f"- 版式：{pack.get('layout','')}",
        "- 生成要求：Seedream 4.0 / 即梦；2K 或 4K；无文字、无气泡、无水印。",
        "- 每格单独生成，不要一次生成整页多格。",
        "",
    ]
    if pack.get("spread"):
        sp = pack["spread"]
        lines += [
            "## 跨页大图（先生成这一张）",
            "",
            f"- 组：`{sp.get('group')}` / 本页：{sp.get('side')}",
            f"- 共享图：`{sp.get('art')}`",
            f"- 尺寸：{sp.get('size')}（2:1）",
            "- 左页/右页的中缝 8–12mm 内不要放脸、字、关键道具。",
            "- 生成一张宽图后保存到共享图路径，再分别 render 左右页。",
            "",
        ]
    for panel in pack.get("panels", []):
        lines += [
            f"## 画格 {panel['id']} — {panel['shot']}",
            "",
            f"- 画幅：{panel['aspect']}（{panel['size']}）",
            f"- 字符数：{panel['prompt_chars']}/300" + ("（已截断，检查是否丢失关键信息）" if panel.get("truncated") else ""),
            "",
            "**正向提示词**",
            "",
            "```text",
            panel["prompt"],
            "```",
            "",
            "**负向提示词**",
            "",
            "```text",
            panel["negative"],
            "```",
            "",
            "**参考图**（最多 5 张；按此顺序传入）",
            "",
        ]
        if panel["refs"]:
            for i, ref in enumerate(panel["refs"], start=1):
                lines.append(f"{i}. `{ref['path']}` — {ref['why']}")
        else:
            lines.append("- 无（首次生成/纯场景）")
        if panel.get("ref_warnings"):
            lines += ["", "参考图警告："] + [f"- {w}" for w in panel["ref_warnings"]]
        lines += [
            "",
            f"导入命令：`python3 scripts/ntm.py art import <项目> --chapter {pack['chapter']} "
            f"--page {pack['page']} --panel {panel['id']} <图片>`",
            "",
        ]
    lines += [
        "## 生成后检查",
        "",
        "- 脸/发型/瞳色/服装是否与设定图一致。",
        "- 是否出现文字、气泡、格线、水印。",
        "- 手指/肢体/武器是否畸形。",
        "- 是否多出人物或物体。",
        "- 人物是否给气泡留了负空间。",
        "",
    ]
    return "\n".join(lines)


def write_page_pack(project: Project, chapter: int, page_no: int) -> dict[str, Path]:
    pack = build_page_pack(project, chapter, page_no)
    out_dir = project.path("art", "prompts", f"chapter-{chapter:03d}")
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / f"page-{page_no:03d}.json"
    md_path = out_dir / f"page-{page_no:03d}.md"
    write_json(json_path, pack)
    write_text(md_path, render_pack_md(pack))
    return {"json": json_path, "md": md_path}
