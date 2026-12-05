# 参与贡献

谢谢你来。这个项目在解决一个具体问题：**把长篇小说的连续性，拆成可检查的文件，让漫画流水线不靠记忆**。任何让这条链路更可靠、更可验证的改动都欢迎。

## 先跑起来

```bash
git clone https://github.com/linj07172-stack/novel-to-manga.git
cd novel-to-manga
python3 -m pip install "Pillow>=10.0"   # 渲染必需
python3 scripts/ntm.py doctor           # 会告诉你缺什么
```

`doctor` 报告里 `CJK font: MISSING` 时，装一个中文字体（Debian/Ubuntu：`sudo apt-get install fonts-noto-cjk`），或用 `NTM_FONT=/path/to/font.ttc` 指定。

## 改完必须自检

```bash
python3 -m unittest discover -s tests -v          # 10 个场景，约 15 秒
python3 -m unittest tests.test_scenarios.TestShortStory -v   # 单跑一个
```

CI 会在 Python 3.9 / 3.12 上跑同一套命令，所以：

- 保持 **Python 3.9 兼容**（代码里已统一 `from __future__ import annotations`，别引入 3.10+ 语法或 API）
- 不要依赖某个系统的字体路径——字体一律走 `FontManager`

## 代码地图

| 位置 | 作用 |
| --- | --- |
| `SKILL.md` | 给智能体的操作手册，改流程先改这里 |
| `scripts/ntm/` | 各阶段实现：读取、建档、分镜、提示词、排版、质检、导出 |
| `references/` | 按阶段读取的领域知识，平台限制的事实来源 |
| `assets/` | 模板与 JSON Schema |
| `tests/` | 端到端场景测试，跑真实 CLI |

## 改动原则

1. **中文永远在排版层绘制。** 提示词里出现「写对这几个汉字」就是 bug，不是模型问题。
2. **不谎报完成。** 没有 key、没出图、没人工复核，就不能写成「已生成/已通过」。
3. **门禁要有证据。** 新的 QC 规则要么可自动判定，要么明确标成需要人工复核。
4. **平台限制要落到常量。** 提示词 ≤300 字、参考图 ≤5 张这类限制在 `constants.py`，改之前先更新 `references/platform-doubao.md` 的依据。
5. **行为变了就更新文档。** `CHANGELOG.md` 必须有条目；影响验收的改动同步 `TEST_REPORT.md`。

## 不要提交

- 任何 API key、token、`.env`
- 小说原文（除非是你自己写的最小测试文本）
- `projects/`、`backups/`、生成的大图、PDF 成品
- 字体文件（授权与体积原因，见 README 的限制说明）

`.gitignore` 已覆盖这些；提交前扫一眼 `git status`。

## 提交信息

用简版的 Conventional Commits：

```text
feat: 分镜支持跨页 spread
fix: 长对白溢出时气泡宽度上限失效
docs: 补充 PDF 输入依赖说明
test: 增加三套换装场景
```

## 提 PR

1. Fork → 开分支（`feat/xxx`、`fix/xxx`）
2. 自检全绿，`CHANGELOG.md` 加条目
3. 按 PR 模板填「做了什么 / 自检」两栏
4. 一个人评审即可合并；涉及质检门禁或平台限制的改动，请在描述里附依据

小改动（错别字、文档、单测补充）直接提，不用先开 issue。
