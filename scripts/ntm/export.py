"""Export A5 PDF, PNG chapter folders and a contact sheet."""
from __future__ import annotations

import io
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from .project import Project
from .util import FontManager, human_size, now_iso, open_image, read_json, write_text

# Pillow's PDF writer uses image DPI to derive the page box. 300 dpi gives
# 1748x2480 px -> 419.5x595.3 pt = 148x210 mm exactly (to rounding).
PDF_DPI = 300.0


class ExportError(RuntimeError):
    pass


def _project_slug(project: Project) -> str:
    slug = project.data.get("slug") or "manga"
    return str(slug)


def collect_pages(project: Project) -> tuple[list[tuple[int | None, int | None, Path]], list[str]]:
    pages: list[tuple[int | None, int | None, Path]] = []
    issues: list[str] = []
    cover = project.path("art", "cover.png")
    if cover.exists():
        pages.append((None, None, cover))
    for path in sorted(project.path("state", "storyboard").glob("chapter-*.json")):
        data = read_json(path, {}) or {}
        chapter = int(data.get("chapter", 0))
        for page in sorted(data.get("pages", []), key=lambda p: int(p.get("page", 0))):
            page_no = int(page.get("page", 0))
            img = project.page_path(chapter, page_no)
            if img.exists():
                pages.append((chapter, page_no, img))
            else:
                issues.append(f"缺页面：ch{chapter} p{page_no} -> {img.relative_to(project.root).as_posix()}")
    return pages, issues


def _next_pdf_path(project: Project, out: str | None) -> Path:
    if out:
        return Path(out).expanduser().resolve()
    exports = project.path("exports")
    exports.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d")
    base = f"{_project_slug(project)}-A5-v01-{stamp}.pdf"
    candidate = exports / base
    i = 2
    while candidate.exists():
        candidate = exports / f"{_project_slug(project)}-A5-v{i:02d}-{stamp}.pdf"
        i += 1
    return candidate


