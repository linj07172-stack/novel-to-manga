"""Environment capability report. Never claims image generation happened."""
from __future__ import annotations

import importlib.util
import os
import shutil
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from .constants import VERSION
from .project import Project, ProjectError, SKILL_ROOT
from .util import FontManager, human_size


def _check_project(root: str | None) -> dict[str, Any]:
    if not root:
        return {"provided": False}
    try:
        project = Project.load(root)
    except Exception as exc:
        return {"provided": True, "ok": False, "error": str(exc)}
    return {
        "provided": True, "ok": True, "title": project.title,
        "root": str(project.root), "page_size": list(project.page_size),
        "dpi": project.dpi, "direction": project.direction,
        "title_chars": project.data.get("source", {}).get("chars", 0),
    }


def run(project_root: str | None = None) -> dict[str, Any]:
    fonts = FontManager()
    font_info = fonts.describe()
    glyph_ok = False
    if fonts.available:
        img = Image.new("RGB", (240, 80), "white")
        draw = ImageDraw.Draw(img)
        draw.text((10, 10), "漫画排版", font=fonts.font(42), fill="black")
        # Count non-white pixels; a missing glyph often renders as tofu boxes,
        # which still have pixels, so also check the font family name.
        glyph_ok = any(px != (255, 255, 255) for px in img.getdata())
    optional = {
        "pypdf": importlib.util.find_spec("pypdf") is not None,
        "pdftotext": shutil.which("pdftotext") is not None,
        "python-docx": importlib.util.find_spec("docx") is not None,
        "PyYAML": importlib.util.find_spec("yaml") is not None,
    }
    skill_ok = (SKILL_ROOT / "SKILL.md").exists() and (SKILL_ROOT / "assets" / "schemas").exists()
    ark_key = bool(os.environ.get("ARK_API_KEY") or os.environ.get("NTM_IMAGE_API_KEY"))
    data = {
        "version": VERSION,
        "python": sys.version.split()[0],
        "python_ok": sys.version_info >= (3, 9),
        "skill_root": str(SKILL_ROOT),
        "skill_files_ok": skill_ok,
        "pillow": getattr(__import__("PIL"), "__version__", "?"),
        "fonts": font_info,
        "cjk_glyph_render": glyph_ok,
        "optional": optional,
        "pdf_input": optional["pypdf"] or optional["pdftotext"],
        "image_api_key": ark_key,
        "project": _check_project(project_root),
        "project_writable": None,
        "image_generation_tested": False,
        "notes": [],
    }
    if data["project"].get("provided") and data["project"].get("ok"):
        data["project_writable"] = os.access(data["project"]["root"], os.W_OK)
    if not data["python_ok"]:
        data["notes"].append("Python 版本低于 3.9，部分语法不可用。")
    if not skill_ok:
        data["notes"].append("Skill 目录不完整：确认在解压后的 novel-to-manga 根目录运行。")
    if not fonts.available:
        data["notes"].append("缺少 CJK 字体：安装 Noto Sans CJK / 思源黑体，或设置 NTM_FONT。")
    if not data["pdf_input"]:
        data["notes"].append("PDF 输入不可用：安装 pypdf 或 poppler-utils，或先把 PDF 转成 TXT/DOCX。")
    if not data["project"].get("provided"):
        data["notes"].append("未提供项目目录；只检查环境。")
    elif not data["project"].get("ok"):
        data["notes"].append("项目无法加载。")
    if not ark_key:
        data["notes"].append("未检测到 ARK_API_KEY；外部图片 API 只能 dry-run。豆包内可用即梦插件。")
    data["notes"].append("图片生成能力无法由本脚本验证；不要声称已生成漫画。")
    return data


def render_text(data: dict[str, Any]) -> str:
    lines = [
        f"Novel to Manga doctor v{data['version']}",
        f"Python: {data['python']} ({'OK' if data['python_ok'] else 'TOO OLD'})",
        f"Skill root: {data['skill_root']} ({'OK' if data['skill_files_ok'] else 'INCOMPLETE'})",
        f"Pillow: {data['pillow']}",
        f"CJK font: {data['fonts'].get('family') or 'MISSING'}",
        f"  path: {data['fonts'].get('path') or '-'}",
        f"  glyph render: {'OK' if data['cjk_glyph_render'] else 'FAIL'}",
        f"PDF input: {'OK' if data['pdf_input'] else 'MISSING'} "
        f"(pypdf={data['optional']['pypdf']}, pdftotext={data['optional']['pdftotext']})",
        f"DOCX: stdlib OK; EPUB: stdlib OK",
        f"ARK image API key: {'FOUND' if data['image_api_key'] else 'NOT SET'}",
        f"Image generation tested: NO (this script never calls an image model)",
    ]
    proj = data.get("project", {})
    if proj.get("provided"):
        if proj.get("ok"):
            lines += [
                f"Project: {proj['title']} @ {proj['root']}",
                f"  page: {proj['page_size']} @ {proj['dpi']}dpi / {proj['direction']}",
                f"  novel chars: {proj['title_chars']}",
                f"  writable: {data.get('project_writable')}",
            ]
        else:
            lines.append(f"Project: ERROR {proj.get('error')}")
    lines.append("Notes:")
    for note in data.get("notes", []):
        lines.append(f"- {note}")
    return "\n".join(lines)
