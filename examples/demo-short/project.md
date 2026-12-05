# 雨夜（演示） — 漫画项目

> 本文件由 `ntm docs` 生成；机器状态在 `project.json`。

## 基本信息

- 原作：Novel to Manga Demo
- 规格：A5 / 300dpi / 全彩 / 从左向右
- 画布：1748×2480 px
- 画风：日式商业漫画线条 + 现代全彩赛璐璐上色
- 生图后端：native_jimeng / Seedream 4.0
- 创建：2026-12-02T18:18:27+08:00
- 更新：2026-12-02T18:28:50+08:00

## 当前状态

| 项目 | 状态 |
|---|---|
| 小说导入 | 2 章 / 254 字 |
| 全文阅读 | 2/2 块（完成） |
| 人物 | 1 人；主要设定确认 1/1 |
| 章节规划 | 1 章 |
| 分镜 | 2 页 |
| 已渲染 | 2 页（占位 0） |
| QC | 通过 2 / FAIL 0 |
| 下一动作 | 全书完成，校对 PDF 并交付 |

## 文件地图

- `progress.md`：先读这个。
- `characters.md` / `worldbuilding.md` / `timeline.md`：设定。
- `outline.md` / `storyboard.md`：章节与分镜索引。
- `style-guide.md`：画风/色彩/字体。
- `state/`：机器可读真相。
- `art/prompts/`：逐格提示词。
- `pages/`：排版后的 A5 页面。
- `exports/`：PDF/PNG。
- `qc/report.md`：质检结果。

## 恢复命令

```bash
python3 <SKILL_DIR>/scripts/ntm.py resume .
```
