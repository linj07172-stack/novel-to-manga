"""Character bible and visual reference management."""
from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Any

from PIL import Image

from .project import Project
from .util import (
    human_size,
    now_iso,
    open_image,
    read_json,
    safe_relpath,
    sha256_file,
    write_json,
)

ID_RE = re.compile(r"^[a-z][a-z0-9_]*$")
TIERS = {"S", "A", "B", "C"}

NEGATIVE = (
    "文字，汉字，英文，签名，水印，logo，对白框，漫画分格，多格拼图，低清晰度，模糊，"
    "畸形手指，多余手指，多余手臂，肢体融合，重复人物，换脸，服装变色，发型变化，"
    "比例错误，纯黑白，灰度，塑料皮肤，3D渲染，照片，写实"
)


class CharacterError(RuntimeError):
    pass


def characters_path(project: Project) -> Path:
    return project.path("state", "characters.json")


def load(project: Project) -> dict[str, Any]:
    return read_json(characters_path(project), {"characters": []})


def save(project: Project, data: dict[str, Any]) -> None:
    write_json(characters_path(project), data)


def all_characters(project: Project) -> list[dict[str, Any]]:
    return load(project).get("characters", [])


def get(project: Project, char_id: str) -> dict[str, Any]:
    for char in all_characters(project):
        if char.get("id") == char_id:
            return char
    raise CharacterError(f"人物不存在：{char_id}")


def add(project: Project, data: dict[str, Any], char_id: str | None = None,
        name: str | None = None) -> dict[str, Any]:
    data = dict(data)
    if char_id:
        data["id"] = char_id
    if name:
        data["name"] = name
    data.setdefault("id", "replace_me")
    if data["id"] == "replace_me" or not ID_RE.match(str(data["id"])):
        raise CharacterError("人物 id 必须是 snake_case 英文（例如 lin_wan），不能是 replace_me")
    if not data.get("name"):
        raise CharacterError("人物必须有 name")
    data.setdefault("aliases", [])
    data.setdefault("role", "supporting")
    data.setdefault("tier", "B")
    if data["tier"] not in TIERS:
        raise CharacterError("tier 必须是 S/A/B/C")
    data.setdefault("first_appearance", {"chapter": 1, "scene": ""})
    data.setdefault("evidence", {"explicit": [], "inferred": [], "unknown": []})
    data.setdefault("visual", {})
    visual = data["visual"]
    visual.setdefault("outfits", [])
    if not visual["outfits"]:
        visual["outfits"] = [{
            "id": "default", "name": "默认服装", "desc": "待补充",
            "chapters": [1], "reason": "首次出场",
        }]
    data.setdefault("refs", {"sheet": "", "face": "", "outfits": {}})
    data.setdefault("approved", False)
    data.setdefault("version", 1)
    data.setdefault("notes", "")
    if not data.get("consistency_token"):
        data["consistency_token"] = build_token(data)
    if len(data["consistency_token"]) > 140:
        raise CharacterError("consistency_token 过长（>140字）；只保留可画的稳定特征")

    store = load(project)
    if any(c.get("id") == data["id"] for c in store["characters"]):
        raise CharacterError(f"人物 id 已存在：{data['id']}")
    store["characters"].append(data)
    save(project, store)
    return data


def build_token(char: dict[str, Any]) -> str:
    v = char.get("visual", {})
    parts = [char.get("name", "")]
    for key in ("age_range", "gender"):
        if v.get(key):
            parts.append(str(v[key]))
    for key in ("face", "skin", "hair", "eyes", "build"):
        if v.get(key):
            parts.append(str(v[key]))
    for key in ("accessories", "marks"):
        if v.get(key):
            parts.append("、".join(str(x) for x in v[key]))
    token = "，".join(p for p in parts if p)
    return token[:140]


