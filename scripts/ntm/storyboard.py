"""Storyboard loading, generation and validation."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from . import characters as chars_mod
from .constants import (
    ANGLES,
    DIALOGUE_KINDS,
    MAX_DIALOGUE_CHARS_PER_BUBBLE,
    MAX_DIALOGUE_CHARS_PER_PAGE,
    PAGE_TYPES,
    SHOTS,
)
from .layouts import LAYOUTS, rects_for
from .project import Project
from .util import now_iso, read_json, safe_relpath, write_json

AUTO_LAYOUTS = [
    "tier_1_2", "dialogue_3", "action_5", "focus_1_3",
    "grid_2x2", "strip_3", "tier_2_1", "psych_4",
]


class StoryboardError(RuntimeError):
    pass


def load_chapter_files(project: Project) -> list[Path]:
    return sorted(project.path("state", "storyboard").glob("chapter-*.json"))


def load_chapter(project: Project, chapter: int) -> dict[str, Any]:
    path = project.storyboard_path(chapter)
    data = read_json(path)
    if data is None:
        raise StoryboardError(f"第{chapter}章分镜不存在：{path}")
    return data


def save_chapter(project: Project, data: dict[str, Any]) -> None:
    chapter = int(data.get("chapter", 0))
    if chapter < 1:
        raise StoryboardError("chapter 必须 ≥1")
    data["updated_at"] = now_iso()
    write_json(project.storyboard_path(chapter), data)


def _default_panel(page_no: int, index: int, rect: list[float], chapter: int) -> dict[str, Any]:
    pid = f"p{index + 1:02d}"
    return {
        "id": pid,
        "rect": [round(float(x), 4) for x in rect],
        "shot": "medium",
        "angle": "eye",
        "composition": "",
        "action": "",
        "expression": "",
        "characters": [],
        "dialogue": [],
        "sfx": [],
        "palette": "",
        "lighting": "",
        "continuity": "",
        "art": f"art/panels/ch{chapter:03d}-p{page_no:03d}-{pid}.png",
    }


def new_chapter(project: Project, chapter: int, title: str, pages: int,
                layout: str | None = None, source_chapters: list[int] | None = None,
                force: bool = False) -> dict[str, Any]:
    if pages < 1:
        raise StoryboardError("pages 必须 ≥1")
    path = project.storyboard_path(chapter)
    if path.exists() and not force:
        raise StoryboardError(f"第{chapter}章分镜已存在；使用 --force 覆盖")
    if layout and layout not in LAYOUTS:
        raise StoryboardError(f"未知 layout：{layout}")
    page_list = []
    for i in range(1, pages + 1):
        use_layout = layout or AUTO_LAYOUTS[(i - 1) % len(AUTO_LAYOUTS)]
        rects = rects_for(use_layout)
        page_type = "standard"
        if use_layout in {"splash", "spread_half"}:
            page_type = "splash"
        page_list.append({
            "page": i,
            "type": page_type,
            "layout": use_layout,
            "scene": "",
            "time": "",
            "location": "",
            "characters": [],
            "panels": [_default_panel(i, j, rect, chapter) for j, rect in enumerate(rects)],
        })
    data = {
        "chapter": chapter,
        "title": title,
        "source_chapters": source_chapters or [chapter],
        "summary": "",
        "must_keep": [],
        "adaptation_notes": [],
        "pages": page_list,
        "created_at": now_iso(),
    }
    save_chapter(project, data)
    return data


def add_page(project: Project, chapter: int, page: int | None = None,
             layout: str = "tier_1_2", page_type: str = "standard") -> dict[str, Any]:
    data = load_chapter(project, chapter)
    if layout not in LAYOUTS:
        raise StoryboardError(f"未知 layout：{layout}")
    if page is None:
        page = max((int(p.get("page", 0)) for p in data.get("pages", [])), default=0) + 1
    if any(int(p.get("page", 0)) == page for p in data.get("pages", [])):
        raise StoryboardError(f"第{chapter}章第{page}页已存在")
    rects = rects_for(layout)
    item = {
        "page": page,
        "type": page_type,
        "layout": layout,
        "scene": "",
        "time": "",
        "location": "",
        "characters": [],
        "panels": [_default_panel(page, i, rect, chapter) for i, rect in enumerate(rects)],
    }
    data.setdefault("pages", []).append(item)
    data["pages"].sort(key=lambda p: int(p.get("page", 0)))
    save_chapter(project, data)
    return item


def iter_pages(project: Project):
    for path in load_chapter_files(project):
        data = read_json(path, {}) or {}
        for page in data.get("pages", []):
            yield data, page


def validate(project: Project) -> list[dict[str, str]]:
    issues: list[dict[str, str]] = []
    char_list = chars_mod.all_characters(project)
    char_ids = {c.get("id") for c in char_list}
    char_map = {c.get("id"): c for c in char_list}
    files = load_chapter_files(project)
    if not files:
        issues.append({"level": "WARN", "message": "尚未创建任何分镜"})
    seen_chapters = set()
    for path in files:
        try:
            data = read_json(path)
        except Exception as exc:
            issues.append({"level": "FAIL", "message": f"{path.name} JSON 损坏：{exc}"})
            continue
        if not isinstance(data, dict):
            issues.append({"level": "FAIL", "message": f"{path.name} 不是对象"})
            continue
        chapter = int(data.get("chapter", 0))
        if chapter in seen_chapters:
            issues.append({"level": "FAIL", "message": f"章节号重复：{chapter}"})
        seen_chapters.add(chapter)
        if path.name != f"chapter-{chapter:03d}.json":
            issues.append({"level": "WARN", "message": f"{path.name} 与 chapter={chapter} 不一致"})
        if not data.get("title"):
            issues.append({"level": "FAIL", "message": f"第{chapter}章缺少标题"})
        pages = data.get("pages", [])
        if not pages:
            issues.append({"level": "FAIL", "message": f"第{chapter}章没有页面"})
            continue
        nums = [int(p.get("page", 0)) for p in pages]
        if nums != list(range(1, max(nums) + 1)):
            issues.append({"level": "FAIL", "message": f"第{chapter}章页码不连续/重复：{nums}"})
        last_layout = None
        repeat = 0
        for page in pages:
            page_no = int(page.get("page", 0))
            prefix = f"ch{chapter} p{page_no}"
            page_type = page.get("type", "standard")
            if page_type not in PAGE_TYPES:
                issues.append({"level": "FAIL", "message": f"{prefix}: page.type 非法 {page_type}"})
            layout = page.get("layout")
            if layout not in LAYOUTS:
                issues.append({"level": "FAIL", "message": f"{prefix}: layout 未知 {layout}"})
                cap = 99
            else:
                cap = len(LAYOUTS[layout]["rects"])
            panels = page.get("panels", [])
            if not panels:
                issues.append({"level": "FAIL", "message": f"{prefix}: 没有画格"})
                continue
            if len(panels) > cap and layout != "inset":
                issues.append({"level": "FAIL", "message": f"{prefix}: {layout} 只有 {cap} 格，却有 {len(panels)} 格"})
            if last_layout == layout:
                repeat += 1
            else:
                repeat = 1
            last_layout = layout
            if repeat >= 3 and page_type == "standard":
                issues.append({"level": "FAIL", "message": f"{prefix}: 连续 {repeat} 页使用 {layout}，版式重复"})
            pids = set()
            page_chars = set(page.get("characters", []))
            used_chars = set()
            page_dialogue_chars = 0
            total_bubbles = 0
            for panel in panels:
                pid = str(panel.get("id", ""))
                if not pid:
                    issues.append({"level": "FAIL", "message": f"{prefix}: 画格缺少 id"})
                if pid in pids:
                    issues.append({"level": "FAIL", "message": f"{prefix}: 画格 id 重复 {pid}"})
                pids.add(pid)
                shot = panel.get("shot")
                angle = panel.get("angle")
                if shot not in SHOTS:
                    issues.append({"level": "FAIL", "message": f"{prefix} {pid}: shot 非法 {shot}"})
                if angle not in ANGLES:
                    issues.append({"level": "FAIL", "message": f"{prefix} {pid}: angle 非法 {angle}"})
                rect = panel.get("rect")
                if rect is not None:
                    if (not isinstance(rect, list) or len(rect) != 4 or
                            any(not isinstance(v, (int, float)) for v in rect) or
                            any(v < 0 or v > 1 for v in rect) or rect[2] <= 0 or rect[3] <= 0):
                        issues.append({"level": "FAIL", "message": f"{prefix} {pid}: rect 非法"})
                if not panel.get("composition"):
                    issues.append({"level": "WARN", "message": f"{prefix} {pid}: 缺少构图说明"})
                if not panel.get("action"):
                    issues.append({"level": "WARN", "message": f"{prefix} {pid}: 缺少动作说明"})
                for entry in panel.get("characters", []):
                    cid = entry.get("id")
                    if cid not in char_ids:
                        issues.append({"level": "FAIL", "message": f"{prefix} {pid}: 未建档人物 {cid}"})
                        continue
                    used_chars.add(cid)
                    char = char_map[cid]
                    oid = entry.get("outfit")
                    outfit_ids = {o.get("id") for o in char.get("visual", {}).get("outfits", [])}
                    if oid and oid not in outfit_ids:
                        issues.append({"level": "FAIL", "message": f"{prefix} {pid}: 服装 {oid} 未登记"})
                    elif oid:
                        outfit = next(o for o in char["visual"]["outfits"] if o.get("id") == oid)
                        if chapter not in [int(x) for x in outfit.get("chapters", [])]:
                            issues.append({
                                "level": "FAIL",
                                "message": f"{prefix} {pid}: 服装 {oid} 未标适用第{chapter}章",
                            })
                for line in panel.get("dialogue", []):
                    text = str(line.get("text", "")).strip()
                    kind = line.get("kind", "speech")
                    speaker = line.get("speaker", "")
                    if not text:
                        issues.append({"level": "FAIL", "message": f"{prefix} {pid}: 空对白"})
                        continue
                    total_bubbles += 1
                    page_dialogue_chars += len(text)
                    if len(text) > MAX_DIALOGUE_CHARS_PER_BUBBLE:
                        issues.append({
                            "level": "WARN",
                            "message": f"{prefix} {pid}: 气泡 {len(text)} 字，超过 {MAX_DIALOGUE_CHARS_PER_BUBBLE} 字",
                        })
                    if kind not in DIALOGUE_KINDS:
                        issues.append({"level": "FAIL", "message": f"{prefix} {pid}: 对白类型非法 {kind}"})
                    if speaker not in char_ids and speaker not in {"narrator", ""}:
                        issues.append({"level": "FAIL", "message": f"{prefix} {pid}: 说话人未建档 {speaker}"})
                    if kind == "speech" and speaker not in char_ids:
                        issues.append({"level": "FAIL", "message": f"{prefix} {pid}: speech 必须有具体说话人"})
                art = panel.get("art")
                if art:
                    try:
                        safe_relpath(art)
                    except ValueError as exc:
                        issues.append({"level": "FAIL", "message": f"{prefix} {pid}: {exc}"})
            if page_dialogue_chars > MAX_DIALOGUE_CHARS_PER_PAGE:
                issues.append({
                    "level": "WARN",
                    "message": f"{prefix}: 本页对白 {page_dialogue_chars} 字，超过 {MAX_DIALOGUE_CHARS_PER_PAGE} 字",
                })
            if not panels[0].get("dialogue") and not any(p.get("dialogue") for p in panels) and page_type not in {"silent", "splash"}:
                issues.append({"level": "WARN", "message": f"{prefix}: 本页无对白也无旁白（若是 silent 请改 type）"})
            if page_chars and not used_chars:
                issues.append({"level": "WARN", "message": f"{prefix}: page.characters 列了人物但画格未使用"})
            for cid in used_chars - page_chars:
                issues.append({"level": "WARN", "message": f"{prefix}: 画格使用人物 {cid} 但 page.characters 未列"})
            if page_type == "spread":
                if not page.get("spread_group") or page.get("spread_side") not in {"left", "right"}:
                    issues.append({"level": "FAIL", "message": f"{prefix}: spread 需要 spread_group 与 left/right"})
                if not page.get("spread_art"):
                    issues.append({"level": "FAIL", "message": f"{prefix}: spread 缺少 spread_art"})
                elif not (project.root / page["spread_art"]).exists():
                    issues.append({"level": "WARN", "message": f"{prefix}: spread_art 文件尚不存在"})
        # Spread pairing
        by_page = {int(p.get("page", 0)): p for p in pages}
        for page in pages:
            if page.get("type") != "spread":
                continue
            page_no = int(page.get("page", 0))
            other_no = page_no + 1 if page.get("spread_side") == "left" else page_no - 1
            other = by_page.get(other_no)
            if not other or other.get("type") != "spread" or other.get("spread_group") != page.get("spread_group"):
                issues.append({
                    "level": "FAIL",
                    "message": f"ch{chapter} p{page_no}: 跨页没有配对的另一半",
                })
    return issues


def index_md(project: Project) -> str:
    renders = read_json(project.path("state", "renders.json"), {}).get("pages", {})
    lines = [
        "# 分镜索引",
        "",
        "> 机器可读源：`state/storyboard/chapter-*.json`。本文件由 `ntm storyboard index` 生成。",
        "",
    ]
    for path in load_chapter_files(project):
        data = read_json(path, {}) or {}
        chapter = data.get("chapter", "?")
        lines += [f"## 第{chapter}章 {data.get('title','')}", "",
                  "| 页 | 类型 | 布局 | 场景 | 画格 | 字数 | 渲染 |", "|---|---|---|---|---|---|---|"]
        for page in data.get("pages", []):
            page_no = page.get("page")
            key = f"{int(chapter):03d}:{int(page_no):03d}" if isinstance(chapter, int) else ""
            dialogue = sum(len(str(d.get("text", ""))) for p in page.get("panels", []) for d in p.get("dialogue", []))
            done = "是" if key in renders else "否"
            lines.append(
                f"| {page_no} | {page.get('type')} | {page.get('layout')} | {page.get('scene','')} | "
                f"{len(page.get('panels', []))} | {dialogue} | {done} |"
            )
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"
