"""Automated page/storyboard QC plus a human-approval gate."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from PIL import Image

from . import canon as canon_mod
from . import characters as chars_mod
from . import outline as outline_mod
from . import storyboard as storyboard_mod
from .ingest import load_reading
from .project import Project
from .util import now_iso, read_json, write_json, write_text


def _issue(level: str, code: str, message: str, chapter: int | None = None,
           page: int | None = None) -> dict[str, Any]:
    return {"level": level, "code": code, "message": message,
            "chapter": chapter, "page": page}


def _read_lettering(project: Project, chapter: int, page: int) -> dict[str, Any]:
    path = project.page_path(chapter, page).with_suffix(".lettering.json")
    return read_json(path, {}) or {}


def _check_page_image(project: Project, chapter: int, page: int) -> list[dict[str, Any]]:
    issues = []
    path = project.page_path(chapter, page)
    if not path.exists():
        return [_issue("FAIL", "PAGE_MISSING", f"页面不存在：{path.relative_to(project.root)}", chapter, page)]
    try:
        with Image.open(path) as img:
            img.load()
            if img.size != project.page_size:
                issues.append(_issue("FAIL", "PAGE_SIZE", f"页面尺寸 {img.size} != {project.page_size}", chapter, page))
            if img.mode != "RGB":
                issues.append(_issue("WARN", "PAGE_MODE", f"页面模式 {img.mode}，建议 RGB", chapter, page))
    except Exception as exc:
        issues.append(_issue("FAIL", "PAGE_CORRUPT", f"页面无法读取：{exc}", chapter, page))
    return issues


def run(project: Project, chapter: int | None = None, strict: bool = False) -> dict[str, Any]:
    issues: list[dict[str, Any]] = []
    issues += [_issue(i["level"], "CHARACTER", i["message"]) for i in chars_mod.validate(project, require_approved=True)]
    issues += [_issue(i["level"], "OUTLINE", i["message"]) for i in outline_mod.validate(project)]
    issues += [_issue(i["level"], "STORYBOARD", i["message"]) for i in storyboard_mod.validate(project)]
    issues += [_issue(i["level"], "CANON", i["message"]) for i in canon_mod.check(project)]

    reading = load_reading(project)
    if project.data.get("source", {}).get("chapters", 0):
        if not reading.get("complete"):
            issues.append(_issue("FAIL", "READING", "小说尚未读完；不得开始量产分镜/页面"))
    else:
        issues.append(_issue("WARN", "SOURCE", "尚未导入小说"))

    char_map = {c.get("id"): c for c in chars_mod.all_characters(project)}
    # iter_pages yields (chapter_data, page).
    pages = list(storyboard_mod.iter_pages(project))
    if not pages:
        issues.append(_issue("WARN", "PAGES", "没有分镜页面"))
    qc_store = read_json(project.path("state", "qc.json"), {"pages": {}}) or {"pages": {}}
    renders = read_json(project.path("state", "renders.json"), {"pages": {}}) or {"pages": {}}
    page_rows = []
    for data, page in pages:
        ch = int(data.get("chapter", 0))
        if chapter is not None and ch != chapter:
            continue
        page_no = int(page.get("page", 0))
        key = f"{ch:03d}:{page_no:03d}"
        page_issues: list[dict[str, Any]] = []
        render = renders.get("pages", {}).get(key)
        if not render:
            page_issues.append(_issue("FAIL", "NOT_RENDERED", "页面尚未 render", ch, page_no))
        if render and render.get("placeholder"):
            page_issues.append(_issue("FAIL", "PLACEHOLDER", "页面含占位图，不能交付", ch, page_no))
        page_issues += _check_page_image(project, ch, page_no)
        spread_ok = False
        if page.get("type") == "spread" and page.get("spread_art"):
            spread_path = project.root / page["spread_art"]
            if spread_path.exists():
                spread_ok = True
            else:
                page_issues.append(_issue("FAIL", "SPREAD_MISSING", f"跨页图不存在：{page['spread_art']}", ch, page_no))
        for panel in page.get("panels", []):
            art = panel.get("art")
            if art and not (project.root / art).exists() and not spread_ok:
                page_issues.append(_issue("FAIL", "ART_MISSING", f"{panel.get('id')} 画格图不存在：{art}", ch, page_no))
            for entry in panel.get("characters", []):
                cid = entry.get("id")
                char = char_map.get(cid)
                if char and char.get("tier") in {"S", "A"} and not char.get("approved"):
                    page_issues.append(_issue("FAIL", "CHAR_UNCONFIRMED", f"人物 {cid} 设定图未确认", ch, page_no))
        sidecar = _read_lettering(project, ch, page_no)
        for text in sidecar.get("issues", []):
            page_issues.append(_issue("FAIL", "LETTERING", text, ch, page_no))
        expected_balloons = sum(
            1 for panel in page.get("panels", [])
            for d in panel.get("dialogue", []) if d.get("kind", "speech") != "sfx"
        )
        actual_balloons = len(sidecar.get("balloons", []))
        if sidecar and expected_balloons != actual_balloons:
            page_issues.append(_issue(
                "FAIL", "BALLOON_COUNT",
                f"对白 {expected_balloons} 条，实际气泡 {actual_balloons} 个", ch, page_no,
            ))
        page_chars = sum(len(str(d.get("text", ""))) for p in page.get("panels", []) for d in p.get("dialogue", []))
        if page_chars > 120:
            page_issues.append(_issue("WARN", "TEXT_VOLUME", f"本页对白 {page_chars} 字，阅读压力大", ch, page_no))
        existing = qc_store.get("pages", {}).get(key, {})
        has_fail = bool([i for i in page_issues if i["level"] == "FAIL"])
        status = "fail" if has_fail else "auto_pass"
        if existing.get("status") == "pass" and not has_fail:
            status = "pass"
        qc_store.setdefault("pages", {})[key] = {
            **existing,
            "status": status,
            "auto_status": "auto_pass" if status != "fail" else "fail",
            "issues": page_issues,
            "checked_at": now_iso(),
        }
        issues += page_issues
        page_rows.append({
            "chapter": ch, "page": page_no, "issues": page_issues,
            "status": status, "balloons": actual_balloons, "dialogue_chars": page_chars,
        })
    qc_store["updated_at"] = now_iso()
    write_json(project.path("state", "qc.json"), qc_store)

    fails = [i for i in issues if i["level"] == "FAIL"]
    warns = [i for i in issues if i["level"] == "WARN"]
    report_lines = [
        "# 质检报告",
        "",
        f"- 项目：{project.title}",
        f"- 时间：{now_iso()}",
        f"- 页面范围：{'第' + str(chapter) + '章' if chapter else '全书'}",
        f"- FAIL：{len(fails)}；WARN：{len(warns)}",
        f"- 判定：{'FAIL' if fails or (strict and warns) else 'PASS（自动）'}",
        "",
        "> 注意：自动 PASS 不等于人工通过。人物相似度、手指、光影、剧情遗漏必须人/多模态复核。",
        "",
        "## 页面状态",
        "",
        "| 章 | 页 | 状态 | 气泡 | 对白字数 | 问题 |",
        "|---|---|---|---|---|---|",
    ]
    for row in page_rows:
        msg = "；".join(i["message"] for i in row["issues"]) or "无"
        report_lines.append(
            f"| {row['chapter']} | {row['page']} | {row['status']} | {row['balloons']} | {row['dialogue_chars']} | {msg} |"
        )
    report_lines += ["", "## FAIL 明细", ""]
    if fails:
        for item in fails:
            loc = f"ch{item.get('chapter')} p{item.get('page')}" if item.get("chapter") else ""
            report_lines.append(f"- [{item['code']}] {loc} {item['message']}")
    else:
        report_lines.append("- 无")
    report_lines += ["", "## WARN 明细", ""]
    if warns:
        for item in warns:
            loc = f"ch{item.get('chapter')} p{item.get('page')}" if item.get("chapter") else ""
            report_lines.append(f"- [{item['code']}] {loc} {item['message']}")
    else:
        report_lines.append("- 无")
    report_lines += [
        "",
        "## 人工复核清单",
        "",
        "- [ ] 人物脸/发型/瞳色与设定图一致。",
        "- [ ] 服装款式/状态/章节正确。",
        "- [ ] 手指、肢体、武器无畸形。",
        "- [ ] 无多余人物/物体。",
        "- [ ] 对白无错字/漏句，尾巴指对人。",
        "- [ ] 气泡不遮脸/手/关键道具。",
        "- [ ] 镜头连贯，空间关系正确。",
        "- [ ] 色彩/光影与前后页统一。",
        "- [ ] 关键剧情/台词未遗漏。",
        "- [ ] 无平台不适宜内容。",
        "",
        "人工确认：`python3 scripts/ntm.py qc <项目> --approve --chapter 1 --page 1 --notes \"已复核\"`",
        "",
    ]
    write_text(project.path("qc", "report.md"), "\n".join(report_lines))
    write_json(project.path("qc", "report.json"), {
        "generated_at": now_iso(), "chapter": chapter,
        "fails": fails, "warns": warns, "pages": page_rows, "strict": strict,
    })
    return {"ok": not fails and not (strict and warns), "fails": fails, "warns": warns, "pages": page_rows}


def approve(project: Project, chapter: int, page: int, notes: str = "") -> dict[str, Any]:
    key = f"{chapter:03d}:{page:03d}"
    store = read_json(project.path("state", "qc.json"), {"pages": {}}) or {"pages": {}}
    entry = store.setdefault("pages", {}).get(key, {})
    if not entry:
        raise RuntimeError("先运行 qc 生成自动检查结果")
    if any(i.get("level") == "FAIL" for i in entry.get("issues", [])):
        raise RuntimeError("该页仍有 FAIL，不能人工通过；先修复")
    entry["status"] = "pass"
    entry["human_approved_at"] = now_iso()
    entry["human_notes"] = notes
    store["pages"][key] = entry
    store["updated_at"] = now_iso()
    write_json(project.path("state", "qc.json"), store)
    return entry
