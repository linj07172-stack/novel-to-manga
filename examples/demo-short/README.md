# 雨夜（演示项目）

这是 Novel to Manga 的**版式/流程演示**，不是 AI 生成的商业漫画成品。

- 画面：脚本生成的合成色块 + 人物剪影（`DEMO ART`），用于验证 A5 分镜、气泡、页码、PDF。
- 文字：真实中文排版层输出，可检查溢出/气泡/阅读顺序。
- PDF：A5 300dpi，封面 + 2 页正文。
- 人物：1 人（林晚），1 套主服装 + 雨衣状态。
- 质检：自动 QC 通过；人工复核记录为“流程测试页”，不代表画面艺术质量。

重新导出：

```bash
python3 ../../scripts/ntm.py export . --format both --contact
```

继续生产：

```bash
python3 ../../scripts/ntm.py resume .
```