def outfit_for(char: dict[str, Any], chapter: int) -> dict[str, Any]:
    outfits = char.get("visual", {}).get("outfits", [])
    matches = [o for o in outfits if chapter in [int(x) for x in o.get("chapters", [])]]
    if matches:
        return matches[0]
    if outfits:
        return outfits[0]
    return {"id": "default", "name": "默认服装", "desc": "待补充", "chapters": [], "reason": ""}


def outfit_prompt(char: dict[str, Any], outfit: dict[str, Any]) -> str:
    desc = outfit.get("desc") or outfit.get("name") or ""
    return f"；当前服装：{outfit.get('name','')}，{desc}" if desc else ""


def ref_candidates(project: Project, char: dict[str, Any], chapter: int) -> list[str]:
    """Image refs in priority order; only existing files."""
    refs = char.get("refs", {})
    outfit = outfit_for(char, chapter)
    candidates: list[str] = []
    if refs.get("sheet"):
        candidates.append(refs["sheet"])
    outfit_refs = refs.get("outfits", {}) or {}
    if outfit.get("id") in outfit_refs:
        candidates.append(outfit_refs[outfit["id"]])
    if refs.get("face"):
        candidates.append(refs["face"])
    return [p for p in candidates if p and (project.root / p).exists()]


def _check_image(path: Path) -> tuple[bool, str]:
    try:
        with Image.open(path) as img:
            img.verify()
        with Image.open(path) as img:
            return True, f"{img.width}x{img.height} {img.mode}"
    except Exception as exc:
        return False, str(exc)


def validate(project: Project, require_approved: bool = False) -> list[dict[str, str]]:
    issues: list[dict[str, str]] = []
    chars = all_characters(project)
    ids = set()
    names: dict[str, str] = {}
    for char in chars:
        cid = str(char.get("id", ""))
        label = f"人物 {cid or '?'}"
        if not ID_RE.match(cid):
            issues.append({"level": "FAIL", "message": f"{label}: id 非法"})
        if cid in ids:
            issues.append({"level": "FAIL", "message": f"{label}: id 重复"})
        ids.add(cid)
        name = str(char.get("name", ""))
        if name in names:
            issues.append({"level": "WARN", "message": f"{label}: 姓名与 {names[name]} 重复，检查是否别名未合并"})
        names[name] = cid
        if char.get("tier") not in TIERS:
            issues.append({"level": "FAIL", "message": f"{label}: tier 非法"})
        visual = char.get("visual", {})
        for field in ("age_range", "face", "hair", "eyes", "build"):
            if not visual.get(field):
                issues.append({"level": "WARN", "message": f"{label}: visual.{field} 为空"})
        outfits = visual.get("outfits", [])
        if not outfits:
            issues.append({"level": "FAIL", "message": f"{label}: 没有服装状态"})
        seen_outfits = set()
        for outfit in outfits:
            oid = str(outfit.get("id", ""))
            if not oid:
                issues.append({"level": "FAIL", "message": f"{label}: 服装缺少 id"})
            if oid in seen_outfits:
                issues.append({"level": "FAIL", "message": f"{label}: 服装 id 重复 {oid}"})
            seen_outfits.add(oid)
            if not outfit.get("chapters"):
                issues.append({"level": "WARN", "message": f"{label}: 服装 {oid} 未标适用章节"})
            if not outfit.get("reason"):
                issues.append({"level": "WARN", "message": f"{label}: 服装 {oid} 未写换装原因"})
        token = str(char.get("consistency_token", ""))
        if len(token) < 15:
            issues.append({"level": "WARN", "message": f"{label}: consistency_token 过短"})
        refs = char.get("refs", {})
        if require_approved and char.get("tier") in {"S", "A"} and not char.get("approved"):
            issues.append({"level": "FAIL", "message": f"{label}: 主要人物尚未确认设定图"})
        for key in ("sheet", "face"):
            rel = refs.get(key)
            if rel:
                try:
                    path = project.root / safe_relpath(rel)
                except ValueError as exc:
                    issues.append({"level": "FAIL", "message": f"{label}: {exc}"})
                    continue
                if not path.exists():
                    issues.append({"level": "FAIL", "message": f"{label}: 参考图不存在 {rel}"})
                else:
                    ok, detail = _check_image(path)
                    if not ok:
                        issues.append({"level": "FAIL", "message": f"{label}: 参考图损坏 {rel} ({detail})"})
        for oid, rel in (refs.get("outfits", {}) or {}).items():
            if rel and not (project.root / rel).exists():
                issues.append({"level": "FAIL", "message": f"{label}: 服装参考图不存在 {rel}"})
    # Validate storyboard references if storyboards exist.
    from .storyboard import load_chapter_files
    for chapter_file in load_chapter_files(project):
        try:
            data = read_json(chapter_file, {}) or {}
        except Exception:
            continue
        for page in data.get("pages", []):
            for panel in page.get("panels", []):
                for entry in panel.get("characters", []):
                    cid = entry.get("id")
                    if cid not in ids:
                        issues.append({
                            "level": "FAIL",
                            "message": f"分镜 ch{data.get('chapter')} p{page.get('page')} {panel.get('id')}: 未建档人物 {cid}",
                        })
                        continue
                    char = next(c for c in chars if c.get("id") == cid)
                    oid = entry.get("outfit")
                    outfit_ids = {o.get("id") for o in char.get("visual", {}).get("outfits", [])}
                    if oid and oid not in outfit_ids:
                        issues.append({
                            "level": "FAIL",
                            "message": f"分镜 ch{data.get('chapter')} p{page.get('page')} {panel.get('id')}: 服装 {oid} 未登记",
                        })
    return issues


