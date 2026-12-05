---
name: novel-to-manga
description: "把用户上传的小说改编为 A5 竖版、全彩、中文对白、左→右阅读的商业漫画书，完成小说解析、人物视觉建档、剧情拆分、分镜、逐页生图、专业排版、质检、PDF 成书与长篇续作。触发场景：(1) 上传小说/章节，要求改编成漫画或漫画书；(2) 已有漫画项目，要继续画下一页/下一章；(3) 需要人物设定图、分镜脚本、漫画页排版或 PDF 导出。MUST 用项目文件维护跨对话连续性，逐页生成，不得把整章压成一张图，不得把推测写成原著事实。"
allowed-tools: Bash, Read, Write
---

# Novel to Manga

把一个小说文件做成**能排进书店书架的全彩漫画书**，而不是小说配图、PPT 或图片合集。

默认成品：A5 竖版（148×210mm）、300dpi、全彩、简体中文对白、从左向右阅读、日式商业漫画镜头语言 + 现代彩色漫画上色。用户可改画幅、画风、阅读方向。

## 0. 三条不可违反的底线

1. **先有项目，再画图。** 所有剧情、人物、分镜、进度必须落到项目文件；不得依赖上下文记忆。
2. **先确认、后量产。** 画风、人物设定、第 1 页必须经用户确认，才能批量生成后续页面。
3. **没验过，不算完成。** 只有文件真实存在、`ntm validate` 通过、`ntm qc` 无 FAIL，才能说“这一页完成”。不得声称完成了未实际执行的图片生成。

## 1. 开工自检（每次新对话都做）

1. 读 `references/platform-doubao.md`，确认本次运行环境。
2. 找到或创建项目目录，读 `project.md`、`progress.md`、`style-guide.md`。
3. 运行：
   ```bash
   python3 scripts/ntm.py doctor <项目目录>
   python3 scripts/ntm.py resume <项目目录>
   ```
4. 按 `resume` 输出的“下一动作”继续；不要从头重做。
5. 如果 `doctor` 显示无 Python / 无 Bash：进入**交付制作包模式**（见 §8），明确告诉用户哪些步骤未执行。

`<SKILL_DIR>` 指本 Skill 解压后的目录。下文命令中的 `scripts/ntm.py` 都相对它。

## 2. 按阶段读取参考文件

只读当前阶段需要的文件，避免把上下文塞满。

| 阶段 | 必读 |
|---|---|
| 平台、能力、限制 | `references/platform-doubao.md` |
| 小说解析、世界观、伏笔 | `references/novel-analysis.md` |
| 人物档案、一致性、换装 | `references/character-consistency.md` |
| 章节规划、分镜、镜头、版式 | `references/storyboard.md` |
| 画风、色彩、光影、生图提示词 | `references/art-direction.md` |
| 中文对白、气泡、拟声词、排版 | `references/lettering-layout.md` |
| 逐页质检、返修 | `references/production-qc.md` |
| 百页级项目管理、断点续作 | `references/long-project.md` |
| PDF / PNG / 印刷导出 | `references/export.md` |

## 3. 建立项目

用户上传小说后，先确认：书名、作者、画风偏好、阅读方向、是否保留原名。未知项用默认值并说明。

```bash
python3 scripts/ntm.py init ./projects/<slug> \
  --title "书名" --author "作者" \
  --style "日式商业漫画线条 + 现代全彩赛璐璐上色" \
  --direction ltr
```

然后把小说转成可追踪的章节：

```bash
# 本地文件（TXT/MD/DOCX/EPUB；PDF 需 pypdf 或 pdftotext）
python3 scripts/ntm.py ingest ./projects/<slug> /path/to/novel.docx

# 平台已把附件解析成文本时：先写入 novel/source.txt，再导入
python3 scripts/ntm.py ingest ./projects/<slug> ./projects/<slug>/novel/source.txt
```

导入后必须检查 `novel/manifest.json`：章节数、总字数、是否截断。**不得只读开头就宣称理解全文。**

## 4. 读完小说：分批阅读 + 证据账本

长篇小说按 `state/reading.json` 的分块顺序读，每读完一块就标记：

