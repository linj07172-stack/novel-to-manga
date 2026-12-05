# 架构说明

## 1. 分层

```text
用户/智能体
   │
   ├─ SKILL.md              决策与流程（≤500 行）
   ├─ references/           领域知识，按阶段读取
   ├─ scripts/ntm/          确定性执行：读取、校验、排版、导出
   └─ 项目目录               唯一真相：state/ + art/ + pages/
```

设计原则：

- **模型负责判断，脚本负责确定性工作。** 剧情理解、分镜创意、人物设定由模型做；分页、字宽、气泡碰撞、PDF 尺寸由脚本做。
- **状态外置。** 任何跨对话信息都写入项目文件，不依赖上下文记忆。
- **硬门禁。** 结构错误、缺图、占位图、未确认人物、对白溢出一律 FAIL。
- **可替换生图后端。** 即梦插件（人在回路）、火山方舟 API、手动导入共用同一提示词包与排版层。

## 2. 模块

| 模块 | 职责 |
|---|---|
| `project.py` | 项目创建、目录、规格、保存 |
| `ingest.py` | TXT/MD/DOCX/EPUB/HTML/PDF 提取；章节切分；阅读块 |
| `canon.py` | 证据账本；引句回查；inferred/unknown 分离 |
| `characters.py` | 人物档案、token、服装状态、参考图、确认门 |
| `outline.py` | 章节规划 |
| `storyboard.py` | 分镜 JSON、版式校验、重复版式/服装/说话人检查 |
| `layouts.py` | 14 种版式骨架与镜头中文名 |
| `prompts.py` | 逐格提示词、负向词、参考图选择（≤5/10MB）、尺寸 |
| `lettering.py` | 中文断行、避头尾、气泡拟合/碰撞、尾巴、拟声词 |
| `render.py` | A5 300dpi 合成、画格裁切、边框、页码 |
| `qc.py` | 自动质检 + 人工确认 |
| `export.py` | PDF（A5）、PNG 分章、联系表、导出报告 |
| `progress.py` | 进度计算、resume 交接 |
| `docs.py` | 由 state 生成人读 Markdown |
| `imagegen.py` | 可选 Ark API + 手动导入；无 key 必须失败 |
| `doctor.py` | 环境/字体/依赖/能力自检 |

## 3. 数据流

```text
novel/source.txt
  └─ split_chapters → novel/chapters/*.txt
       └─ state/reading.json → read-next/read-mark
            └─ canon.jsonl（explicit/inferred/unknown）
                 └─ characters.json + outline.json
                      └─ storyboard/chapter-*.json
                           ├─ prompts/*.md/json → 即梦/API → art/panels/*.png
                           └─ render → pages/*.png
                                └─ qc → qc/report.md
                                     └─ export → exports/*.pdf
```

## 4. 版式坐标

`panels[].rect = [x, y, w, h]`，相对版心归一化，原点左上。默认 A5 300dpi 画布 1748×2480，版心边距 120px；gutter 已包含在版式坐标的间隙中。`layout` 只提供默认骨架，`rect` 可覆盖。

## 5. 生图与排版解耦

- 生图只产出**无文字画格**，避免中文乱码。
- 排版层读分镜的对白/旁白/音效，按阅读顺序绘制气泡。
- 人物一致性由 `consistency_token` + 参考图 + 服装状态 + 逐页 QC 共同保证。

## 6. 已知技术债

- PDF 输入依赖外部库（pypdf / pdftotext），没有纯 Python 的 CID 中文字体解析。
- 屏幕 PDF 未做 3mm 出血/CMYK/PDF-X。
- 自动 QC 没有视觉语义判断；人脸/手指/剧情仍需人工或多模态复核。
- 即梦插件没有公开的脚本 API，Skill 不能替智能体“点插件”。
- 版式目前是矩形分格；斜切/破格可通过 `border:false`、`bleed`、`inset` 近似，尚未实现任意多边形裁切。
