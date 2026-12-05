# 更新日志

格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [Unreleased]

### Added

- GitHub Actions：`ci.yml` 在 Python 3.9 / 3.12 上跑完整测试；`release.yml` 打 tag 时自动构建可上传的 Skill ZIP 并发布 Release
- 社区文件：`CONTRIBUTING.md`、Issue 表单、PR 模板、`CODE_OF_CONDUCT.md`、`SECURITY.md`
- 英文说明 `README.en.md`

### Fixed

- `LICENSE` 去掉末尾自定义附注（GitHub 因此识别不出 MIT），许可范围说明移到 README
- `tests/helpers.py` 不再写死 Android 字体路径，改用 `FontManager` 自动发现，测试可以在 Linux CI / macOS / Windows 上跑

## [1.0.0] — 2026-12-02

首个公开版本。

### Added

- 十阶段流水线：读取 → 解析 → 人物建档 → 剧情拆分 → 漫画剧本 → 分镜 → 视觉设定 → 逐格生图 → 分层排版 → 质检 → 归档/PDF
- `scripts/ntm.py` CLI：`doctor`、`init`、`ingest`、`read-next`、`read-mark`、`canon`、`character`、`outline`、`storyboard`、`prompt`、`art`、`render`、`qc`、`progress`、`resume`、`status`、`docs`、`validate`、`layout`、`export`
- 证据账本（`state/canon.json`）：`explicit` 事实必须带可回查引句
- A5 300dpi 排版层：气泡自动排布、中文断行、跨页 spread
- 质检门禁：缺图、占位图、未确认人物、连续 3 页同 layout、文字溢出直接 FAIL
- 导出：PNG 页面、联系表、A5 PDF
- 六类验收场景 + 10 个测试，覆盖短篇成书、14 人群像长篇、战斗多镜头、长文溢出返修、换装、断点续作、DOCX/EPUB
- 领域参考：平台限制、小说分析、人物一致性、分镜、美术方向、排版、质检、长篇管理、导出

### Known limitations

- 仓库不含 AI 生成的漫画成品，`examples/` 里是脚本合成的版式样品
- 即梦插件只能由智能体在豆包内调用，CLI 只对接火山方舟 API
- 自动质检不判断「脸像不像」「手是否畸形」，必须人工复核
- 屏幕 PDF 为 A5 RGB，不含出血与 CMYK

[Unreleased]: https://github.com/linj07172-stack/novel-to-manga/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/linj07172-stack/novel-to-manga/releases/tag/v1.0.0
