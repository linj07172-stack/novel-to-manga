"""Six acceptance scenarios. Run: python3 -m unittest discover -s tests -v"""
from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from PIL import Image

from helpers import (
    make_art,
    make_character,
    make_project,
    make_storyboard,
    novel_text,
    pdf_count,
    pdf_mediabox,
    run,
    set_outline,
)

from ntm import characters as characters_mod
from ntm import export as export_mod
from ntm import imagegen
from ntm import ingest as ingest_mod
from ntm import outline as outline_mod
from ntm import progress as progress_mod
from ntm import prompts as prompts_mod
from ntm import qc as qc_mod
from ntm import render as render_mod
from ntm import storyboard as storyboard_mod
from ntm.util import read_json, write_json


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory(prefix="ntm-test-")
        self.tmp = Path(self._td.name)
        self.addCleanup(self._td.cleanup)

    def short_novel(self, chapters: int = 2) -> str:
        return novel_text(chapters=chapters, paragraphs=3)


class TestShortStory(Base):
    def test_short_story_two_pages_pdf(self) -> None:
        p = make_project(self.tmp / "short", "雨夜短篇", self.short_novel(2))
        self.assertEqual(p.data["source"]["chapters"], 2)
        self.assertTrue(ingest_mod.load_reading(p)["complete"])
        make_character(p, "lin_wan", "林晚", tier="S")
        set_outline(p, [1], page_target=2)
        make_storyboard(p, 1, "雨夜", [
            {"layout": "tier_1_2", "scene": "旧宅门口，夜雨", "panels": [
                {"shot": "wide", "angle": "low", "characters": [{"id": "lin_wan", "outfit": "default"}],
                 "dialogue": []},
                {"shot": "close", "angle": "eye", "characters": [{"id": "lin_wan", "outfit": "default"}],
                 "dialogue": [{"speaker": "lin_wan", "text": "……铜钥匙呢？", "kind": "speech", "anchor": "tr"}]},
                {"shot": "medium", "angle": "high", "characters": [{"id": "lin_wan", "outfit": "default"}],
                 "dialogue": [{"speaker": "narrator", "text": "母亲说过：别去地下室。", "kind": "narration", "anchor": "tl"}]},
            ]},
            {"layout": "dialogue_3", "scene": "地下室门口，夜", "panels": [
                {"shot": "medium", "angle": "eye", "characters": [{"id": "lin_wan", "outfit": "default"}],
                 "dialogue": [{"speaker": "lin_wan", "text": "谁？", "kind": "speech", "anchor": "tl"}]},
                {"shot": "close", "angle": "high", "characters": [{"id": "lin_wan", "outfit": "default"}],
                 "dialogue": [{"speaker": "lin_wan", "text": "妈……？", "kind": "thought", "anchor": "tr"}]},
                {"shot": "wide", "angle": "low", "characters": [{"id": "lin_wan", "outfit": "default"}],
                 "dialogue": [{"speaker": "narrator", "text": "门缝里透出暖光。", "kind": "narration", "anchor": "bc"}],
                 "sfx": ["吱——"]},
            ]},
        ], source_chapters=[1, 2])

        self.assertEqual(run("validate", str(p.root)).returncode, 0)
        # Exercise the manual/native-plugin import command before rendering.
        first_art = p.root / storyboard_mod.load_chapter(p, 1)["pages"][0]["panels"][0]["art"]
        run("art", "import", str(p.root), "--chapter", "1", "--page", "1", "--panel", "p01", str(first_art))
        results = render_mod.render_all(p)
        self.assertEqual(len(results), 2)
        self.assertTrue(all(not r["placeholder"] for r in results))
        qc = qc_mod.run(p)
        self.assertTrue(qc["ok"], qc["fails"])

        page1 = p.page_path(1, 1)
        with Image.open(page1) as img:
            self.assertEqual(img.size, p.page_size)
            self.assertEqual(img.mode, "RGB")
        side = read_json(page1.with_suffix(".lettering.json"))
        self.assertEqual(len(side["balloons"]), 2)
        self.assertIn("铜钥匙", json.dumps(side, ensure_ascii=False))

        pdf = export_mod.export_pdf(p)["pdf"]
        self.assertEqual(pdf_count(pdf), 2)
        self.assertIn("419.52", pdf_mediabox(pdf))
        self.assertGreater(pdf.stat().st_size, 50_000)

        # Evidence ledger rejects invented quotes and accepts verified ones.
        bad = run("canon", "add", str(p.root), "--type", "character", "--subject", "lin_wan",
                  "--field", "hair", "--value", "金发", "--evidence", "explicit",
                  "--quote", "她有一头金发", "--chapter", "1", check=False)
        self.assertNotEqual(bad.returncode, 0)
        good = run("canon", "add", str(p.root), "--type", "character", "--subject", "lin_wan",
                   "--field", "rain", "--value", "雨落在铁皮雨棚上", "--evidence", "explicit",
                   "--quote", "雨落在铁皮雨棚上", "--chapter", "1")
        self.assertIn("已记录", good.stdout)