```bash
python3 scripts/ntm.py read-next <项目> --count 1
python3 scripts/ntm.py read-mark <项目> chunk-0001
```

每提取一条关键事实，写入证据账本。`explicit` 必须带原文引句，脚本会核对引句确实存在：

```bash
python3 scripts/ntm.py canon add <项目> \
  --type character --subject lin --field hair \
  --value "黑发，齐肩" --evidence explicit \
  --quote "她那一头黑发齐肩，被雨打湿" --chapter 1
```

三种证据等级必须分开：

- `explicit`：原著明写，必须可回查引句。
- `inferred`：根据上下文推断，必须写 `--note` 说明推理依据。
- `unknown`：原著未确定，禁止在画面里擅自补成“事实”。

完成标准：`worldbuilding.md`、`characters.md`、`timeline.md` 等档案覆盖所有章节；`canon check` 无未验证的 explicit 条目；`reading.complete = true`。详细方法见 `references/novel-analysis.md`。

## 5. 人物建档与视觉确认

先做主要人物（至少所有有名字、有台词、影响剧情的人物）的视觉档案，再做分镜量产。

```bash
python3 scripts/ntm.py character add <项目> --from assets/templates/character.json
python3 scripts/ntm.py character check <项目>
python3 scripts/ntm.py prompt character <项目> --id lin > art/prompts/character-lin.md
```

每个人物必须有：正面/侧面/背面设定图、发型发色、眼睛、脸型、身材、服装状态、配饰、年龄感、常见表情、特殊特征、稳定色彩。设定图用即梦或外部后端生成后，**让用户确认**，再导入：

```bash
python3 scripts/ntm.py character ref <项目> --id lin --kind sheet --file ./lin-sheet.png
python3 scripts/ntm.py character approve <项目> --id lin
```

同一个人物跨页必须使用已确认参考图 + 固定角色 token。换装必须登记 `outfit` 的适用章节和剧情原因。完整规则见 `references/character-consistency.md`。

## 6. 章节规划与分镜（画图前必须完成）

1. 按 `references/storyboard.md` 的节奏表把小说划成漫画章节，写入 `state/outline.json`。
2. 估算页数：不要为省生成次数压缩剧情。重要对白、人物互动、战斗过程、情绪转折必须保留。
3. 每章写 `state/storyboard/chapter-XXX.json`，逐页定义：场景、画格、构图、镜头、动作、表情、对白、旁白、音效、色彩、光影、衔接。
4. 校验：
   ```bash
   python3 scripts/ntm.py validate <项目>
   python3 scripts/ntm.py storyboard index <项目>
   ```

硬规则：

- 禁止整章一张图；禁止每页同一套四格/六格。
- 连续 3 页不得重复同一 layout。
- 每页必须有明确阅读顺序；对话气泡按说话顺序编号。
- 跨页大图用连续两页 `spread` + `spread_side: left/right`，共享同一张宽图；`prompt page` 会给出 2:1 宽图提示，生成后用 `art import-spread --group <组>` 导入。
- 第 1 页和人物设定先给用户确认，确认后再继续。

## 7. 生图与排版：三条路径，不许假装

### 路径 A：豆包工作 + 即梦官方插件（首选）

1. 生成提示词包：
   ```bash
   python3 scripts/ntm.py prompt page <项目> --chapter 1 --page 1
   ```
2. 按 `art/prompts/chapter-001/page-001.md` 逐格调用即梦：Seedream 4.0，2K 或 4K，无文字/无水印，带参考图。
3. 把生成图保存并导入：
   ```bash
   python3 scripts/ntm.py art import <项目> --chapter 1 --page 1 --panel p01 ./p01.png
   ```
4. 全部画格齐了再排版：
   ```bash
   python3 scripts/ntm.py render <项目> --chapter 1 --page 1
   ```

即梦限制（详见 `references/platform-doubao.md`）：提示词建议 ≤300 汉字；参考图最多 5 张、合计 ≤10MB；尺寸 1K/2K/4K，宽高 1024–4096；生成图 URL 约 1 个月有效，必须立刻落盘。

### 路径 B：火山方舟 Seedream API（批量）

