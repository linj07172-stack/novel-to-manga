"""Chapter plan."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .project import Project
from .util import read_json, write_json

STATUSES = {"planned", "scripted", "drawn", "qc", "done"}


class OutlineError(RuntimeError):
    pass


def path(project: Project) -> Path:
    return project.path("state", "outline.json")


def load(project: Project) -> dict[str, Any]:
    return read_json(path(project), {"chapters": []})


def save(project: Project, data: dict[str, Any]) -> None:
    write_json(path(project), data)


def set_from_file(project: Project, source: Path) -> dict[str, Any]:
    data = read_json(Path(source))
    if isinstance(data, list):
        data = {"chapters": data}
    if not isinstance(data, dict) or not isinstance(data.get("chapters"), list):
        raise OutlineError("outline JSON 必须是 {\"chapters\": [...]} 或章节数组")
    chapters = data["chapters"]
    if not chapters:
        raise OutlineError("outline 不能为空")
    seen = set()
    for i, ch in enumerate(chapters, start=1):
        num = int(ch.get("chapter", i))
        if num in seen:
            raise OutlineError(f"章节号重复：{num}")
        seen.add(num)
        ch["chapter"] = num
        ch.setdefault("title", f"第{num}章")
        ch.setdefault("source_chapters", [num])
        ch.setdefault("summary", "")
        ch.setdefault("page_target", 12)
        ch.setdefault("status", "planned")
        if ch["status"] not in STATUSES:
            raise OutlineError(f"第{num}章 status 非法：{ch['status']}")
        if int(ch["page_target"]) < 1:
            raise OutlineError(f"第{num}章 page_target 必须 ≥1")
    from .util import now_iso
    save(project, {"chapters": chapters, "updated_at": now_iso()})
    project.data.setdefault("production", {})["pages_planned"] = sum(int(c["page_target"]) for c in chapters)
    project.save()
    return {"chapters": chapters}


def validate(project: Project) -> list[dict[str, str]]:
    issues: list[dict[str, str]] = []
    data = load(project)
    chapters = data.get("chapters", [])
    if not chapters:
        issues.append({"level": "WARN", "message": "尚未编写章节规划 state/outline.json"})
    seen = set()
    for ch in chapters:
        num = ch.get("chapter")
        if num in seen:
            issues.append({"level": "FAIL", "message": f"章节号重复：{num}"})
        seen.add(num)
        if ch.get("status") not in STATUSES:
            issues.append({"level": "FAIL", "message": f"第{num}章 status 非法"})
        if not ch.get("summary"):
            issues.append({"level": "WARN", "message": f"第{num}章缺少摘要"})
        if int(ch.get("page_target", 0)) < 1:
            issues.append({"level": "FAIL", "message": f"第{num}章 page_target 非法"})
        if not ch.get("source_chapters"):
            issues.append({"level": "WARN", "message": f"第{num}章未映射原著章节"})
    return issues


def render_md(project: Project) -> str:
    data = load(project)
    lines = [
        "# 章节规划",
        "",
        "> 机器可读源：`state/outline.json`。本文件由 `ntm docs` 生成。",
        "",
        "| 章 | 标题 | 原著章节 | 页数目标 | 情绪曲线 | 必须保留 | 状态 |",
        "|---|---|---|---|---|---|---|",
    ]
    for ch in data.get("chapters", []):
        keep = "、".join(ch.get("must_keep", [])) or "-"
        lines.append(
            f"| {ch.get('chapter')} | {ch.get('title')} | {ch.get('source_chapters')} | "
            f"{ch.get('page_target')} | {ch.get('emotional_beat','')} | {keep} | {ch.get('status')} |"
        )
    lines += ["", "## 分章说明", ""]
    for ch in data.get("chapters", []):
        lines += [
            f"### 第{ch.get('chapter')}章 {ch.get('title')}",
            "",
            f"- 摘要：{ch.get('summary','')}",
            f"- 必须保留：{'、'.join(ch.get('must_keep', [])) or '待补充'}",
            f"- 改编说明：{'; '.join(ch.get('adaptation_notes', [])) or '无'}",
            "",
        ]
    return "\n".join(lines).rstrip() + "\n"
