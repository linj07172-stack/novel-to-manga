"""Novel import: TXT/MD/DOCX/EPUB/HTML, optional PDF.

PDF extraction intentionally depends on pypdf or poppler's pdftotext. A hand
rolled PDF text extractor would silently lose CID-encoded Chinese, which is
worse than an explicit error.
"""
from __future__ import annotations

import html
import re
import shutil
import subprocess
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from .project import Project, ProjectError
from .util import (
    chunk_chars,
    normalize_text,
    now_iso,
    read_json,
    read_text_auto,
    sha256_file,
    sha256_text,
    write_json,
    write_text,
)

MAX_CHAPTER_CHARS = 12000
READ_CHUNK_CHARS = 10000
READ_OVERLAP_CHARS = 350


class IngestError(RuntimeError):
    pass


# ---------------------------------------------------------------- extractors

class _HTMLText(HTMLParser):
    BLOCK = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section", "article"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "nav"}:
            self.skip += 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "nav"} and self.skip:
            self.skip -= 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.skip:
            self.parts.append(data)

    def text(self) -> str:
        return "".join(self.parts)


def _html_to_text(raw: str) -> str:
    parser = _HTMLText()
    parser.feed(raw)
    return normalize_text(html.unescape(parser.text()))


def _extract_docx(path: Path) -> str:
    try:
        with zipfile.ZipFile(path) as zf:
            xml = zf.read("word/document.xml")
    except (KeyError, zipfile.BadZipFile) as exc:
        raise IngestError(f"DOCX 读取失败：{exc}") from exc
    root = ET.fromstring(xml)
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    lines: list[str] = []
    for p in root.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"):
        chunks: list[str] = []
        for node in p.iter():
            tag = node.tag.split("}")[-1]
            if tag == "t" and node.text:
                chunks.append(node.text)
            elif tag == "tab":
                chunks.append("\t")
            elif tag in {"br", "cr"}:
                chunks.append("\n")
        line = "".join(chunks)
        lines.append(line)
    return normalize_text("\n".join(lines))


def _extract_epub(path: Path) -> str:
    try:
        with zipfile.ZipFile(path) as zf:
            names = set(zf.namelist())
            opf_name = None
            if "META-INF/container.xml" in names:
                container = ET.fromstring(zf.read("META-INF/container.xml"))
                for elem in container.iter():
                    if elem.tag.endswith("rootfile"):
                        opf_name = elem.attrib.get("full-path")
                        break
            if not opf_name or opf_name not in names:
                opf_name = next((n for n in sorted(names) if n.endswith(".opf")), None)
            ordered: list[str] = []
            if opf_name:
                opf = ET.fromstring(zf.read(opf_name))
                base = Path(opf_name).parent
                manifest: dict[str, str] = {}
                for item in opf.iter():
                    if item.tag.endswith("item"):
                        manifest[item.attrib.get("id", "")] = item.attrib.get("href", "")
                for itemref in opf.iter():
                    if itemref.tag.endswith("itemref"):
                        href = manifest.get(itemref.attrib.get("idref", ""))
                        if href:
                            ordered.append((base / href).as_posix())
            if not ordered:
                ordered = sorted(n for n in names if n.lower().endswith((".xhtml", ".html", ".htm")))
            parts: list[str] = []
            for name in ordered:
                if name not in names:
                    continue
                raw = zf.read(name).decode("utf-8", errors="replace")
                text = _html_to_text(raw)
                if text.strip():
                    parts.append(text)
            return normalize_text("\n\n".join(parts))
    except (KeyError, zipfile.BadZipFile, ET.ParseError) as exc:
        raise IngestError(f"EPUB 读取失败：{exc}") from exc


def _extract_pdf(path: Path) -> tuple[str, str]:
    try:
        from pypdf import PdfReader  # type: ignore
        reader = PdfReader(str(path))
        pages = [(page.extract_text() or "") for page in reader.pages]
        return normalize_text("\n\n".join(pages)), "pypdf"
    except ImportError:
        pass
    exe = shutil.which("pdftotext")
    if exe:
        proc = subprocess.run(
            [exe, "-layout", str(path), "-"],
            capture_output=True, text=True, timeout=120,
        )
        if proc.returncode != 0:
            raise IngestError(f"pdftotext 失败：{proc.stderr.strip()[:300]}")
        return normalize_text(proc.stdout), "pdftotext"
    raise IngestError(
        "无法读取 PDF：本机没有 pypdf，也没有 pdftotext。"
        "请先安装（pip install pypdf / apt install poppler-utils），"
        "或在豆包中让平台解析 PDF 后把文本保存为 novel/source.txt 再 ingest。"
    )