```bash
export ARK_API_KEY="..."
python3 scripts/ntm.py art generate <项目> --chapter 1 --page 1 --backend ark
```

没有 key 时只能 `--dry-run` 检查请求，**不得说已生成**。

### 路径 C：手动 / 其他生图工具

按提示词包生成，`art import` 导入即可。所有路径共用同一套排版、质检、PDF。

### 中文文字必须后置排版

生成阶段要求画面**无文字、无对白框、无旁白框**，并为气泡留负空间。中文由 `render` 用本机 CJK 字体绘制。禁止把中文交给图片模型“顺便生成”。字体缺失时先运行 `doctor` 安装/指定 `--font`，不得输出方框乱码。

## 8. 逐页生产循环（默认一次一页）

对每一页严格循环：

1. `prompt page` → 检查角色、服装、场景、镜头是否与分镜一致。
2. 生成画格 → `art import`。
3. `render` → 得到 A5 300dpi PNG。
4. `qc` → 自动检查结构/缺图/占位/文字溢出/气泡数量；再由人检查脸、手、光影、剧情。
5. 有 FAIL 先修：重生成该格 / 改分镜 / 改气泡，不得带病进入下一页。
6. 人工复核通过后记录：
   ```bash
   python3 scripts/ntm.py qc <项目> --approve --chapter 1 --page 1 --notes "已对照设定图复核"
   ```
7. `progress` 更新进度。

```bash
python3 scripts/ntm.py render <项目> --chapter 1 --page 1
python3 scripts/ntm.py qc <项目> --chapter 1
python3 scripts/ntm.py progress <项目> --note "第1页通过"
```

占位渲染只用于验证版式：

```bash
python3 scripts/ntm.py render <项目> --chapter 1 --page 1 --placeholder
```

占位页带 `PLACEHOLDER` 标记，`qc` 会判 FAIL；**绝不能把占位页当成品交付**。

## 9. 成书与交付

```bash
python3 scripts/ntm.py export <项目> --format pdf
python3 scripts/ntm.py export <项目> --format png
```

必须交付：

- 按阅读顺序的 A5 页面 PNG（300dpi）。
- `exports/<slug>-A5.pdf`，页面尺寸正确、不把多页压成一张。
- `characters.md`、`storyboard.md`、`progress.md`、`style-guide.md`、`qc/report.md`。
- 已完成的章节清单与未完事项。

## 10. 无代码环境 / 只有对话能力时

如果平台不提供 Bash/Read/Write，或 Python 无法运行：

1. 仍然建立完整的**制作包**：项目档案、人物卡、逐页分镜 JSON/Markdown、逐格生图提示词、气泡文案与阅读顺序。
2. 用即梦插件逐格出图，但明确告知用户“尚未完成自动排版与 PDF”。
3. 把制作包和 `README.md` 交给用户在本地运行 `ntm render/export`。
4. 不得输出“漫画已生成”“PDF 已完成”等未经验证的话。

## 11. 命令速查

```text
init                 初始化项目与模板
ingest               导入 TXT/MD/DOCX/EPUB/PDF（PDF 需可选依赖）
read-next/read-mark  分批阅读与进度
canon add/check      证据账本（防把推测当原著）
character add/check/ref/approve/list
outline set          写章节规划
validate             项目、分镜、引用、连续性校验
prompt character/page 生成即梦/API 提示词包
art import/generate  导入或调用外部生图
render               合成 A5 页面（画格 + 中文气泡）
qc                   逐页质检报告
export               PDF / PNG / 章节包
progress/resume      进度与断点续作
doctor               环境与能力自检
```

## 12. 交付前最后一道门

- [ ] 小说全文已读，`reading.complete=true`。
- [ ] 所有 explicit 事实有可回查引句。
- [ ] 主要人物参考图已确认，服装状态完整。
- [ ] 每页分镜完整，无连续 3 页同版式。
- [ ] 每张画格无文字，中文由排版层写入。
- [ ] 每页 `qc` 无 FAIL；占位页为 0。
- [ ] PDF 页数、尺寸、顺序正确。
- [ ] `progress.md` 写明已完成与下一步。
