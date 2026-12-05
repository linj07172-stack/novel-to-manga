"""Regenerate human-readable project documents from machine state."""
from __future__ import annotations

from typing import Any

from . import characters as chars_mod
from . import outline as outline_mod
from . import progress as progress_mod
from . import storyboard as storyboard_mod
from .project import Project
from .util import now_iso, read_json, write_text


def _style_md(project: Project) -> str:
    style = read_json(project.path("state", "style.json"), {}) or {}
    palette = style.get("palette", {}) or {}
    typo = style.get("typography", {}) or {}
    lines = [
        "# 画风与色彩指南",
        "",
        "> 机器可读源：`state/style.json`。用户确认后锁定；改版要评估返工。",
        "",
        "## 1. 主画风",
        "",
        f"- 名称：{style.get('style_name','')}",
        f"- 线条：{style.get('line','')}",
        f"- 上色：{style.get('color','')}",
        f"- 光影：{style.get('lighting','')}",
        f"- 眼睛：{style.get('eyes','')}",
        f"- 背景：{style.get('background','')}",
        f"- 禁止项：{'、'.join(style.get('forbidden', [])) or '无'}",
        f"- 用户确认：{'是' if style.get('approved') else '否'}",
        "",
        "## 2. 色彩体系",
        "",
        "| 用途 | 色值 |",
        "|---|---|",
    ]
    for key, value in palette.items():
        lines.append(f"| {key} | `{value}` |")
    lines += [
        "",
        "## 3. 字体与排版",
        "",
        f"- 对白字体：{typo.get('dialogue_font') or '运行时检测 CJK 字体'}",
        f"- 旁白字体：{typo.get('narration_font') or '同对白'}",
        f"- 拟声词字体：{typo.get('sfx_font') or '显示字体'}",
        f"- 对白字号：{typo.get('dialogue_px', 36)}px @300dpi；最小 {typo.get('min_px', 26)}px",
        "- 页边距/装订线：见 `project.json` 的 `margin_px` / `gutter_px`",
        "",
        "## 4. 参考图",
        "",
        "- Style board：`art/style/style-board.png`（若存在）",
        "- 人物参考图：见 `characters.md`",
        "",
    ]
    return "\n".join(lines)


def _project_md(project: Project, stats: dict[str, Any]) -> str:
    spec = project.spec
    backend = project.data.get("image_backend", {}) or {}
    lines = [
        f"# {project.title} — 漫画项目",
        "",
        "> 本文件由 `ntm docs` 生成；机器状态在 `project.json`。",
        "",
        "## 基本信息",
        "",
        f"- 原作：{project.author}",
        f"- 规格：{spec.get('trim','A5')} / {project.dpi}dpi / 全彩 / "
        f"{'从左向右' if project.direction == 'ltr' else '从右向左'}",
        f"- 画布：{project.page_size[0]}×{project.page_size[1]} px",
        f"- 画风：{spec.get('style','')}",
        f"- 生图后端：{backend.get('mode','')} / {backend.get('model','')}",
        f"- 创建：{project.data.get('created_at','')}",
        f"- 更新：{now_iso()}",
        "",
        "## 当前状态",
        "",
        "| 项目 | 状态 |",
        "|---|---|",
        f"| 小说导入 | {project.data.get('source',{}).get('chapters',0)} 章 / "
        f"{project.data.get('source',{}).get('chars',0)} 字 |",
        f"| 全文阅读 | {stats['chunks_read']}/{stats['chunks_total']} 块"
        f"{'（完成）' if stats['reading_complete'] else ''} |",
        f"| 人物 | {stats['characters']} 人；主要设定确认 {stats['main_approved']}/{stats['main_characters']} |",
        f"| 章节规划 | {stats['outline_chapters']} 章 |",
        f"| 分镜 | {stats['pages_planned']} 页 |",
        f"| 已渲染 | {stats['pages_rendered']} 页（占位 {stats['pages_placeholder']}） |",
        f"| QC | 通过 {stats['pages_qc']} / FAIL {stats['pages_qc_fail']} |",
        f"| 下一动作 | {stats['next_action']} |",
        "",
        "## 文件地图",
        "",
        "- `progress.md`：先读这个。",
        "- `characters.md` / `worldbuilding.md` / `timeline.md`：设定。",
        "- `outline.md` / `storyboard.md`：章节与分镜索引。",
        "- `style-guide.md`：画风/色彩/字体。",
        "- `state/`：机器可读真相。",
        "- `art/prompts/`：逐格提示词。",
        "- `pages/`：排版后的 A5 页面。",
        "- `exports/`：PDF/PNG。",
        "- `qc/report.md`：质检结果。",
        "",
        "## 恢复命令",
        "",
        "```bash",
        "python3 <SKILL_DIR>/scripts/ntm.py resume .",
        "```",
        "",
    ]
    return "\n".join(lines)


def regenerate(project: Project) -> list[str]:
    stats = progress_mod.compute(project)
    written = []
    write_text(project.path("project.md"), _project_md(project, stats))
    written.append("project.md")
    write_text(project.path("characters.md"), chars_mod.render_md(project))
    written.append("characters.md")
    write_text(project.path("outline.md"), outline_mod.render_md(project))
    written.append("outline.md")
    write_text(project.path("storyboard.md"), storyboard_mod.index_md(project))
    written.append("storyboard.md")
    write_text(project.path("progress.md"), progress_mod.render_md(project))
    written.append("progress.md")
    write_text(project.path("style-guide.md"), _style_md(project))
    written.append("style-guide.md")
    return written
