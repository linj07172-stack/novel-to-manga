# Novel to Manga

[![CI](https://github.com/linj07172-stack/novel-to-manga/actions/workflows/ci.yml/badge.svg)](https://github.com/linj07172-stack/novel-to-manga/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/linj07172-stack/novel-to-manga?color=blue)](https://github.com/linj07172-stack/novel-to-manga/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-yellow.svg)](INSTALL.md)

[English](README.en.md) · [安装](INSTALL.md) · [参与贡献](CONTRIBUTING.md) · [更新日志](CHANGELOG.md) · [测试报告](TEST_REPORT.md)

把一部长篇小说做成 **A5 竖版、全彩、中文对白、左→右阅读的商业漫画书** 的 AI Skill 与制作工具链。

这不是“小说配图生成器”。它把工作拆成十个可检查的阶段：

```text
小说读取 → 解析 → 人物建档 → 剧情拆分 → 漫画剧本 → 分镜
→ 人物视觉设定 → 逐格生图 → 分层排版 → 质检 → 项目归档/PDF
```

核心设计：**人物一致性靠资产，长篇连续性靠项目文件，中文靠排版层，质量靠逐页门禁。**

---

## 1. 先看平台事实

本 Skill 按豆包工作伙伴（企业工作伙伴）的 Agent Skills 规范构建：

- 目录：`SKILL.md` + `scripts/` + `references/` + `assets/`。
- 上传：`.zip`（本包）或单文件 `.skill`；单包 ≤10MB、≤200 文件。
- `SKILL.md`：YAML frontmatter，`name` 仅小写英文/数字/连字符，`description` ≤1024 字符。
- 豆包工作可调用**即梦官方插件**（Seedream 4.0）生图：提示词建议 ≤300 汉字；参考图 ≤5 张、合计 ≤10MB；输出 1K/2K/4K；生成图 URL 约 1 个月有效。
- 平台是否开放 Bash/Python 取决于部署。`doctor` 会如实报告；没有代码执行时，退化为“制作包 + 即梦逐格出图”，**不谎称已排版/成书**。

详细核实记录与来源：`references/platform-doubao.md`。

## 2. 目录结构

```text
novel-to-manga/
├── SKILL.md                 # 给智能体的操作手册（≤500 行）
├── README.md                # 本文件（中文）
├── README.en.md             # English
├── INSTALL.md               # 安装与排障
├── TEST_REPORT.md           # 实际测试结果与限制
├── CONTRIBUTING.md          # 开发与提交约定
├── CHANGELOG.md             # 版本记录
├── CODE_OF_CONDUCT.md
├── SECURITY.md
├── Makefile                 # make doctor / test / zip
├── LICENSE
├── VERSION
├── requirements-optional.txt
├── .github/                 # CI、发布流程、Issue/PR 模板
│   ├── workflows/ci.yml
│   ├── workflows/release.yml
│   └── ISSUE_TEMPLATE/
├── references/              # 按阶段读取的领域知识
│   ├── platform-doubao.md
│   ├── novel-analysis.md
│   ├── character-consistency.md
│   ├── storyboard.md
│   ├── art-direction.md
│   ├── lettering-layout.md
│   ├── production-qc.md
│   ├── long-project.md
│   └── export.md
├── scripts/
│   ├── ntm.py               # CLI 入口
│   └── ntm/                 # 读取/建档/分镜/提示词/排版/质检/导出
├── assets/
│   ├── templates/           # 项目文档、人物、分镜模板
│   └── schemas/             # JSON Schema（文档用途）
├── tests/                   # 六个验收场景 + 提示词单测
├── docs/                    # 架构说明
└── examples/                # 演示项目（合成画面，仅验证版式）
```

运行项目时另建目录（不要写进 Skill 包）：

```text
projects/<slug>/
├── project.json / project.md / progress.md
├── characters.md / worldbuilding.md / timeline.md
├── outline.md / storyboard.md / style-guide.md
├── novel/                 # 原文、章节、manifest
├── state/                 # 机器可读真相：人物、大纲、分镜、证据、QC
├── art/                   # 人物参考、逐格图、提示词
├── pages/                 # A5 300dpi 页面
├── qc/                    # 报告
└── exports/               # PDF / PNG
```

## 3. 本地快速开始

要求：Python ≥3.9、Pillow、支持简体中文的字体（Noto Sans CJK / 思源黑体）。PDF 输入另需 `pypdf` 或 `pdftotext`。

```bash
git clone https://github.com/<你的用户名>/novel-to-manga.git
cd novel-to-manga
python3 scripts/ntm.py doctor
```

没有 git 也行：在仓库页点 **Code → Download ZIP**，解压后进入目录，命令相同。

建项目、导入小说：

```bash
python3 scripts/ntm.py init ./projects/yuye \
  --title "雨夜" --author "某某" --direction ltr

python3 scripts/ntm.py ingest ./projects/yuye ./雨夜.docx
```

分批阅读并记证据：

```bash
python3 scripts/ntm.py read-next ./projects/yuye --count 1
python3 scripts/ntm.py read-mark ./projects/yuye chunk-0001
python3 scripts/ntm.py canon add ./projects/yuye \
  --type character --subject lin_wan --field hair \
  --value "黑色齐肩发" --evidence explicit \
  --quote "她那一头黑发齐肩" --chapter 1
```

人物建档（先复制模板并填写，再导入）：

```bash
cp assets/templates/character.json ./lin_wan.json
# 编辑 lin_wan.json：visual、outfits、consistency_token
python3 scripts/ntm.py character add ./projects/yuye \
  --from ./lin_wan.json --id lin_wan --name 林晚
python3 scripts/ntm.py character prompt ./projects/yuye --id lin_wan
```

用即梦生成三视图 → 导入 → 让用户确认：

```bash
python3 scripts/ntm.py character ref ./projects/yuye --id lin_wan --kind sheet --file ./lin-sheet.png
python3 scripts/ntm.py character approve ./projects/yuye --id lin_wan
```

章节规划与分镜：

```bash
python3 scripts/ntm.py outline set ./projects/yuye ./outline.json
python3 scripts/ntm.py storyboard new ./projects/yuye --chapter 1 --title "雨夜" --pages 12
# 编辑 state/storyboard/chapter-001.json（格式见 references/storyboard.md）
python3 scripts/ntm.py validate ./projects/yuye
```

逐页生产：

```bash
python3 scripts/ntm.py prompt page ./projects/yuye --chapter 1 --page 1
# 按 art/prompts/chapter-001/page-001.md 逐格用即梦生成
python3 scripts/ntm.py art import ./projects/yuye --chapter 1 --page 1 --panel p01 ./p01.png
# 跨页：先生成一张 2:1 宽图，再导入
python3 scripts/ntm.py art import-spread ./projects/yuye --chapter 1 --group sp-001 ./spread.png
python3 scripts/ntm.py render ./projects/yuye --chapter 1 --page 1
python3 scripts/ntm.py qc ./projects/yuye --chapter 1
python3 scripts/ntm.py qc ./projects/yuye --approve --chapter 1 --page 1 --notes "人工复核通过"
python3 scripts/ntm.py progress ./projects/yuye --note "第1页完成"
```

成书：

```bash
python3 scripts/ntm.py export ./projects/yuye --format both --contact
```

## 4. 三条生图路径

### A. 豆包工作 + 即梦插件（首选）

`prompt page` 生成每格提示词、负向词、参考图顺序、尺寸；智能体在即梦插件逐格生成；`art import` 落盘；`render` 排版。

### B. 火山方舟 Seedream API（批量/本地）

```bash
export ARK_API_KEY="..."
python3 scripts/ntm.py art generate ./projects/yuye --chapter 1 --page 1
```

无 key 时 `--dry-run` 只能检查提示词和请求，不会生成图片。

### C. 手动/其他工具

按提示词包生成，`art import` 导入，共用同一排版/质检/PDF。

**中文永远在排版层绘制**。生图提示词要求“无文字、无对白框、无水印”；不要在图片模型里赌中文。

## 5. 质量门

- 小说必须分批读完；`explicit` 事实必须有可回查引句。
- 主要人物必须有已确认设定图、固定 token、服装状态。
- 分镜必须有镜头/构图/动作/表情/对白/光影；连续 3 页同一 layout 直接 FAIL。
- 每页画格齐全、文字不溢出、气泡不重叠、对白数匹配。
- 占位图、缺图、未确认人物、未读完全书：QC FAIL。
- 自动 QC PASS ≠ 人工通过；脸、手、光影、剧情必须人/多模态复核后才能 `--approve`。

## 6. 测试

```bash
python3 -m unittest discover -s tests -v
```

覆盖：短篇成书、14 人群像长篇、战斗多镜头、心理长文溢出返修、三套换装、断点续作、DOCX/EPUB、提示词长度/参考图上限。实际结果见 `TEST_REPORT.md`。

## 7. 已知限制

- 没有真实图片 API/key 时，仓库不包含 AI 生成的漫画成品；演示图是合成色块，仅验证版式与文字。
- 即梦插件不能由本地脚本直接调用；需要智能体在豆包中调用。`art generate` 只对接火山方舟 API。
- 本地 PDF 输入依赖可选库；没有时明确报错，不静默丢字。
- 自动 QC 不能判断“脸像不像”“手是否畸形”“剧情是否好看”；必须人工复核。
- 屏幕 PDF 为 A5 RGB，不含 3mm 出血/CMYK；传统印刷需按 `references/export.md` 另行处理。
- 不内置字体（授权与体积原因）；运行环境需有 CJK 字体。

## 8. 许可

代码 MIT（见 `LICENSE`）。字体、图片模型、原作小说、生成图的版权由使用者负责；商用前做版权与平台合规审查。

`LICENSE` 只覆盖本仓库的代码与文档，**不授予**任何小说、字体、角色设计、生成图或第三方模型的权利。想清楚这一点再商用：

- 你的原作小说：你是作者才用得上，否则需要授权
- 字体：仓库不附带，请确认运行环境的字体许可
- 生图模型：即梦/Seedream 的商业条款与生成图归属按平台协议
- 生成图：涉及真实人物或已有 IP 时，风险在你这边