def extract_text(path: Path) -> tuple[str, dict[str, Any]]:
    path = Path(path)
    if not path.exists():
        raise IngestError(f"文件不存在：{path}")
    suffix = path.suffix.lower()
    meta: dict[str, Any] = {"extractor": suffix.lstrip(".") or "text"}
    if suffix in {".txt", ".md", ".markdown", ".text"}:
        text = read_text_auto(path)
    elif suffix == ".docx":
        text, meta["extractor"] = _extract_docx(path), "docx-stdlib"
    elif suffix == ".epub":
        text, meta["extractor"] = _extract_epub(path), "epub-stdlib"
    elif suffix in {".html", ".htm"}:
        text = _html_to_text(read_text_auto(path))
        meta["extractor"] = "html-stdlib"
    elif suffix == ".pdf":
        text, meta["extractor"] = _extract_pdf(path)
    else:
        # Last resort: try text. Do not pretend a binary format was parsed.
        raw = read_text_auto(path)
        if "\x00" in raw[:2000]:
            raise IngestError(f"不支持的二进制格式：{suffix}；请转为 TXT/DOCX/MD")
        text = raw
        meta["extractor"] = "text-fallback"
    text = normalize_text(text)
    if len(text.strip()) < 50:
        raise IngestError(f"提取到的文本过短（{len(text)} 字符），可能扫描版/加密/解析失败：{path}")
    return text, meta


# ---------------------------------------------------------------- chapters

CHAPTER_HEAD_RE = re.compile(
    r"^\s*(?P<title>"
    r"(?:第[零〇一二三四五六七八九十百千万两0-9]{1,10}[章回节卷部篇集]"
    r"(?:[\s·:：\-—]{0,3}[^\n]{0,45})?)"
    r"|(?:序章|楔子|引子|尾声|后记|番外(?:篇)?|终章)"
    r")\s*$"
)
MD_HEAD_RE = re.compile(r"^\s{0,3}(#{1,3})\s+(?P<title>.+?)\s*#*\s*$")
EN_HEAD_RE = re.compile(r"^\s*(?P<title>(?:Chapter|CHAPTER|Part|PART)\s+[0-9IVXLC]+[^\n]{0,45})\s*$")


def _looks_like_heading(line: str) -> str | None:
    for regex in (CHAPTER_HEAD_RE, MD_HEAD_RE, EN_HEAD_RE):
        match = regex.match(line)
        if match:
            title = match.group("title").strip()
            if 1 <= len(title) <= 60:
                return title
    return None


def split_chapters(text: str) -> list[dict[str, Any]]:
    text = normalize_text(text)
    lines = text.splitlines(keepends=True)
    marks: list[tuple[int, str]] = []
    offset = 0
    for line in lines:
        title = _looks_like_heading(line)
        if title:
            marks.append((offset, title))
        offset += len(line)

    chapters: list[dict[str, Any]] = []
    if marks:
        first_offset = marks[0][0]
        preface = text[:first_offset].strip()
        if len(preface) >= 200:
            chapters.append({"title": "序", "text": preface})
        for i, (start, title) in enumerate(marks):
            end = marks[i + 1][0] if i + 1 < len(marks) else len(text)
            body = text[start:end].strip()
            # Drop the heading line itself from the body.
            body_lines = body.splitlines()
            if body_lines and _looks_like_heading(body_lines[0]):
                body = "\n".join(body_lines[1:]).strip()
            if body:
                chapters.append({"title": title[:60], "text": body})
    if not chapters:
        # No headings: split on paragraph boundaries near the target size.
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
        buf = ""
        for para in paragraphs:
            if buf and len(buf) + len(para) + 2 > 9000:
                chapters.append({"title": f"第{len(chapters) + 1}节", "text": buf.strip()})
                buf = ""
            if len(para) > 9000:
                if buf:
                    chapters.append({"title": f"第{len(chapters) + 1}节", "text": buf.strip()})
                    buf = ""
                for start, end in chunk_chars(len(para), 8000, 0):
                    chapters.append({"title": f"第{len(chapters) + 1}节", "text": para[start:end]})
            else:
                buf = (buf + "\n\n" + para).strip()
        if buf:
            chapters.append({"title": f"第{len(chapters) + 1}节", "text": buf.strip()})

    # Do not merge tiny titled chapters: a short chapter can still be a real
    # chapter with its own page turn. Only the no-heading fallback is chunked.
    if not chapters:
        raise IngestError("无法从文本中切出章节")
    return chapters


def _chunk_chapter(chapter_text: str, chapter_no: int) -> list[dict[str, Any]]:
    if len(chapter_text) <= MAX_CHAPTER_CHARS:
        return [{"chapter": chapter_no, "start": 0, "end": len(chapter_text)}]
    chunks = []
    for start, end in chunk_chars(len(chapter_text), READ_CHUNK_CHARS, READ_OVERLAP_CHARS):
        # Snap the end back to a paragraph/sentence boundary when possible.
        if end < len(chapter_text):
            window = chapter_text[max(start + 1000, end - 400):end]
            cut = max(window.rfind("\n"), window.rfind("。"), window.rfind("！"), window.rfind("？"))
            if cut > 0:
                end = max(start + 1000, end - len(window) + cut + 1)
        end = min(len(chapter_text), end)
        chunks.append({"chapter": chapter_no, "start": start, "end": end})
        if end >= len(chapter_text):
            break
    return chunks