def _jpeg_page(path: Path, expected: tuple[int, int], dpi: int) -> tuple[bytes, int, int]:
    image = open_image(path)
    if image.size != expected:
        image = image.resize(expected, Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    image.save(buf, "JPEG", quality=92, optimize=True, progressive=False)
    return buf.getvalue(), image.width, image.height


def _write_pdf(pages: list[tuple[int | None, int | None, Path]], target: Path,
               project: Project, issues: list[str]) -> tuple[int, int]:
    """Write a page-per-image PDF without holding every page in memory.

    Pillow's `save_all` takes a list of loaded images; a 300-page A5 project
    would need gigabytes of RAM. This writer embeds one JPEG per page and emits
    a standard PDF with an exact A5 MediaBox.
    """
    dpi = project.dpi
    width_px, height_px = project.page_size
    width_pt = round(width_px / dpi * 72, 2)
    height_pt = round(height_px / dpi * 72, 2)
    total = len(pages)
    # Object 1 = catalog, 2 = pages tree; each page uses 3 consecutive objects.
    kids = " ".join(f"{3 + i * 3} 0 R" for i in range(total))
    objects: list[tuple[int, bytes]] = []
    objects.append((1, b"<< /Type /Catalog /Pages 2 0 R >>"))
    objects.append((2, f"<< /Type /Pages /Count {total} /Kids [{kids}] >>".encode("ascii")))
    for i, (_, _, path) in enumerate(pages):
        try:
            jpeg, w, h = _jpeg_page(path, (width_px, height_px), dpi)
        except Exception as exc:
            raise ExportError(f"图片损坏，无法导出：{path} ({exc})") from exc
        page_obj = 3 + i * 3
        content_obj = page_obj + 1
        image_obj = page_obj + 2
        content = f"q {width_pt} 0 0 {height_pt} 0 0 cm /Im0 Do Q".encode("ascii")
        objects.append((page_obj, (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {width_pt} {height_pt}] "
            f"/Resources << /XObject << /Im0 {image_obj} 0 R >> >> "
            f"/Contents {content_obj} 0 R >>"
        ).encode("ascii")))
        objects.append((content_obj, b"<< /Length " + str(len(content)).encode("ascii") + b" >>\nstream\n" + content + b"\nendstream"))
        objects.append((image_obj, (
            f"<< /Type /XObject /Subtype /Image /Width {w} /Height {h} "
            f"/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode "
            f"/Length {len(jpeg)} >>\nstream\n"
        ).encode("ascii") + jpeg + b"\nendstream"))
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("wb") as fh:
        fh.write(b"%PDF-1.4\n%\xE2\xE3\xCF\xD3\n")
        offsets = [0] * (len(objects) + 1)
        for num, body in objects:
            offsets[num] = fh.tell()
            fh.write(f"{num} 0 obj\n".encode("ascii"))
            fh.write(body)
            fh.write(b"\nendobj\n")
        xref_pos = fh.tell()
        size = len(objects) + 1
        fh.write(f"xref\n0 {size}\n".encode("ascii"))
        fh.write(b"0000000000 65535 f \n")
        for num in range(1, size):
            fh.write(f"{offsets[num]:010d} 00000 n \n".encode("ascii"))
        fh.write(f"trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
    return total, target.stat().st_size


def export_pdf(project: Project, out: str | None = None) -> dict[str, Any]:
    pages, issues = collect_pages(project)
    if not pages:
        raise ExportError("没有可导出的页面；先 render")
    target = _next_pdf_path(project, out)
    count, size = _write_pdf(pages, target, project, issues)
    if count == 0:
        raise ExportError("所有页面都无法读取")
    report = [
        "# 导出报告",
        "",
        f"- 项目：{project.title}",
        f"- 生成时间：{now_iso()}",
        f"- PDF：`{target.relative_to(project.root).as_posix() if target.is_relative_to(project.root) else target}`",
        f"- 页数：{count}（含封面 {1 if pages and pages[0][0] is None else 0}）",
        f"- 页面尺寸：{project.page_size[0]}×{project.page_size[1]} px @ {project.dpi}dpi",
        f"- 文件大小：{human_size(size)}",
        f"- 问题：{len(issues)}",
        "",
    ]
    if issues:
        report += ["## 问题", ""] + [f"- {x}" for x in issues] + [""]
    report += ["## 说明", "",
               "本 PDF 为 A5 屏幕/按需印刷版，未包含 3mm 出血与 CMYK 转换；传统 Offset 印刷请按 `references/export.md` 另行处理。",
               ""]
    write_text(project.path("exports", "export-report.md"), "\n".join(report))
    return {"pdf": target, "pages": count, "bytes": size, "issues": issues}


def export_png(project: Project) -> dict[str, Any]:
    pages, issues = collect_pages(project)
    if not pages:
        raise ExportError("没有可导出的页面；先 render")
    root = project.path("exports", "png")
    root.mkdir(parents=True, exist_ok=True)
    count = 0
    for chapter, page_no, path in pages:
        if chapter is None:
            dest = root / "cover.png"
        else:
            dest = root / f"chapter-{chapter:03d}" / f"page-{page_no:03d}.png"
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dest)
        count += 1
    return {"dir": root, "pages": count, "issues": issues}


def contact_sheet(project: Project, out: Path | None = None) -> Path:
    pages, _ = collect_pages(project)
    if not pages:
        raise ExportError("没有页面可生成联系表")
    thumb_w, thumb_h = 280, 397
    cols = 5
    rows = (len(pages) + cols - 1) // cols
    pad = 24
    label_h = 34
    sheet = Image.new("RGB", (cols * (thumb_w + pad) + pad,
                             rows * (thumb_h + label_h + pad) + pad), (245, 242, 235))
    draw = ImageDraw.Draw(sheet)
    fonts = FontManager(project.data.get("font"))
    font = fonts.font(20)
    for i, (chapter, page_no, path) in enumerate(pages):
        row, col = divmod(i, cols)
        x = pad + col * (thumb_w + pad)
        y = pad + row * (thumb_h + label_h + pad)
        try:
            img = open_image(path)
        except Exception:
            continue
        img.thumbnail((thumb_w, thumb_h), Image.Resampling.LANCZOS)
        sheet.paste(img, (x + (thumb_w - img.width) // 2, y))
        label = "封面" if chapter is None else f"ch{chapter:02d} p{page_no:03d}"
        draw.text((x, y + thumb_h + 6), label, font=font, fill=(30, 30, 30))
    target = out or project.path("exports", "contact-sheet.png")
    target.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(target, "PNG", optimize=True)
    return target