class TestManyCharacters(Base):
    def test_twelve_characters_and_last_chapter(self) -> None:
        p = make_project(self.tmp / "many", "群像长篇", self.short_novel(12))
        self.assertEqual(p.data["source"]["chapters"], 12)
        self.assertTrue(ingest_mod.load_reading(p)["complete"])
        self.assertGreater(p.data["source"]["chars"], 1500)
        last = p.chapter_path(12).read_text(encoding="utf-8")
        self.assertIn("第12章", last)

        chars = []
        for i in range(1, 15):
            tier = "S" if i <= 2 else "A"
            chars.append(make_character(p, f"char_{i:02d}", f"角色{i:02d}", tier=tier,
                                        chapters=list(range(1, 13))))
        self.assertEqual(len(characters_mod.all_characters(p)), 14)
        set_outline(p, [1], page_target=1)
        make_storyboard(p, 1, "群像测试", [
            {"layout": "action_5", "scene": "雨夜街道", "panels": [
                {"characters": [{"id": "char_01", "outfit": "default"},
                                {"id": "char_02", "outfit": "default"},
                                {"id": "char_03", "outfit": "default"}],
                 "dialogue": [{"speaker": "char_01", "text": "她来了。", "kind": "speech", "anchor": "tl"}]},
                {"characters": [{"id": "char_04", "outfit": "default"}],
                 "dialogue": [{"speaker": "char_04", "text": "别回头。", "kind": "speech", "anchor": "tr"}]},
                {"characters": [{"id": "char_05", "outfit": "default"}], "dialogue": []},
                {"characters": [{"id": "char_06", "outfit": "default"}], "dialogue": []},
                {"characters": [{"id": "char_07", "outfit": "default"}],
                 "dialogue": [{"speaker": "narrator", "text": "雨声盖住了脚步声。", "kind": "narration", "anchor": "bc"}]},
            ]},
        ])
        pack = prompts_mod.build_page_pack(p, 1, 1)
        self.assertEqual(len(pack["panels"]), 5)
        for panel in pack["panels"]:
            self.assertLessEqual(len(panel["prompt"]), 300, panel["prompt"])
            self.assertLessEqual(len(panel["refs"]), 5)
        self.assertEqual(run("validate", str(p.root)).returncode, 0)
        render_mod.render_page(p, 1, 1)
        qc = qc_mod.run(p)
        self.assertTrue(qc["ok"], qc["fails"])


