"""Optional external image backend: Volcengine Ark / Seedream.

This is deliberately not used by tests and never pretends to work without a key.
The preferred 豆包 path is the native 即梦 plugin, driven by the agent; this
adapter exists for local batch production.
"""
from __future__ import annotations

import base64
import json
import mimetypes
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from PIL import Image

from .constants import MAX_REF_BYTES
from .project import Project
from .prompts import build_page_pack
from .util import human_size, now_iso, read_json, write_json

DEFAULT_BASE_URL = "https://ark.cn-beijing.volces.com/api/v3"
DEFAULT_MODEL = "doubao-seedream-4-0-250828"


class ArtError(RuntimeError):
    pass


def _api_key() -> str:
    return os.environ.get("ARK_API_KEY") or os.environ.get("NTM_IMAGE_API_KEY") or ""


def _data_uri(path: Path) -> str:
    mime = mimetypes.guess_type(path.name)[0] or "image/png"
    data = path.read_bytes()
    return f"data:{mime};base64," + base64.b64encode(data).decode("ascii")


def build_request(project: Project, panel: dict[str, Any], model: str | None = None) -> dict[str, Any]:
    refs = []
    total = 0
    for ref in panel.get("refs", []):
        path = project.root / ref["path"]
        if not path.exists():
            continue
        size = path.stat().st_size
        if total + size > MAX_REF_BYTES:
            raise ArtError(f"参考图总大小超过 10MB：{ref['path']}")
        refs.append(_data_uri(path))
        total += size
    if len(refs) > 5:
        raise ArtError("参考图超过 5 张")
    request: dict[str, Any] = {
        "model": model or os.environ.get("NTM_IMAGE_MODEL") or DEFAULT_MODEL,
        "prompt": panel["prompt"],
        "size": panel.get("size", "2K"),
        "response_format": "b64_json",
        "watermark": False,
    }
    if refs:
        request["image"] = refs
    return request


