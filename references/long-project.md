# 长篇项目管理与断点续作

一本 200 页的漫画，不能靠模型记住 200 页。项目文件是唯一真相；对话只是工作台。

## 1. 目录

```text
my-manga/
├── project.json          # 机器可读元数据/规格/计数
├── project.md            # 人读总览（生成）
├── characters.md         # 人物总表（生成）
├── worldbuilding.md      # 世界观/地理/道具/力量/伏笔（手写）
├── timeline.md           # 时间线（手写）
├── style-guide.md        # 画风/色彩/字体（生成+确认）
├── outline.md            # 章节规划（生成）
├── storyboard.md         # 分镜索引（生成）
├── progress.md           # 进度/下一步（生成）
├── novel/
│   ├── source.txt
│   ├── manifest.json
│   └── chapters/chapter-001.txt ...
├── state/
│   ├── reading.json
│   ├── canon.jsonl
│   ├── characters.json
│   ├── locations.json
│   ├── outline.json
│   ├── style.json
│   ├── storyboard/chapter-001.json ...
│   ├── qc.json
│   └── renders.json
├── art/
│   ├── characters/<id>/...
│   ├── panels/ch001-p001-p01.png ...
│   ├── prompts/chapter-001/page-001.md
│   └── cover.png
├── pages/chapter-001/page-001.png ...
├── exports/
└── qc/report.md
```

## 2. 三类文件

- **事实层**：`canon.jsonl`、`characters.json`、`outline.json`、`storyboard/*.json`。机器读写，变更要谨慎。
- **人读层**：`*.md`。由脚本生成或人工维护；生成文件带“请勿手改”标记。
- **产物层**：`art/`、`pages/`、`exports/`。可重建，但要保留原图与提示词，便于返修。

不要把关键设定只写在聊天里。不要只改 `characters.md` 而不改 JSON；排版与提示词读的是 JSON。

## 3. 每页完成后的更新

```bash
python3 scripts/ntm.py progress <项目> --note "第12页：雨夜对峙，林晚湿发，校服外雨衣"
```

`progress` 自动扫描：

- 当前章节/页码。
- 已 render 页数 / 计划页数。
- 已完成 QC 页数。
- 缺图、占位、未确认人物。
- 下一动作。

同时更新 `project.json` 的 `production` 与 `updated_at`。

## 4. 断点续作协议

新对话第一轮：

1. 读 `project.md`、`progress.md`、`style-guide.md`。
2. 读 `state/outline.json` 的当前章、`state/storyboard/chapter-XXX.json` 的当前页。
3. 读 `state/characters.json` 中本页出场人物与 outfit。
4. 运行 `ntm resume`。
5. 只补当前页缺的东西，不重做已完成页。

`resume` 输出应包含：

```text
项目：雨夜
规格：A5 / 300dpi / 全彩 / LTR
进度：第1章 第3/12页，已渲染2页，QC通过2页
当前场景：旧宅客厅，夜
出场：林晚（校服，湿发）、林母（围裙）
下一动作：生成 ch001-p003-p01；参考图...
未解决问题：p002 左手多指，已重生成待复检
```

若 `resume` 信息与实际文件冲突，以文件为准，并在 `progress.md` 修正。

## 5. 分批策略

### 小说阅读

- 每块 8k–12k 汉字，章节边界优先。
- 每块读完写摘要/证据，再读下一块。
- 不要一次把整本塞进上下文；即使模型支持 256K，也会在中段丢细节。

### 分镜

- 一次规划 1 章（10–30 页），不要一次写 200 页。
- 每章先写 `outline`，再写逐页 JSON。
- 章末做连续性检查，再进入下一章。

### 生图

- 一次一页，最多一次一批 4 页；每页生成后立即质检。
- 不要连续生成 20 页再统一看；错误会复制 20 次。
- 每章结束做一次章末复核。

## 6. 并发与锁

- 同一项目不要两个智能体同时写 `state/`。
- 批量生成时按页串行；图片 API 可并发 2–4，但落盘与 `renders.json` 要串行。
- 修改 `characters.json`/`style.json` 后，已画页面可能需返工；在 `progress.md` 记录影响范围。

## 7. 版本与备份

- 每完成一章，复制 `state/` 与 `*.md` 到 `backups/chapter-XXX/`（不要复制大图）。
- 角色设定改版：`characters.json` 增加 `version`，旧图保留在 `art/characters/<id>/v1/`。
- 导出 PDF 带日期/版本：`<slug>-A5-v01-20261202.pdf`。
- 不要覆盖唯一一份成品；保留上一版。

## 8. 项目健康检查

```bash
python3 scripts/ntm.py validate <项目>
python3 scripts/ntm.py qc <项目>
python3 scripts/ntm.py status <项目>
```

红灯处理：

| 症状 | 原因 | 处理 |
|---|---|---|
| 章节数突然变少 | 编码/解析失败 | 检查 manifest，重新 ingest |
| 人物重复 | 别名未合并 | 合并 ID，更新分镜引用 |
| 页数对不上 | 分镜缺页/重复 | 检查 page 序号与 outline |
| 图片找不到 | 路径/章节号错 | `art import` 重新落盘 |
| 气泡溢出 | 文案太长/格子太小 | 拆句或改 layout |
| 风格漂移 | 模型/参考图变了 | 固定后端，重做 style board |

## 9. 交接给别人

交付时附：

- `README.md`（项目说明）。
- `progress.md`（做到哪、下一步）。
- `style-guide.md`（画风/色彩/字体）。
- `characters.md`（人物/服装）。
- `qc/report.md`（已知问题）。
- `exports/`（最新 PDF/PNG）。

不要只发一个“最新版”图片文件夹；没有状态文件，下一个人无法接手。