class TestBattle(Base):
    def test_battle_layouts_and_repetition_gate(self) -> None:
        p = make_project(self.tmp / "battle", "战斗篇", self.short_novel(3))
        make_character(p, "a", "甲", tier="S", chapters=[1])
        make_character(p, "b", "乙", tier="A", chapters=[1])
        set_outline(p, [1], page_target=5)
        layouts = ["action_5", "focus_1_3", "grid_2x2", "strip_3", "dialogue_3"]
        specs = []
        for i, layout in enumerate(layouts):
            n = {"action_5": 5, "focus_1_3": 4, "grid_2x2": 4, "strip_3": 3, "dialogue_3": 3}[layout]
            panels = []
            for j in range(n):
                who = "a" if j % 2 == 0 else "b"
                panels.append({
                    "characters": [{"id": who, "outfit": "default"}],
                    "shot": "medium",
                    "angle": "dutch" if i == 0 else "eye",
                    "dialogue": [{"speaker": who, "text": f"第{i + 1}页第{j + 1}格。", "kind": "speech", "anchor": "tl"}],
                    "sfx": ["轰！"] if i == 0 else [],
                })
            specs.append({"layout": layout, "scene": f"战斗场景{i + 1}", "panels": panels})
        make_storyboard(p, 1, "交锋", specs)
        self.assertEqual(run("validate", str(p.root)).returncode, 0)
        render_mod.render_all(p)
        qc = qc_mod.run(p)
        self.assertTrue(qc["ok"], qc["fails"])
        pdf = export_mod.export_pdf(p)["pdf"]
        self.assertEqual(pdf_count(pdf), 5)

        # Three identical consecutive layouts must be rejected.
        p2 = make_project(self.tmp / "repetition", "重复版式", self.short_novel(1))
        make_character(p2, "a", "甲", tier="S", chapters=[1])
        set_outline(p2, [1], page_target=3)
        make_storyboard(p2, 1, "重复", [
            {"layout": "grid_2x2", "panels": [{"characters": [{"id": "a", "outfit": "default"}],
                                               "dialogue": [{"speaker": "a", "text": "一", "kind": "speech"}]}] * 4}
            for _ in range(3)
        ])
        issues = storyboard_mod.validate(p2)
        self.assertTrue(any(i["level"] == "FAIL" and "版式重复" in i["message"] for i in issues), issues)


class TestPsychological(Base):
    def test_overflow_then_fix(self) -> None:
        p = make_project(self.tmp / "psych", "心理篇", self.short_novel(1))
        make_character(p, "a", "甲", tier="S", chapters=[1])
        set_outline(p, [1], page_target=1)
        long_text = "她不知道该怎么呼吸。" * 50
        make_storyboard(p, 1, "内心", [{
            "layout": "psych_4", "scene": "狭小房间，夜",
            "panels": [
                {"characters": [{"id": "a", "outfit": "default"}],
                 "dialogue": [{"speaker": "a", "text": long_text, "kind": "thought", "anchor": "tl"}]},
                {"characters": [{"id": "a", "outfit": "default"}], "dialogue": []},
                {"characters": [{"id": "a", "outfit": "default"}],
                 "dialogue": [{"speaker": "narrator", "text": "窗外没有声音。", "kind": "narration", "anchor": "bc"}]},
                {"characters": [{"id": "a", "outfit": "default"}], "dialogue": []},
            ],
        }])
        result = render_mod.render_page(p, 1, 1)
        self.assertTrue(result.get("issues"))
        qc = qc_mod.run(p)
        self.assertFalse(qc["ok"])
        side = read_json(p.page_path(1, 1).with_suffix(".lettering.json"))
        self.assertTrue(any("溢出" in x or "超出" in x for x in side["issues"]))

        # Fix the copy (not the font): a real editor would split the sentence.
        data = storyboard_mod.load_chapter(p, 1)
        data["pages"][0]["panels"][0]["dialogue"][0]["text"] = "她不知道该怎么呼吸。"
        storyboard_mod.save_chapter(p, data)
        render_mod.render_page(p, 1, 1, force=True)
        qc2 = qc_mod.run(p)
        self.assertTrue(qc2["ok"], qc2["fails"])


