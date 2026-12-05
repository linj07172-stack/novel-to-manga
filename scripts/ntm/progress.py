"""Progress computation, status and resume handoff."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from . import characters as chars_mod
from . import outline as outline_mod
from .ingest import load_reading
from .project import Project
from .util import append_jsonl, load_jsonl, now_iso, read_json


def _qc_pages(project: Project) -> dict[str, Any]:
    return read_json(project.path("state", "qc.json"), {}).get("pages", {})


def _renders(project: Project) -> dict[str, Any]:
    return read_json(project.path("state", "renders.json"), {}).get("pages", {})


def planned_pages(project: Project) -> list[tuple[int, int, dict[str, Any]]]:
    from .storyboard import load_chapter_files
    out: list[tuple[int, int, dict[str, Any]]] = []
    for path in load_chapter_files(project):
        data = read_json(path, {}) or {}
        chapter = int(data.get("chapter", 0))
        for page in data.get("pages", []):
            out.append((chapter, int(page.get("page", 0)), page))
    return sorted(out)


def compute(project: Project) -> dict[str, Any]:
    reading = load_reading(project)
    chunks = reading.get("chunks", [])
    completed = set(reading.get("completed", []))
    chars = chars_mod.all_characters(project)
    approved_main = [c for c in chars if c.get("tier") in {"S", "A"} and c.get("approved")]
    main = [c for c in chars if c.get("tier") in {"S", "A"}]
    outline_data = outline_mod.load(project)
    planned = planned_pages(project)
    renders = _renders(project)
    qc = _qc_pages(project)
    missing_art = 0
    for chapter, page_no, page in planned:
        if page.get("type") == "spread" and page.get("spread_art"):
            if not (project.root / page["spread_art"]).exists():
                missing_art += 1
            continue
        for panel in page.get("panels", []):
            art = panel.get("art")
            if art and not (project.root / art).exists():
                missing_art += 1

    current_chapter, current_page = 1, 1
    next_action = "导入小说"
    if project.data.get("source", {}).get("chapters", 0) == 0:
        next_action = "导入小说：ntm ingest"
    elif chunks and len(completed) < len(chunks):
        pending = next((c for c in chunks if c.get("id") not in completed), None)
        next_action = f"继续阅读 {pending.get('id') if pending else ''}"
    elif not chars:
        next_action = "人物建档"
    elif not outline_data.get("chapters"):
        next_action = "章节规划"
    elif not planned:
        next_action = "创建分镜"
    else:
        pending_page = None
        for chapter, page_no, page in planned:
            key = f"{chapter:03d}:{page_no:03d}"
            render = renders.get(key)
            qc_entry = qc.get(key)
            if not render or render.get("placeholder"):
                pending_page = (chapter, page_no, "渲染")
                break
            if qc_entry and qc_entry.get("status") in {"fail", "auto_fail"}:
                pending_page = (chapter, page_no, "修复 QC")
                break
            if not qc_entry:
                pending_page = (chapter, page_no, "QC")
                break
        if pending_page:
            current_chapter, current_page, action = pending_page
            next_action = f"第{current_chapter}章第{current_page}页：{action}"
        else:
            current_chapter, current_page = planned[-1][0], planned[-1][1]
            next_action = "全书页面已渲染/QC，导出 PDF" if not list(project.path("exports").glob("*.pdf")) else "全书完成，校对 PDF 并交付"

    data = {
        "chunks_total": len(chunks),
        "chunks_read": len(completed),
        "reading_complete": bool(reading.get("complete")),
        "characters": len(chars),
        "main_characters": len(main),
        "main_approved": len(approved_main),
        "outline_chapters": len(outline_data.get("chapters", [])),
        "pages_planned": len(planned),
        "pages_rendered": len(renders),
        "pages_placeholder": sum(1 for r in renders.values() if r.get("placeholder")),
        "pages_qc": sum(1 for r in qc.values() if r.get("status") in {"pass", "auto_pass"}),
        "pages_qc_fail": sum(1 for r in qc.values() if r.get("status") in {"fail", "auto_fail"}),
        "missing_art_panels": missing_art,
        "current_chapter": current_chapter,
        "current_page": current_page,
        "next_action": next_action,
    }
    project.data.setdefault("production", {}).update({
        "current_chapter": current_chapter,
        "current_page": current_page,
        "pages_planned": len(planned),
        "pages_rendered": len(renders),
        "pages_qc": data["pages_qc"],
    })
    project.save()
    return data


def add_note(project: Project, note: str) -> None:
    append_jsonl(project.path("state", "notes.jsonl"), {"at": now_iso(), "note": note})


def render_md(project: Project) -> str:
    s = compute(project)
    notes = load_jsonl(project.path("state", "notes.jsonl"))[-5:]
    lines = [
        "# 制作进度",
        "",
        "> 由 `ntm progress` 生成。新对话先读本文件，再运行 `ntm resume`。",
        "",
        "## 当前",
        "",
        f"- 章节：{s['current_chapter']}",
        f"- 页码：{s['current_page']}",
        f"- 下一动作：{s['next_action']}",
        "",
        "## 统计",
        "",
        f"- 阅读：{s['chunks_read']}/{s['chunks_total']} 块" + ("（已完成）" if s["reading_complete"] else ""),
        f"- 人物：{s['characters']} 人；主要人物设定确认 {s['main_approved']}/{s['main_characters']}",
        f"- 章节规划：{s['outline_chapters']} 章",
        f"- 分镜页数：{s['pages_planned']}",
        f"- 已渲染：{s['pages_rendered']}（占位 {s['pages_placeholder']}）",
        f"- QC 通过：{s['pages_qc']}；FAIL：{s['pages_qc_fail']}",
        f"- 缺画格：{s['missing_art_panels']}",
        "",
        "## 未完成",
        "",
    ]
    checklist = [
        ("小说导入", s["chunks_total"] > 0),
        ("全文阅读", s["reading_complete"]),
        ("人物设定", s["main_characters"] > 0 and s["main_approved"] == s["main_characters"]),
        ("章节规划", s["outline_chapters"] > 0),
        ("分镜", s["pages_planned"] > 0),
        ("页面渲染", s["pages_planned"] > 0 and s["pages_rendered"] >= s["pages_planned"] and s["pages_placeholder"] == 0),
        ("QC", s["pages_qc"] >= s["pages_planned"] and s["pages_qc_fail"] == 0),
        ("PDF 导出", any(project.path("exports").glob("*.pdf"))),
    ]
    for label, done in checklist:
        lines.append(f"- [{'x' if done else ' '}] {label}")
    lines += ["", "## 已知问题", ""]
    if s["pages_qc_fail"]:
        lines.append(f"- {s['pages_qc_fail']} 页 QC FAIL，见 `qc/report.md`。")
    if s["missing_art_panels"]:
        lines.append(f"- {s['missing_art_panels']} 个画格缺图。")
    if not lines[-1].startswith("-"):
        lines.append("- 无记录。")
    if notes:
        lines += ["", "## 最近记录", ""]
        for note in notes:
            lines.append(f"- {note.get('at','')} {note.get('note','')}")
    return "\n".join(lines).rstrip() + "\n"


def resume_text(project: Project) -> str:
    s = compute(project)
    style = read_json(project.path("state", "style.json"), {}) or {}
    chars = chars_mod.all_characters(project)
    main = [c for c in chars if c.get("tier") in {"S", "A"}]
    lines = [
        f"项目：{project.title}",
        f"原作：{project.author}",
        f"规格：A5 / {project.dpi}dpi / 全彩 / {'LTR' if project.direction == 'ltr' else 'RTL'}",
        f"画风：{style.get('style_name', project.spec.get('style',''))}",
        f"进度：第{s['current_chapter']}章 第{s['current_page']}页；"
        f"已渲染 {s['pages_rendered']}/{s['pages_planned']}，QC 通过 {s['pages_qc']}",
        f"阅读：{s['chunks_read']}/{s['chunks_total']}" + ("（完成）" if s["reading_complete"] else "（未完成）"),
        f"人物：{len(chars)} 人；主要设定确认 {s['main_approved']}/{len(main)}",
        f"下一动作：{s['next_action']}",
    ]
    if s["pages_qc_fail"]:
        lines.append(f"未解决问题：{s['pages_qc_fail']} 页 QC FAIL（qc/report.md）")
    if s["missing_art_panels"]:
        lines.append(f"缺画格：{s['missing_art_panels']} 个")
    # Next pending page details.
    from .storyboard import load_chapter_files
    for path in load_chapter_files(project):
        data = read_json(path, {}) or {}
        if int(data.get("chapter", 0)) != s["current_chapter"]:
            continue
        for page in data.get("pages", []):
            if int(page.get("page", 0)) != s["current_page"]:
                continue
            char_names = []
            for cid in page.get("characters", []):
                try:
                    char = chars_mod.get(project, cid)
                    outfit = chars_mod.outfit_for(char, s["current_chapter"])
                    char_names.append(f"{char.get('name')}（{outfit.get('name')}）")
                except Exception:
                    char_names.append(str(cid))
            lines.append(f"当前场景：{page.get('scene','')}")
            lines.append(f"出场：{'、'.join(char_names) or '未填'}")
            break
    return "\n".join(lines)


def status_text(project: Project) -> str:
    s = compute(project)
    return "\n".join(f"{k}: {v}" for k, v in s.items())