# ---------------------------------------------------------------- import

def _store_source(project: Project, source: Path | None, text: str, source_name: str) -> str:
    target = project.path("novel", "source.txt")
    if source is not None and source.resolve() == target.resolve():
        return "novel/source.txt"
    # Always store the normalized text so resume/verification uses one copy.
    write_text(target, text)
    return "novel/source.txt"


def ingest_text(project: Project, text: str, source_name: str = "platform-attachment", source_path: Path | None = None) -> dict[str, Any]:
    text = normalize_text(text)
    if len(text.strip()) < 50:
        raise IngestError("文本过短，无法导入")
    chapters = split_chapters(text)
    chapter_dir = project.path("novel", "chapters")
    # Remove old chapter files so stale chapters do not linger after re-import.
    for old in chapter_dir.glob("chapter-*.txt"):
        old.unlink()

    manifest_chapters = []
    all_chunks: list[dict[str, Any]] = []
    for idx, chapter in enumerate(chapters, start=1):
        body = normalize_text(chapter["text"])
        path = project.chapter_path(idx)
        write_text(path, body)
        manifest_chapters.append({
            "number": idx,
            "title": chapter["title"],
            "file": path.relative_to(project.root).as_posix(),
            "chars": len(body),
            "sha256": sha256_text(body),
        })
        for chunk in _chunk_chapter(body, idx):
            chunk["id"] = f"chunk-{len(all_chunks) + 1:04d}"
            chunk["chars"] = chunk["end"] - chunk["start"]
            all_chunks.append(chunk)

    rel_source = _store_source(project, source_path, text, source_name)
    manifest = {
        "source_file": rel_source,
        "source_name": source_name,
        "source_sha256": sha256_text(text),
        "chars": len(text),
        "chapters": manifest_chapters,
        "created_at": now_iso(),
    }
    write_json(project.path("novel", "manifest.json"), manifest)
    reading = {
        "chunks": all_chunks,
        "next_chunk": 0,
        "completed": [],
        "complete": False,
        "updated_at": now_iso(),
    }
    write_json(project.path("state", "reading.json"), reading)

    project.data["source"] = {
        "file": rel_source,
        "sha256": sha256_text(text),
        "chars": len(text),
        "chapters": len(manifest_chapters),
    }
    project.data["reading"] = {
        "chunks_total": len(all_chunks),
        "next_chunk": 0,
        "complete": False,
    }
    project.data.setdefault("production", {})["current_chapter"] = 1
    project.data["production"]["current_page"] = 1
    project.save()
    return manifest


def ingest(project: Project, source: str | Path) -> dict[str, Any]:
    source = Path(source).expanduser()
    text, meta = extract_text(source)
    manifest = ingest_text(project, text, source_name=source.name, source_path=source)
    manifest["extractor"] = meta.get("extractor")
    write_json(project.path("novel", "manifest.json"), manifest)
    return manifest


# ---------------------------------------------------------------- reading

def load_reading(project: Project) -> dict[str, Any]:
    return read_json(project.path("state", "reading.json"), {"chunks": [], "next_chunk": 0, "complete": False})


def chunk_text(project: Project, chunk: dict[str, Any]) -> str:
    chapter_path = project.chapter_path(int(chunk["chapter"]))
    if not chapter_path.exists():
        return ""
    text = chapter_path.read_text(encoding="utf-8")
    return text[int(chunk["start"]):int(chunk["end"])]


def next_chunks(project: Project, count: int = 1) -> list[dict[str, Any]]:
    reading = load_reading(project)
    chunks = reading.get("chunks", [])
    completed = set(reading.get("completed", []))
    pending = [c for c in chunks if c["id"] not in completed]
    return pending[:max(1, count)]


def mark_read(project: Project, chunk_id: str) -> dict[str, Any]:
    reading = load_reading(project)
    ids = {c["id"] for c in reading.get("chunks", [])}
    if chunk_id not in ids:
        raise IngestError(f"未知阅读块：{chunk_id}")
    completed = set(reading.get("completed", []))
    completed.add(chunk_id)
    reading["completed"] = sorted(completed)
    ordered = [c["id"] for c in reading.get("chunks", [])]
    next_index = len(ordered)
    for i, cid in enumerate(ordered):
        if cid not in completed:
            next_index = i
            break
    reading["next_chunk"] = next_index
    reading["complete"] = len(completed) >= len(ordered)
    reading["updated_at"] = now_iso()
    write_json(project.path("state", "reading.json"), reading)
    project.data["reading"] = {
        "chunks_total": len(ordered),
        "next_chunk": next_index,
        "complete": reading["complete"],
    }
    project.save()
    return reading