def add_ref(project: Project, char_id: str, kind: str, source: Path, outfit_id: str | None = None) -> str:
    char = get(project, char_id)
    if kind not in {"sheet", "face", "outfit"}:
        raise CharacterError("ref --kind 必须是 sheet/face/outfit")
    source = Path(source).expanduser()
    if not source.exists():
        raise CharacterError(f"文件不存在：{source}")
    ok, detail = _check_image(source)
    if not ok:
        raise CharacterError(f"不是有效图片：{detail}")
    dest_dir = project.path("art", "characters", char_id)
    dest_dir.mkdir(parents=True, exist_ok=True)
    if kind == "outfit":
        if not outfit_id:
            raise CharacterError("--kind outfit 需要 --outfit <服装id>")
        outfit_ids = {o.get("id") for o in char.get("visual", {}).get("outfits", [])}
        if outfit_id not in outfit_ids:
            raise CharacterError(f"服装 id 未登记：{outfit_id}")
        dest = dest_dir / f"outfit-{outfit_id}{source.suffix.lower()}"
        char.setdefault("refs", {}).setdefault("outfits", {})[outfit_id] = dest.relative_to(project.root).as_posix()
    else:
        dest = dest_dir / f"{kind}{source.suffix.lower()}"
        char.setdefault("refs", {})[kind] = dest.relative_to(project.root).as_posix()
    if source.resolve() != dest.resolve():
        shutil.copy2(source, dest)
    store = load(project)
    for i, item in enumerate(store["characters"]):
        if item.get("id") == char_id:
            store["characters"][i] = char
    save(project, store)
    return dest.relative_to(project.root).as_posix()


def approve(project: Project, char_id: str) -> dict[str, Any]:
    char = get(project, char_id)
    if not char.get("refs", {}).get("sheet"):
        raise CharacterError("至少需要一张三视图/设定页参考图才能确认")
    store = load(project)
    for i, item in enumerate(store["characters"]):
        if item.get("id") == char_id:
            item["approved"] = True
            item["approved_at"] = now_iso()
            store["characters"][i] = item
            save(project, store)
            return item
    raise CharacterError(f"人物不存在：{char_id}")


