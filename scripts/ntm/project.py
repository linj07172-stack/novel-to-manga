"""Project creation and persistence."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .constants import (
    A5_HEIGHT_MM,
    A5_WIDTH_MM,
    DEFAULT_DPI,
    DEFAULT_GUTTER_PX,
    DEFAULT_MARGIN_PX,
    SCHEMA_VERSION,
    STYLE_DEFAULT,
    VERSION,
)
from .util import now_iso, read_json, slugify, write_json, write_text

SKILL_ROOT = Path(__file__).resolve().parents[2]
TEMPLATES = SKILL_ROOT / "assets" / "templates"


class ProjectError(RuntimeError):
    pass


@dataclass
class Project:
    root: Path
    data: dict[str, Any]

    # ------------------------------------------------------------ constructors

    @classmethod
    def load(cls, root: str | Path) -> "Project":
        root = Path(root).expanduser().resolve()
        data = read_json(root / "project.json")
        if not data:
            raise ProjectError(f"不是有效项目：{root} 缺少 project.json")
        if data.get("schema_version") != SCHEMA_VERSION:
            raise ProjectError(f"项目 schema 版本不兼容：{data.get('schema_version')}")
        return cls(root=root, data=data)

    @classmethod
    def create(
        cls,
        root: str | Path,
        title: str,
        author: str = "佚名",
        style: str = STYLE_DEFAULT,
        direction: str = "ltr",
        dpi: int = DEFAULT_DPI,
        margin_px: int = DEFAULT_MARGIN_PX,
        gutter_px: int = DEFAULT_GUTTER_PX,
        force: bool = False,
    ) -> "Project":
        root = Path(root).expanduser().resolve()
        if (root / "project.json").exists() and not force:
            raise ProjectError(f"项目已存在：{root}（使用 --force 覆盖元数据）")
        if direction not in {"ltr", "rtl"}:
            raise ProjectError("direction 只能是 ltr 或 rtl")
        if dpi < 150 or dpi > 600:
            raise ProjectError("dpi 建议 300；允许范围 150-600")

        for rel in (
            "novel/chapters", "state/storyboard", "art/characters", "art/panels",
            "art/prompts", "art/style", "pages", "exports", "qc", "backups",
        ):
            (root / rel).mkdir(parents=True, exist_ok=True)

        data: dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "title": title,
            "author": author,
            "slug": slugify(title),
            "created_at": now_iso(),
            "updated_at": now_iso(),
            "spec": {
                "trim": "A5",
                "width_mm": A5_WIDTH_MM,
                "height_mm": A5_HEIGHT_MM,
                "dpi": dpi,
                "direction": direction,
                "color": "full",
                "style": style,
                "margin_px": margin_px,
                "gutter_px": gutter_px,
            },
            "source": {"file": "", "sha256": "", "chars": 0, "chapters": 0},
            "reading": {"chunks_total": 0, "next_chunk": 0, "complete": False},
            "production": {
                "current_chapter": 1,
                "current_page": 1,
                "pages_planned": 0,
                "pages_rendered": 0,
                "pages_qc": 0,
            },
            "image_backend": {
                "mode": "native_jimeng",
                "model": "Seedream 4.0",
                "note": "豆包工作即梦插件；或手动导入",
            },
            "version": VERSION,
        }
        project = cls(root=root, data=data)
        project.save()
        project._write_initial_state(style)
        project._write_initial_docs(title, author, style, direction)
        return project

    def _write_initial_state(self, style: str) -> None:
        write_json(self.root / "state" / "characters.json", {"characters": []})
        write_json(self.root / "state" / "locations.json", {"locations": []})
        write_json(self.root / "state" / "outline.json", {"chapters": []})
        write_json(self.root / "state" / "reading.json", {"chunks": [], "next_chunk": 0, "complete": False})
        write_json(self.root / "state" / "qc.json", {"pages": {}, "updated_at": now_iso()})
        write_json(self.root / "state" / "renders.json", {"pages": {}, "updated_at": now_iso()})
        (self.root / "state" / "canon.jsonl").touch()
        style_data = read_json(TEMPLATES / "style.json", {}) or {}
        style_data["style_name"] = style
        style_data["approved"] = False
        write_json(self.root / "state" / "style.json", style_data)

    def _write_initial_docs(self, title: str, author: str, style: str, direction: str) -> None:
        replacements = {
            "{{TITLE}}": title,
            "{{AUTHOR}}": author,
            "{{STYLE}}": style,
            "{{DIRECTION}}": "从左向右" if direction == "ltr" else "从右向左",
            "{{DATE}}": now_iso()[:10],
        }
        for name in ("project.md", "characters.md", "worldbuilding.md", "timeline.md",
                     "style-guide.md", "outline.md", "storyboard.md", "progress.md"):
            src = TEMPLATES / name
            if not src.exists():
                continue
            text = src.read_text(encoding="utf-8")
            for key, value in replacements.items():
                text = text.replace(key, value)
            write_text(self.root / name, text)
        write_text(
            self.root / "README.md",
            f"# {title}\n\n这是一个 Novel to Manga 漫画项目。\n\n"
            "新对话先读 `progress.md`，再运行：\n\n"
            "```bash\npython3 <SKILL_DIR>/scripts/ntm.py resume .\n```\n",
        )

    # ------------------------------------------------------------ accessors

    @property
    def title(self) -> str:
        return str(self.data.get("title", "未命名"))

    @property
    def author(self) -> str:
        return str(self.data.get("author", "佚名"))

    @property
    def spec(self) -> dict[str, Any]:
        return self.data.setdefault("spec", {})

    @property
    def dpi(self) -> int:
        return int(self.spec.get("dpi", DEFAULT_DPI))

    @property
    def direction(self) -> str:
        return str(self.spec.get("direction", "ltr"))

    @property
    def page_size(self) -> tuple[int, int]:
        w = round(float(self.spec.get("width_mm", A5_WIDTH_MM)) / 25.4 * self.dpi)
        h = round(float(self.spec.get("height_mm", A5_HEIGHT_MM)) / 25.4 * self.dpi)
        return w, h

    def path(self, *parts: str) -> Path:
        return self.root.joinpath(*parts)

    def chapter_path(self, number: int) -> Path:
        return self.root / "novel" / "chapters" / f"chapter-{number:03d}.txt"

    def storyboard_path(self, number: int) -> Path:
        return self.root / "state" / "storyboard" / f"chapter-{number:03d}.json"

    def page_path(self, chapter: int, page: int) -> Path:
        return self.root / "pages" / f"chapter-{chapter:03d}" / f"page-{page:03d}.png"

    def save(self) -> None:
        self.data["updated_at"] = now_iso()
        write_json(self.root / "project.json", self.data)

    def touch(self) -> None:
        self.save()
