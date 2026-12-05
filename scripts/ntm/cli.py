"""Command-line interface for Novel to Manga."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import canon as canon_mod
from . import characters as chars_mod
from . import docs as docs_mod
from . import export as export_mod
from . import imagegen
from . import ingest as ingest_mod
from . import outline as outline_mod
from . import progress as progress_mod
from . import prompts as prompts_mod
from . import qc as qc_mod
from . import render as render_mod
from . import storyboard as storyboard_mod
from .constants import VERSION
from .doctor import render_text as doctor_text
from .doctor import run as doctor_run
from .layouts import describe_layouts
from .project import TEMPLATES, Project
from .util import FontManager, read_json, write_text


def _project(args: argparse.Namespace) -> Project:
    return Project.load(args.project)


def _print_issues(issues: list[dict[str, Any]]) -> tuple[int, int]:
    fails = [i for i in issues if i.get("level") == "FAIL"]
    warns = [i for i in issues if i.get("level") == "WARN"]
    for item in fails:
        print(f"FAIL  {item.get('message')}")
    for item in warns:
        print(f"WARN  {item.get('message')}")
    print(f"\nFAIL {len(fails)} / WARN {len(warns)}")
    return len(fails), len(warns)


# ---------------------------------------------------------------- commands

def cmd_init(args: argparse.Namespace) -> int:
    project = Project.create(
        args.path, title=args.title, author=args.author, style=args.style,
        direction=args.direction, dpi=args.dpi, force=args.force,
    )
    print(f"项目已创建：{project.root}")
    print(f"标题：{project.title} / 作者：{project.author}")
    print(f"规格：A5 / {project.dpi}dpi / {project.direction} / 全彩")
    print("\n下一步：")
    print(f"  python3 scripts/ntm.py ingest {project.root} <小说文件>")
    return 0


def cmd_ingest(args: argparse.Namespace) -> int:
    project = _project(args)
    if args.source == "-":
        text = sys.stdin.read()
        manifest = ingest_mod.ingest_text(project, text, source_name=args.source_name or "stdin")
    else:
        manifest = ingest_mod.ingest(project, args.source)
    print(f"导入完成：{len(manifest['chapters'])} 章 / {manifest['chars']} 字")
    print(f"源文件：{manifest.get('source_file')}  提取器：{manifest.get('extractor','-')}")
    for chapter in manifest["chapters"][:12]:
        print(f"  {chapter['number']:03d}  {chapter['title']}  ({chapter['chars']} 字)")
    if len(manifest["chapters"]) > 12:
        print(f"  ... 其余 {len(manifest['chapters']) - 12} 章见 novel/manifest.json")
    reading = ingest_mod.load_reading(project)
    print(f"阅读块：{len(reading.get('chunks', []))}；先运行 read-next，每块读完 read-mark。")
    return 0


def cmd_read_next(args: argparse.Namespace) -> int:
    project = _project(args)
    chunks = ingest_mod.next_chunks(project, args.count)
    if not chunks:
        print("全部阅读块已完成。")
        return 0
    if args.json:
        payload = [{"id": c["id"], "chapter": c["chapter"], "chars": c["chars"],
                    "text": ingest_mod.chunk_text(project, c)} for c in chunks]
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    for c in chunks:
        text = ingest_mod.chunk_text(project, c)
        print(f"===== {c['id']} | 第{c['chapter']}章 | {c['chars']} 字 =====")
        print(text)
        print()
    print("读完后标记：")
    for c in chunks:
        print(f"  python3 scripts/ntm.py read-mark {project.root} {c['id']}")
    return 0


def cmd_read_mark(args: argparse.Namespace) -> int:
    project = _project(args)
    reading = ingest_mod.mark_read(project, args.chunk_id)
    print(f"已标记 {args.chunk_id}；进度 {len(reading.get('completed', []))}/{len(reading.get('chunks', []))}")
    if reading.get("complete"):
        print("全文阅读完成。下一步：人物建档 / 章节规划。")
    else:
        nxt = reading.get("chunks", [])[reading.get("next_chunk", 0)] if reading.get("chunks") else None
        print(f"下一块：{nxt['id'] if nxt else '-'}")
    return 0


def cmd_canon(args: argparse.Namespace) -> int:
    project = _project(args)
    if args.canon_cmd == "add":
        entry = canon_mod.add(
            project, args.type, args.subject, args.field, args.value, args.evidence,
            quote=args.quote, chapter=args.chapter, note=args.note,
        )
        print(f"已记录 {entry['id']}：{entry['type']}/{entry['subject']}/{entry['field']} = {entry['value']} [{entry['evidence']}]")
        return 0
    if args.canon_cmd == "check":
        issues = canon_mod.check(project)
        fails, warns = _print_issues(issues)
        return 1 if fails else 0
    rows = canon_mod.find(project, subject=args.subject, entry_type=args.type)
    print(canon_mod.render_table(rows))
    return 0


def cmd_character(args: argparse.Namespace) -> int:
    project = _project(args)
    if args.char_cmd == "add":
        source = Path(args.source) if args.source else (TEMPLATES / "character.json")
        data = read_json(source)
        if not data:
            print(f"ERROR: 无法读取人物模板：{source}", file=sys.stderr)
            return 2
        char = chars_mod.add(project, data, char_id=args.id, name=args.name)
        print(f"已添加人物：{char['id']} / {char['name']}")
        print("下一步：补全 visual/token，生成设定图后 character ref + approve。")
        return 0
    if args.char_cmd == "list":
        rows = chars_mod.all_characters(project)
        if not rows:
            print("尚无人物。")
            return 0
        print("ID\t姓名\t定位\t层级\t确认")
        for c in rows:
            print(f"{c.get('id')}\t{c.get('name')}\t{c.get('role')}\t{c.get('tier')}\t{'是' if c.get('approved') else '否'}")
        return 0
    if args.char_cmd == "check":
        issues = chars_mod.validate(project, require_approved=not args.allow_unapproved)
        fails, _ = _print_issues(issues)
        return 1 if fails else 0
    if args.char_cmd == "ref":
        rel = chars_mod.add_ref(project, args.id, args.kind, Path(args.file), args.outfit)
        print(f"已导入参考图：{rel}")
        return 0
    if args.char_cmd == "approve":
        char = chars_mod.approve(project, args.id)
        print(f"已确认人物设定：{char['name']}")
        return 0
    if args.char_cmd == "prompt":
        text = chars_mod.prompt_character(project, args.id, chapter=args.chapter)
        if args.out:
            write_text(Path(args.out), text)
            print(f"已写入：{args.out}")
        else:
            print(text)
        return 0
    print("未知 character 子命令", file=sys.stderr)
    return 2


def cmd_outline(args: argparse.Namespace) -> int:
    project = _project(args)
    if args.outline_cmd == "set":
        outline_mod.set_from_file(project, Path(args.file))
        docs_mod.regenerate(project)
        print("章节规划已写入 state/outline.json，并更新 outline.md。")
        return 0
    data = outline_mod.load(project)
    print(f"章节数：{len(data.get('chapters', []))}")
    for ch in data.get("chapters", []):
        print(f"  {ch.get('chapter')}: {ch.get('title')} / {ch.get('page_target')} 页 / {ch.get('status')}")
    return 0


def cmd_storyboard(args: argparse.Namespace) -> int:
    project = _project(args)
    if args.sb_cmd == "new":
        data = storyboard_mod.new_chapter(
            project, args.chapter, args.title, args.pages, args.layout,
            args.source_chapters, args.force,
        )
        print(f"已创建第{args.chapter}章分镜：{len(data['pages'])} 页 -> {project.storyboard_path(args.chapter)}")
        print("下一步：逐页填写 scene/composition/dialogue；然后 validate。")
        return 0
    if args.sb_cmd == "index":
        write_text(project.path("storyboard.md"), storyboard_mod.index_md(project))
        print("已更新 storyboard.md")
        return 0
    if args.sb_cmd == "validate":
        issues = storyboard_mod.validate(project)
        fails, _ = _print_issues(issues)
        return 1 if fails else 0
    print("未知 storyboard 子命令", file=sys.stderr)
    return 2


def cmd_prompt(args: argparse.Namespace) -> int:
    project = _project(args)
    if args.prompt_cmd == "page":
        out = prompts_mod.write_page_pack(project, args.chapter, args.page)
        print(f"提示词包：{out['md']}")
        print(f"机读版：{out['json']}")
        pack = read_json(out["json"], {})
        for panel in pack.get("panels", []):
            print(f"  {panel['id']}: {panel['prompt_chars']}/300 字，{len(panel['refs'])} 张参考图，{panel['size']}")
        return 0
    if args.prompt_cmd == "character":
        text = chars_mod.prompt_character(project, args.id, chapter=args.chapter)
        print(text)
        return 0
    return 2


def cmd_art(args: argparse.Namespace) -> int:
    project = _project(args)
    if args.art_cmd == "import":
        rel = imagegen.import_panel(project, args.chapter, args.page, args.panel, args.file)
        print(f"已导入画格：{rel}")
        return 0
    if args.art_cmd == "import-spread":
        rel = imagegen.import_spread(project, args.chapter, args.group, args.file)
        print(f"已导入跨页图：{rel}")
        return 0
    if args.art_cmd == "generate":
        if args.backend != "ark":
            print("ERROR: 目前只实现 ark 后端；即梦插件请走 prompt page + art import。", file=sys.stderr)
            return 2
        result = imagegen.generate_page(project, args.chapter, args.page, dry_run=args.dry_run, force=args.force)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if any(r.get("error") for r in result.get("results", [])):
            return 1
        return 0
    return 2


def cmd_render(args: argparse.Namespace) -> int:
    project = _project(args)
    if args.all or args.page is None:
        results = render_mod.render_all(project, chapter=args.chapter, placeholder=args.placeholder, force=args.force)
    else:
        results = [render_mod.render_page(project, args.chapter, args.page, placeholder=args.placeholder, force=args.force)]
    for result in results:
        if result.get("skipped"):
            print(f"跳过（已存在）：{result['path']}")
        else:
            flag = " [PLACEHOLDER]" if result.get("placeholder") else ""
            print(f"已渲染：{result['path']}{flag}")
            for issue in result.get("issues", [])[:8]:
                print(f"  WARN: {issue}")
    if not results:
        print("没有可渲染页面。")
    return 0


def cmd_qc(args: argparse.Namespace) -> int:
    project = _project(args)
    if getattr(args, "approve", False):
        if args.page is None:
            print("ERROR: --approve 需要 --page", file=sys.stderr)
            return 2
        qc_mod.approve(project, args.chapter, args.page, args.notes)
        print(f"人工通过：ch{args.chapter} p{args.page}")
        return 0
    result = qc_mod.run(project, chapter=args.chapter, strict=args.strict)
    print(f"QC：FAIL {len(result['fails'])} / WARN {len(result['warns'])}")
    print("报告：qc/report.md")
    for item in result["fails"][:20]:
        print(f"  FAIL {item['message']}")
    return 0 if result["ok"] else 1


def cmd_export(args: argparse.Namespace) -> int:
    project = _project(args)
    outputs = []
    if args.format in {"pdf", "both"}:
        pdf = export_mod.export_pdf(project, out=args.out)
        outputs.append(f"PDF：{pdf['pdf']}（{pdf['pages']} 页，{pdf['bytes']} bytes）")
    if args.format in {"png", "both"}:
        png = export_mod.export_png(project)
        outputs.append(f"PNG：{png['dir']}（{png['pages']} 页）")
    if args.contact:
        sheet = export_mod.contact_sheet(project)
        outputs.append(f"联系表：{sheet}")
    print("\n".join(outputs))
    return 0


def cmd_progress(args: argparse.Namespace) -> int:
    project = _project(args)
    if args.note:
        progress_mod.add_note(project, args.note)
    docs_mod.regenerate(project)
    print(progress_mod.resume_text(project))
    return 0


def cmd_resume(args: argparse.Namespace) -> int:
    print(progress_mod.resume_text(_project(args)))
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    print(progress_mod.status_text(_project(args)))
    return 0


def cmd_docs(args: argparse.Namespace) -> int:
    project = _project(args)
    written = docs_mod.regenerate(project)
    print("已更新：" + "、".join(written))
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    project = _project(args)
    issues: list[dict[str, Any]] = []
    issues += [_with_level(i, "CHARACTER") for i in chars_mod.validate(project, require_approved=not args.allow_unapproved)]
    issues += [_with_level(i, "OUTLINE") for i in outline_mod.validate(project)]
    issues += [_with_level(i, "STORYBOARD") for i in storyboard_mod.validate(project)]
    issues += [_with_level(i, "CANON") for i in canon_mod.check(project)]
    reading = ingest_mod.load_reading(project)
    if project.data.get("source", {}).get("chapters", 0) and not reading.get("complete"):
        issues.append({"level": "WARN", "message": "全文尚未读完；正式绘制前必须完成"})
    if not project.data.get("source", {}).get("chapters", 0):
        issues.append({"level": "WARN", "message": "尚未导入小说"})
    fails, warns = _print_issues(issues)
    return 1 if fails or (args.strict and warns) else 0


def _with_level(issue: dict[str, str], code: str) -> dict[str, Any]:
    return {"level": issue.get("level", "WARN"), "code": code, "message": issue.get("message", "")}


def cmd_doctor(args: argparse.Namespace) -> int:
    data = doctor_run(args.project)
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(doctor_text(data))
    return 0


def cmd_layout(args: argparse.Namespace) -> int:
    print(describe_layouts())
    return 0


# ---------------------------------------------------------------- parser

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ntm", description="Novel to Manga production toolkit")
    parser.add_argument("--version", action="version", version=VERSION)
    parser.add_argument("--debug", action="store_true", help="show tracebacks")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init", help="create a project")
    p.add_argument("path")
    p.add_argument("--title", required=True)
    p.add_argument("--author", default="佚名")
    p.add_argument("--style", default="日式商业漫画线条 + 现代全彩赛璐璐上色")
    p.add_argument("--direction", choices=["ltr", "rtl"], default="ltr")
    p.add_argument("--dpi", type=int, default=300)
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("ingest", help="import a novel")
    p.add_argument("project")
    p.add_argument("source", help="TXT/MD/DOCX/EPUB/HTML/PDF path, or - for stdin")
    p.add_argument("--source-name", default="")
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("read-next", help="print the next unread chunk(s)")
    p.add_argument("project")
    p.add_argument("--count", type=int, default=1)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_read_next)

    p = sub.add_parser("read-mark", help="mark a chunk as read")
    p.add_argument("project")
    p.add_argument("chunk_id")
    p.set_defaults(func=cmd_read_mark)

    p = sub.add_parser("canon", help="evidence ledger")
    csub = p.add_subparsers(dest="canon_cmd", required=True)
    q = csub.add_parser("add")
    q.add_argument("project")
    q.add_argument("--type", required=True)
    q.add_argument("--subject", required=True)
    q.add_argument("--field", required=True)
    q.add_argument("--value", required=True)
    q.add_argument("--evidence", required=True, choices=["explicit", "inferred", "unknown"])
    q.add_argument("--quote", default="")
    q.add_argument("--chapter", type=int)
    q.add_argument("--note", default="")
    q.set_defaults(func=cmd_canon)
    q = csub.add_parser("check")
    q.add_argument("project")
    q.set_defaults(func=cmd_canon)
    q = csub.add_parser("list")
    q.add_argument("project")
    q.add_argument("--subject")
    q.add_argument("--type")
    q.set_defaults(func=cmd_canon)

    p = sub.add_parser("character", help="character bible")
    csub = p.add_subparsers(dest="char_cmd", required=True)
    q = csub.add_parser("add")
    q.add_argument("project")
    q.add_argument("--from", dest="source", default="")
    q.add_argument("--id")
    q.add_argument("--name")
    q.set_defaults(func=cmd_character)
    q = csub.add_parser("list")
    q.add_argument("project")
    q.set_defaults(func=cmd_character)
    q = csub.add_parser("check")
    q.add_argument("project")
    q.add_argument("--allow-unapproved", action="store_true")
    q.set_defaults(func=cmd_character)
    q = csub.add_parser("ref")
    q.add_argument("project")
    q.add_argument("--id", required=True)
    q.add_argument("--kind", choices=["sheet", "face", "outfit"], required=True)
    q.add_argument("--outfit")
    q.add_argument("--file", required=True)
    q.set_defaults(func=cmd_character)
    q = csub.add_parser("approve")
    q.add_argument("project")
    q.add_argument("--id", required=True)
    q.set_defaults(func=cmd_character)
    q = csub.add_parser("prompt")
    q.add_argument("project")
    q.add_argument("--id", required=True)
    q.add_argument("--chapter", type=int, default=1)
    q.add_argument("--out")
    q.set_defaults(func=cmd_character)

    p = sub.add_parser("outline", help="chapter plan")
    csub = p.add_subparsers(dest="outline_cmd", required=True)
    q = csub.add_parser("set")
    q.add_argument("project")
    q.add_argument("file")
    q.set_defaults(func=cmd_outline)
    q = csub.add_parser("show")
    q.add_argument("project")
    q.set_defaults(func=cmd_outline)

    p = sub.add_parser("storyboard", help="storyboard JSON")
    csub = p.add_subparsers(dest="sb_cmd", required=True)
    q = csub.add_parser("new")
    q.add_argument("project")
    q.add_argument("--chapter", type=int, required=True)
    q.add_argument("--title", required=True)
    q.add_argument("--pages", type=int, default=1)
    q.add_argument("--layout")
    q.add_argument("--source-chapters", type=int, nargs="*")
    q.add_argument("--force", action="store_true")
    q.set_defaults(func=cmd_storyboard)
    q = csub.add_parser("index")
    q.add_argument("project")
    q.set_defaults(func=cmd_storyboard)
    q = csub.add_parser("validate")
    q.add_argument("project")
    q.set_defaults(func=cmd_storyboard)

    p = sub.add_parser("prompt", help="image prompt packs")
    csub = p.add_subparsers(dest="prompt_cmd", required=True)
    q = csub.add_parser("page")
    q.add_argument("project")
    q.add_argument("--chapter", type=int, required=True)
    q.add_argument("--page", type=int, required=True)
    q.set_defaults(func=cmd_prompt)
    q = csub.add_parser("character")
    q.add_argument("project")
    q.add_argument("--id", required=True)
    q.add_argument("--chapter", type=int, default=1)
    q.set_defaults(func=cmd_prompt)

    p = sub.add_parser("art", help="panel art import/generation")
    csub = p.add_subparsers(dest="art_cmd", required=True)
    q = csub.add_parser("import")
    q.add_argument("project")
    q.add_argument("--chapter", type=int, required=True)
    q.add_argument("--page", type=int, required=True)
    q.add_argument("--panel", required=True)
    q.add_argument("file")
    q.set_defaults(func=cmd_art)
    q = csub.add_parser("import-spread")
    q.add_argument("project")
    q.add_argument("--chapter", type=int, required=True)
    q.add_argument("--group", required=True)
    q.add_argument("file")
    q.set_defaults(func=cmd_art)
    q = csub.add_parser("generate")
    q.add_argument("project")
    q.add_argument("--chapter", type=int, required=True)
    q.add_argument("--page", type=int, required=True)
    q.add_argument("--backend", default="ark")
    q.add_argument("--dry-run", action="store_true")
    q.add_argument("--force", action="store_true")
    q.set_defaults(func=cmd_art)

    p = sub.add_parser("render", help="compose pages")
    p.add_argument("project")
    p.add_argument("--chapter", type=int, default=1)
    p.add_argument("--page", type=int)
    p.add_argument("--all", action="store_true")
    p.add_argument("--placeholder", action="store_true")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_render)

    p = sub.add_parser("qc", help="quality checks")
    p.add_argument("project")
    p.add_argument("--chapter", type=int)
    p.add_argument("--strict", action="store_true")
    p.add_argument("--approve", action="store_true", help="record a human approval")
    p.add_argument("--page", type=int)
    p.add_argument("--notes", default="")
    p.set_defaults(func=cmd_qc)

    p = sub.add_parser("export", help="PDF/PNG export")
    p.add_argument("project")
    p.add_argument("--format", choices=["pdf", "png", "both"], default="both")
    p.add_argument("--out")
    p.add_argument("--contact", action="store_true")
    p.set_defaults(func=cmd_export)

    p = sub.add_parser("progress", help="update progress.md")
    p.add_argument("project")
    p.add_argument("--note", default="")
    p.set_defaults(func=cmd_progress)

    p = sub.add_parser("resume", help="new-dialogue handoff")
    p.add_argument("project")
    p.set_defaults(func=cmd_resume)

    p = sub.add_parser("status", help="machine-ish status")
    p.add_argument("project")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("docs", help="regenerate markdown docs")
    p.add_argument("project")
    p.set_defaults(func=cmd_docs)

    p = sub.add_parser("validate", help="validate project/storyboard/canon")
    p.add_argument("project")
    p.add_argument("--strict", action="store_true")
    p.add_argument("--allow-unapproved", action="store_true")
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("doctor", help="environment report")
    p.add_argument("project", nargs="?")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("layout", help="layout presets")
    p.add_argument("layout_cmd", nargs="?", default="list", choices=["list"])
    p.set_defaults(func=cmd_layout)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except BrokenPipeError:
        return 0
    except Exception as exc:
        if getattr(args, "debug", False):
            raise
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