def _post(url: str, payload: dict[str, Any], key: str, timeout: int = 180) -> dict[str, Any]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url, data=body,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:1000]
        raise ArtError(f"图片 API HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise ArtError(f"图片 API 连接失败：{exc.reason}") from exc


def _extract_image(data: dict[str, Any]) -> bytes:
    items = data.get("data")
    if isinstance(items, dict):
        items = [items]
    if not items:
        raise ArtError(f"API 未返回图片：{str(data)[:500]}")
    item = items[0]
    if item.get("b64_json"):
        return base64.b64decode(item["b64_json"])
    url = item.get("url")
    if url:
        with urllib.request.urlopen(url, timeout=120) as resp:
            return resp.read()
    raise ArtError(f"无法识别 API 返回：{str(item)[:500]}")


def _save_image(project: Project, chapter: int, page_no: int, panel: dict[str, Any],
                raw: bytes, meta: dict[str, Any]) -> Path:
    rel = panel.get("art") or f"art/panels/ch{chapter:03d}-p{page_no:03d}-{panel['id']}.png"
    dest = project.root / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    suffix = Path(rel).suffix.lower() or ".png"
    tmp = dest.with_suffix(".tmp" + suffix)
    tmp.write_bytes(raw)
    try:
        with Image.open(tmp) as img:
            img.load()
            if img.width < 512 or img.height < 512:
                raise ArtError(f"生成图过小：{img.size}")
            if img.mode != "RGB":
                img.convert("RGB").save(dest, "PNG")
                tmp.unlink(missing_ok=True)
            else:
                tmp.replace(dest)
    except Exception:
        if tmp.exists():
            tmp.unlink()
        raise
    with Image.open(dest) as saved:
        saved.load()
        width, height = saved.size
    write_json(dest.with_suffix(dest.suffix + ".json"), {
        **meta, "placeholder": False, "saved_at": now_iso(),
        "width": width, "height": height,
    })
    return dest


def import_panel(project: Project, chapter: int, page_no: int, panel_id: str,
                 source: str | Path) -> str:
    """Import a manually/native-plugin generated panel image."""
    from .storyboard import load_chapter, save_chapter
    source = Path(source).expanduser()
    if not source.exists():
        raise ArtError(f"文件不存在：{source}")
    try:
        with Image.open(source) as img:
            img.load()
            if img.width < 256 or img.height < 256:
                raise ArtError(f"图片过小：{img.size}")
            if img.mode != "RGB":
                img = img.convert("RGB")
            dest_rel = None
            data = load_chapter(project, chapter)
            page = next((p for p in data.get("pages", []) if int(p.get("page", 0)) == page_no), None)
            if not page:
                raise ArtError(f"第{chapter}章没有第{page_no}页")
            panel = next((p for p in page.get("panels", []) if p.get("id") == panel_id), None)
            if not panel:
                raise ArtError(f"第{page_no}页没有画格 {panel_id}")
            dest_rel = panel.get("art") or f"art/panels/ch{chapter:03d}-p{page_no:03d}-{panel_id}.png"
            dest = project.root / dest_rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            img.save(dest, "PNG")
            panel["art"] = dest_rel
            save_chapter(project, data)
            write_json(dest.with_suffix(dest.suffix + ".json"), {
                "chapter": chapter, "page": page_no, "panel": panel_id,
                "source": str(source), "imported_at": now_iso(),
                "placeholder": False, "width": img.width, "height": img.height,
            })
            return dest_rel
    except ArtError:
        raise
    except Exception as exc:
        raise ArtError(f"无法导入图片：{exc}") from exc


def import_spread(project: Project, chapter: int, group: str, source: str | Path) -> str:
    """Import one wide 2:1 image for a left/right spread pair."""
    from .storyboard import load_chapter, save_chapter
    source = Path(source).expanduser()
    if not source.exists():
        raise ArtError(f"文件不存在：{source}")
    data = load_chapter(project, chapter)
    pages = [p for p in data.get("pages", []) if p.get("spread_group") == group]
    if len(pages) != 2:
        raise ArtError(f"跨页组 {group} 必须正好有左右两页，当前 {len(pages)}")
    try:
        with Image.open(source) as img:
            img.load()
            if img.width < 800 or img.height < 400:
                raise ArtError(f"跨页图过小：{img.size}")
            if img.width / img.height < 1.4:
                raise ArtError("跨页图应为横向宽图（建议 2:1）")
            rel = pages[0].get("spread_art") or f"art/spreads/ch{chapter:03d}-{group}.png"
            dest = project.root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            (img.convert("RGB") if img.mode != "RGB" else img).save(dest, "PNG")
            for page in pages:
                page["spread_art"] = rel
            save_chapter(project, data)
            write_json(dest.with_suffix(dest.suffix + ".json"), {
                "chapter": chapter, "spread_group": group,
                "source": str(source), "imported_at": now_iso(),
                "width": img.width, "height": img.height,
            })
            return rel
    except ArtError:
        raise
    except Exception as exc:
        raise ArtError(f"无法导入跨页图：{exc}") from exc


def generate_page(project: Project, chapter: int, page_no: int, dry_run: bool = False,
                  force: bool = False) -> dict[str, Any]:
    pack = build_page_pack(project, chapter, page_no)
    if dry_run:
        return {
            "dry_run": True,
            "chapter": chapter, "page": page_no,
            "panels": [
                {
                    "id": p["id"], "prompt_chars": p["prompt_chars"],
                    "refs": [r["path"] for r in p["refs"]],
                    "size": p["size"], "truncated": p["truncated"],
                }
                for p in pack["panels"]
            ],
        }
    key = _api_key()
    if not key:
        raise ArtError(
            "未设置 ARK_API_KEY。外部批量生图不可用；"
            "请在豆包中使用即梦插件，或手动生成后用 art import。"
        )
    base = os.environ.get("ARK_BASE_URL", DEFAULT_BASE_URL).rstrip("/")
    url = base + "/images/generations"
    results = []
    for panel in pack["panels"]:
        art = project.root / (panel.get("art") or "")
        if art.exists() and not force:
            results.append({"id": panel["id"], "skipped": True, "path": panel.get("art")})
            continue
        request = build_request(project, panel)
        meta = {
            "chapter": chapter, "page": page_no, "panel": panel["id"],
            "model": request["model"], "prompt": panel["prompt"],
            "prompt_chars": panel["prompt_chars"], "truncated": panel["truncated"],
            "negative": panel["negative"], "refs": [r["path"] for r in panel["refs"]],
            "size": panel["size"], "backend": "ark",
        }
        last_error: str | None = None
        saved = False
        for attempt in range(1, 4):
            try:
                data = _post(url, request, key)
                raw = _extract_image(data)
                dest = _save_image(project, chapter, page_no, panel, raw, meta)
                results.append({"id": panel["id"], "path": dest.relative_to(project.root).as_posix()})
                saved = True
                break
            except ArtError as exc:
                last_error = str(exc)
                if "HTTP 400" in last_error and "response_format" in last_error:
                    request.pop("response_format", None)
                if "HTTP 4" in last_error and "HTTP 429" not in last_error:
                    break
                if attempt < 3:
                    time.sleep(2 * attempt)
        if not saved:
            results.append({"id": panel["id"], "error": last_error})
    ok = sum(1 for r in results if r.get("path"))
    return {"chapter": chapter, "page": page_no, "ok": ok, "results": results}