class TestOutfitsAndScenes(Base):
    def test_outfit_states_and_wrong_outfit(self) -> None:
        p = make_project(self.tmp / "outfits", "换装篇", self.short_novel(3))
        outfits = [
            {"id": "school", "name": "校服", "desc": "深蓝外套、白衬衫、灰裙", "chapters": [1], "reason": "学校"},
            {"id": "rain", "name": "雨衣", "desc": "米色透明雨衣，内搭校服", "chapters": [2], "reason": "暴雨"},
            {"id": "home", "name": "家居服", "desc": "灰色针织衫、深色长裤", "chapters": [3], "reason": "回家"},
        ]
        make_character(p, "a", "林晚", tier="S", outfits=outfits, chapters=[1, 2, 3])
        set_outline(p, [1, 2, 3], page_target=1)
        for c, outfit in ((1, "school"), (2, "rain"), (3, "home")):
            make_storyboard(p, c, f"第{c}章", [{
                "layout": "tier_1_2", "panel_count": 1,
                "panels": [{"characters": [{"id": "a", "outfit": outfit}],
                            "dialogue": [{"speaker": "a", "text": f"第{c}章。", "kind": "speech"}]}],
                "scene": f"场景{c}",
            }], source_chapters=[c])
        self.assertEqual(run("validate", str(p.root)).returncode, 0)
        pack2 = prompts_mod.build_page_pack(p, 2, 1)
        self.assertIn("米色透明雨衣", pack2["panels"][0]["prompt"])

        # A wrong outfit for the chapter is a hard failure.
        data = storyboard_mod.load_chapter(p, 1)
        data["pages"][0]["panels"][0]["characters"][0]["outfit"] = "rain"
        storyboard_mod.save_chapter(p, data)
        issues = storyboard_mod.validate(p)
        self.assertTrue(any(i["level"] == "FAIL" and "未标适用第1章" in i["message"] for i in issues), issues)
        data["pages"][0]["panels"][0]["characters"][0]["outfit"] = "school"
        storyboard_mod.save_chapter(p, data)

        render_mod.render_all(p)
        qc = qc_mod.run(p)
        self.assertTrue(qc["ok"], qc["fails"])


class TestResumeAndFormats(Base):
    def test_resume_after_new_process_and_docx(self) -> None:
        p = make_project(self.tmp / "resume", "续作测试", self.short_novel(2))
        make_character(p, "a", "林晚", tier="S", chapters=[1])
        set_outline(p, [1], page_target=3)
        make_storyboard(p, 1, "续作", [
            {"layout": "grid_2x2", "panels": [
                {"characters": [{"id": "a", "outfit": "default"}],
                 "dialogue": [{"speaker": "a", "text": "第一页。", "kind": "speech"}]}
            ] * 4},
            {"layout": "strip_3", "panels": [
                {"characters": [{"id": "a", "outfit": "default"}],
                 "dialogue": [{"speaker": "a", "text": "第二页。", "kind": "speech"}]}
            ] * 3},
            {"layout": "dialogue_3", "panels": [
                {"characters": [{"id": "a", "outfit": "default"}],
                 "dialogue": [{"speaker": "a", "text": "第三页。", "kind": "speech"}]}
            ] * 3},
        ])
        render_mod.render_page(p, 1, 1)
        qc_mod.run(p)
        run("qc", str(p.root), "--approve", "--chapter", "1", "--page", "1", "--notes", "测试确认")
        proc = run("resume", str(p.root))
        self.assertIn("第1章 第2页", proc.stdout)
        self.assertIn("下一动作", proc.stdout)

        # A new CLI process must recover state from disk and render page 2.
        run("render", str(p.root), "--chapter", "1", "--page", "2", "--force")
        self.assertTrue(p.page_path(1, 2).exists())
        run("progress", str(p.root), "--note", "新进程续作")
        self.assertTrue((p.root / "progress.md").exists())
        self.assertIn("新进程续作", (p.root / "progress.md").read_text(encoding="utf-8"))

        # DOCX ingestion, standard library only.
        docx = self.tmp / "mini.docx"
        xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:body>
