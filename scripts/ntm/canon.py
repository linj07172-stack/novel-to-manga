"""Canon evidence ledger: keep source facts separate from inference."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .project import Project
from .util import (
    append_jsonl,
    contains_quote,
    load_jsonl,
    now_iso,
    short_id,
)


class CanonError(RuntimeError):
    pass


EVIDENCE = {"explicit", "inferred", "unknown"}


def ledger_path(project: Project) -> Path:
    return project.path("state", "canon.jsonl")


def entries(project: Project) -> list[dict[str, Any]]:
    return load_jsonl(ledger_path(project))


def _find_quote(project: Project, quote: str, chapter: int | None) -> tuple[int, str] | None:
    numbers = [chapter] if chapter else sorted(
        int(p.stem.split("-")[-1]) for p in project.path("novel", "chapters").glob("chapter-*.txt")
    )
    for number in numbers:
        path = project.chapter_path(number)
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        if contains_quote(text, quote):
            return number, path.relative_to(project.root).as_posix()
    return None


def add(
    project: Project,
    entry_type: str,
    subject: str,
    field: str,
    value: str,
    evidence: str,
    quote: str = "",
    chapter: int | None = None,
    note: str = "",
) -> dict[str, Any]:
    entry_type = entry_type.strip()
    subject = subject.strip()
    field = field.strip()
    value = value.strip()
    evidence = evidence.strip()
    if not entry_type or not subject or not field or not value:
        raise CanonError("type/subject/field/value 都不能为空")
    if evidence not in EVIDENCE:
        raise CanonError(f"evidence 必须是 {sorted(EVIDENCE)}")
    if evidence == "explicit" and not quote.strip():
        raise CanonError("explicit 条目必须提供 --quote 原文引句")
    if evidence == "inferred" and not note.strip():
        raise CanonError("inferred 条目必须提供 --note 推理依据")

    found_chapter = chapter
    source = ""
    if quote.strip():
        found = _find_quote(project, quote, chapter)
        if not found:
            raise CanonError("引句在指定章节/全书中找不到；请核对原文，不要凭印象写引句")
        found_chapter, source = found
    elif chapter:
        path = project.chapter_path(chapter)
        if path.exists():
            source = path.relative_to(project.root).as_posix()

    entry = {
        "id": short_id("c", f"{entry_type}|{subject}|{field}|{value}|{len(entries(project))}"),
        "type": entry_type,
        "subject": subject,
        "field": field,
        "value": value,
        "evidence": evidence,
        "quote": quote.strip(),
        "chapter": found_chapter,
        "source": source,
        "note": note.strip(),
        "created_at": now_iso(),
    }
    append_jsonl(ledger_path(project), entry)
    return entry


def check(project: Project) -> list[dict[str, str]]:
    issues: list[dict[str, str]] = []
    for entry in entries(project):
        label = f"{entry.get('type')}/{entry.get('subject')}/{entry.get('field')}"
        if entry.get("evidence") == "explicit":
            quote = str(entry.get("quote", ""))
            if not quote:
                issues.append({"level": "FAIL", "message": f"{label}: explicit 缺少引句"})
                continue
            found = _find_quote(project, quote, entry.get("chapter"))
            if not found:
                issues.append({"level": "FAIL", "message": f"{label}: 引句无法在原文中回查"})
        elif entry.get("evidence") == "inferred" and not entry.get("note"):
            issues.append({"level": "WARN", "message": f"{label}: inferred 缺少推理依据"})
        elif entry.get("evidence") not in EVIDENCE:
            issues.append({"level": "FAIL", "message": f"{label}: 非法 evidence 标签"})
    return issues


def find(project: Project, subject: str | None = None, entry_type: str | None = None) -> list[dict[str, Any]]:
    rows = entries(project)
    if subject:
        rows = [r for r in rows if r.get("subject") == subject]
    if entry_type:
        rows = [r for r in rows if r.get("type") == entry_type]
    return rows


def render_table(rows: list[dict[str, Any]]) -> str:
    lines = ["| 类型 | 对象 | 字段 | 值 | 证据 | 章节 | 引句/依据 |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        detail = r.get("quote") or r.get("note") or ""
        detail = detail.replace("|", "\\|").replace("\n", " ")
        if len(detail) > 80:
            detail = detail[:77] + "..."
        lines.append(
            f"| {r.get('type','')} | {r.get('subject','')} | {r.get('field','')} | "
            f"{r.get('value','')} | {r.get('evidence','')} | {r.get('chapter') or ''} | {detail} |"
        )
    return "\n".join(lines)