def prompt_character(project: Project, char_id: str, chapter: int = 1) -> str:
    char = get(project, char_id)
    outfit = outfit_for(char, chapter)
    style = read_json(project.path("state", "style.json"), {}) or {}
    parts = [
        "角色设定页，同一人物正面/侧面/背面三视图，全身，站姿自然，白底，均匀棚拍光，无文字。",
        char.get("consistency_token", ""),
        outfit_prompt(char, outfit),
        f"画风：{style.get('style_name','现代彩色漫画')}，{style.get('line','')}，{style.get('color','')}。",
        "三视图比例一致，服装细节一致，干净线稿，色彩指定明确。",
    ]
    prompt = "".join(p for p in parts if p)
    if len(prompt) > 300:
        prompt = prompt[:296].rstrip("，。；") + "。"
    refs = ref_candidates(project, char, chapter)
    return (
        f"# 人物设定图提示词 — {char.get('name')}\n\n"
        f"- 人物 ID：`{char_id}`\n- 适用章节：{chapter}\n- 服装：`{outfit.get('id')}` {outfit.get('name')}\n"
        f"- 字符数：{len(prompt)} / 300\n\n"
        f"## 正向提示词\n\n```text\n{prompt}\n```\n\n"
        f"## 负向提示词\n\n```text\n{NEGATIVE}\n```\n\n"
        f"## 参考图\n\n" + ("\n".join(f"- `{r}`" for r in refs) if refs else "- 无（首次生成）") +
        "\n\n## 生成参数\n\n- 模型：Seedream 4.0 / 即梦\n- 画幅：3:4（1728×2304，2K）\n"
        "- 要求：三视图同一人物；生成后让用户确认，再 `character ref` + `character approve`。\n"
    )


def render_md(project: Project) -> str:
    chars = all_characters(project)
    lines = [
        "# 人物档案",
        "",
        "> 机器可读源：`state/characters.json`。本文件由 `ntm docs` 生成。",
        "",
        "## 总表",
        "",
        "| ID | 姓名 | 定位 | 层级 | 首次出场 | 参考图 | 确认 |",
        "|---|---|---|---|---|---|---|",
    ]
    for c in chars:
        first = c.get("first_appearance", {}) or {}
        refs = c.get("refs", {}) or {}
        ref_text = "有" if refs.get("sheet") or refs.get("face") else "无"
        lines.append(
            f"| {c.get('id')} | {c.get('name')} | {c.get('role')} | {c.get('tier')} | "
            f"第{first.get('chapter','?')}章 {first.get('scene','')} | {ref_text} | "
            f"{'是' if c.get('approved') else '否'} |"
        )
    lines += ["", "## 人物详情", ""]
    for c in chars:
        v = c.get("visual", {}) or {}
        lines += [
            f"### {c.get('name')}（`{c.get('id')}`）",
            "",
            f"- 定位：{c.get('role')} / {c.get('tier')} 级",
            f"- 年龄感：{v.get('age_range','')}；性别：{v.get('gender','')}",
            f"- 脸型/肤色：{v.get('face','')} / {v.get('skin','')}",
            f"- 眼睛/头发：{v.get('eyes','')} / {v.get('hair','')}",
            f"- 身材/身高：{v.get('build','')} / {v.get('height_cm','')}",
            f"- 配饰：{'、'.join(v.get('accessories', [])) or '无'}",
            f"- 特殊特征：{'、'.join(v.get('marks', [])) or '无'}",
            f"- 稳定 token：{c.get('consistency_token','')}",
            "- 服装状态：",
        ]
        for o in v.get("outfits", []):
            lines.append(
                f"  - `{o.get('id')}` {o.get('name')}：{o.get('desc')}；章节 {o.get('chapters')}；原因：{o.get('reason')}"
            )
        lines += [
            f"- 常见表情：{'、'.join(v.get('expressions', [])) or '待补充'}",
            f"- 证据：explicit {len(c.get('evidence',{}).get('explicit',[]))} 条 / "
            f"inferred {len(c.get('evidence',{}).get('inferred',[]))} 条 / "
            f"unknown {len(c.get('evidence',{}).get('unknown',[]))} 条",
            "",
        ]
    return "\n".join(lines).rstrip() + "\n"