<w:p><w:r><w:t>第一章 起点</w:t></w:r></w:p>
<w:p><w:r><w:t>这是第一章的正文，足够长以便通过最小长度检查。雨落在窗外。</w:t></w:r></w:p>
<w:p><w:r><w:t>第二章 转折</w:t></w:r></w:p>
<w:p><w:r><w:t>这是第二章的正文，也有足够长度。她推开地下室的门。</w:t></w:r></w:p>
</w:body></w:document>"""
        with zipfile.ZipFile(docx, "w") as zf:
            zf.writestr("word/document.xml", xml)
        p2 = make_project(self.tmp / "docx", "DOCX 测试")
        manifest = ingest_mod.ingest(p2, docx)
        self.assertEqual(len(manifest["chapters"]), 2)
        self.assertEqual(manifest["extractor"], "docx-stdlib")

        # External image API must fail closed without a key, not fake success.
        with self.assertRaises(imagegen.ArtError):
            imagegen.generate_page(p, 1, 3)
        self.assertEqual(run("art", "generate", str(p.root), "--chapter", "1", "--page", "3",
                             check=False).returncode, 2)


class TestPrompts(Base):
    def test_prompt_length_and_refs(self) -> None:
        p = make_project(self.tmp / "prompts", "提示词", self.short_novel(1))
        for i in range(1, 4):
            make_character(p, f"c{i}", f"角色{i}", tier="S", chapters=[1])
        set_outline(p, [1], page_target=1)
        make_storyboard(p, 1, "提示词", [{
            "layout": "grid_2x2", "panels": [
                {"characters": [{"id": "c1", "outfit": "default"},
                                {"id": "c2", "outfit": "default"},
                                {"id": "c3", "outfit": "default"}],
                 "dialogue": [{"speaker": "c1", "text": "测试。", "kind": "speech"}]},
                {"characters": [{"id": "c1", "outfit": "default"}], "dialogue": []},
                {"characters": [{"id": "c2", "outfit": "default"}], "dialogue": []},
                {"characters": [{"id": "c3", "outfit": "default"}], "dialogue": []},
            ],
        }])
        pack = prompts_mod.build_page_pack(p, 1, 1)
        for panel in pack["panels"]:
            self.assertLessEqual(len(panel["prompt"]), 300)
            self.assertLessEqual(len(panel["refs"]), 5)
            self.assertIn("无文字", panel["prompt"])
            self.assertIn("无对白框", panel["prompt"])
        # Prompt pack should be written and readable.
        paths = prompts_mod.write_page_pack(p, 1, 1)
        self.assertTrue(paths["md"].exists())
        self.assertTrue(paths["json"].exists())


class TestSpread(Base):
    def test_spread_pair_and_wide_art(self) -> None:
        p = make_project(self.tmp / "spread", "跨页", self.short_novel(1))
        make_character(p, "a", "甲", tier="S", chapters=[1])
        set_outline(p, [1], page_target=2)
        wide_src = self.tmp / "wide.png"
        Image.new("RGB", (2400, 1200), (30, 50, 80)).save(wide_src)
        pages = []
        for page_no, side in ((1, "left"), (2, "right")):
            pages.append({
                "page": page_no, "type": "spread", "layout": "spread_half",
                "spread_group": "sp1", "spread_side": side,
                "spread_art": "art/spreads/sp1.png",
                "scene": "跨页场景", "time": "夜", "location": "loc",
                "characters": ["a"],
                "panels": [{
                    "id": "p01", "rect": [0, 0, 1, 1], "shot": "wide", "angle": "low",
                    "composition": "横跨两页", "action": "站在中央", "expression": "震动",
                    "characters": [{"id": "a", "outfit": "default"}],
                    "dialogue": [{"speaker": "narrator", "text": "这一夜，雨没有停。", "kind": "narration", "anchor": "bc"}],
                    "sfx": [], "palette": "冷蓝", "lighting": "侧光", "continuity": "跨页",
                    "art": f"art/panels/ch001-p{page_no:03d}-p01.png",
                }],
            })
        storyboard_mod.save_chapter(p, {
            "chapter": 1, "title": "跨页", "source_chapters": [1], "summary": "跨页测试",
            "must_keep": [], "adaptation_notes": [], "pages": pages,
        })
        proc = run("art", "import-spread", str(p.root), "--chapter", "1", "--group", "sp1", str(wide_src))
        self.assertIn("已导入跨页图", proc.stdout)
        self.assertTrue(p.path("art", "spreads", "sp1.png").exists())
        self.assertEqual(run("validate", str(p.root)).returncode, 0)
        pack = prompts_mod.build_page_pack(p, 1, 1)
        self.assertIn("spread", pack)
        self.assertEqual(pack["spread"]["size"], "4096x2048")
        render_mod.render_page(p, 1, 1)
        render_mod.render_page(p, 1, 2)
        qc = qc_mod.run(p)
        self.assertTrue(qc["ok"], qc["fails"])
        pdf = export_mod.export_pdf(p)["pdf"]
        self.assertEqual(pdf_count(pdf), 2)


class TestInputFormats(Base):
    def test_epub_markdown_and_stdin(self) -> None:
        epub = self.tmp / "mini.epub"
        with zipfile.ZipFile(epub, "w") as zf:
            zf.writestr("mimetype", "application/epub+zip")
            zf.writestr("META-INF/container.xml", """<?xml version="1.0"?>
<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>""")
            zf.writestr("OEBPS/content.opf", """<?xml version="1.0"?>
<package xmlns="http://www.idpf.org/2007/opf"><manifest>
<item id="c1" href="c1.xhtml"/><item id="c2" href="c2.xhtml"/></manifest>
<spine><itemref idref="c1"/><itemref idref="c2"/></spine></package>""")
            zf.writestr("OEBPS/c1.xhtml", "<html><body><h1>第一章 起点</h1><p>这是第一章的正文，足够长以便导入。雨落在窗外。</p></body></html>")
            zf.writestr("OEBPS/c2.xhtml", "<html><body><h1>第二章 转折</h1><p>这是第二章的正文，也有足够长度。她推开门。</p></body></html>")
        p = make_project(self.tmp / "epub", "EPUB")
        manifest = ingest_mod.ingest(p, epub)
        self.assertEqual(manifest["extractor"], "epub-stdlib")
        self.assertEqual(len(manifest["chapters"]), 2)

        md = "# 第一章 起点\n\n这是第一章的正文，足够长以便导入。\n\n## 第二章 转折\n\n这是第二章的正文，也有足够长度。\n"
        p2 = make_project(self.tmp / "md", "Markdown")
        proc = run("ingest", str(p2.root), "-", input_text=md)
        self.assertIn("2 章", proc.stdout)
        from ntm.project import Project
        self.assertEqual(Project.load(p2.root).data["source"]["chapters"], 2)

    def test_placeholder_fails_qc(self) -> None:
        p = make_project(self.tmp / "placeholder", "占位", self.short_novel(1))
        make_character(p, "a", "甲", tier="S", chapters=[1])
        set_outline(p, [1], page_target=1)
        make_storyboard(p, 1, "占位", [{
            "layout": "grid_2x2", "panels": [
                {"characters": [{"id": "a", "outfit": "default"}],
                 "dialogue": [{"speaker": "a", "text": "测试。", "kind": "speech"}]}
            ] * 4,
        }])
        # Remove art and render a clearly marked placeholder.
        for panel in storyboard_mod.load_chapter(p, 1)["pages"][0]["panels"]:
            (p.root / panel["art"]).unlink(missing_ok=True)
            panel["art"] = "art/panels/nonexistent.png"
        data = storyboard_mod.load_chapter(p, 1)
        for panel in data["pages"][0]["panels"]:
            panel["art"] = "art/panels/nonexistent.png"
        storyboard_mod.save_chapter(p, data)
        result = render_mod.render_page(p, 1, 1, placeholder=True)
        self.assertTrue(result["placeholder"])
        qc = qc_mod.run(p)
        self.assertFalse(qc["ok"])
        self.assertTrue(any(i["code"] == "PLACEHOLDER" for i in qc["fails"]), qc["fails"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
