# 安装与使用

## A. 安装到豆包工作伙伴（推荐路径）

1. 确认你的工作伙伴后台有 **Skill 管理 / 本地上传** 入口（不同企业版本入口可能不同）。
2. 上传 `novel-to-manga.zip`。不要解压后只传 `SKILL.md`：
   - 复杂 Skill 必须用 ZIP，才能携带 `scripts/`、`references/`、`assets/`。
   - ZIP 内保留一个顶层目录 `novel-to-manga/`（官方示例也是这种结构）。
3. 等待校验。必须满足：
   - 包内有一个 `SKILL.md`；
   - frontmatter 有 `name` 与 `description`；
   - `name` 为 `novel-to-manga`（小写、连字符）；
   - 总大小 ≤10MB，文件数 ≤200；
   - 不含 `..` 路径。
4. 在智能体里启用 Skill，并确认它可以用到 Bash/Read/Write 或至少 Read/Write。
5. 新对话里先让智能体运行：

```bash
python3 scripts/ntm.py doctor
```

如果平台没有 Bash，`doctor` 无法运行：智能体应明确说明，并进入“制作包 + 即梦逐格出图”模式。

### 豆包里的推荐用法

```text
请用 novel-to-manga 把这份小说改编成 A5 全彩漫画。
先读全文、建立人物档案和第1章分镜，第1页和人物设定给我确认后再继续。
```

智能体应：

1. 读 `SKILL.md` 和 `references/` 对应阶段；
2. 建立项目目录；
3. 导入/分段读小说；
4. 用即梦插件生成人物设定与画格；
5. 用 `ntm render/export` 排版成书（若 Bash 可用）；
6. 每页 QC，不把占位图当成品。

## B. 本地安装（完整功能）

### 1. Python

```bash
python3 --version    # 需要 >= 3.9
python3 -m pip install -r requirements-optional.txt
```

`Pillow` 必需；`pypdf` 仅用于 PDF 输入。也可以安装 poppler：

```bash
# Debian/Ubuntu
sudo apt install poppler-utils fonts-noto-cjk
```

### 2. 字体

脚本会自动查找：

- `/system/fonts/NotoSansCJK-Regular.ttc`（Android）
- `/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc`
- `/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc`
- Windows `msyh.ttc`、macOS `PingFang.ttc`

也可指定：

```bash
export NTM_FONT="/path/to/NotoSansCJK-Regular.ttc"
# 或在项目 project.json 里加 "font": "/path/to/font.ttc"
```

字体必须支持简体中文；不要用只含拉丁字形的字体，否则会出现方框/缺字。

### 3. 自检

```bash
python3 scripts/ntm.py doctor
```

应看到：

```text
Python: 3.12 (OK)
CJK font: Noto Sans CJK SC ... glyph render: OK
PDF input: OK (pypdf=True / pdftotext=True)   # 可选
Image generation tested: NO
```

`Image generation tested: NO` 是正常的：doctor 不会调用图片模型。

### 4. 运行测试

```bash
python3 -m unittest discover -s tests -v
```

测试会在临时目录创建项目，不会改动 Skill 包。通过后可用示例：

```bash
cd examples/demo-short
python3 ../../scripts/ntm.py resume .
```

（演示项目内的画面是合成色块，仅用于验证版式，不是 AI 成图。）

## C. 外部图片 API（可选）

仅支持火山方舟 Seedream 兼容接口：

```bash
export ARK_API_KEY="your-key"
export ARK_BASE_URL="https://ark.cn-beijing.volces.com/api/v3"   # 可选
export NTM_IMAGE_MODEL="doubao-seedream-4-0-250828"             # 按控制台实际模型 ID 改
```

先 dry-run：

```bash
python3 scripts/ntm.py art generate ./projects/demo --chapter 1 --page 1 --dry-run
```

确认提示词/参考图/尺寸后再实际调用。无 key 时命令会报错并退出，不会生成假图。

## D. 常见问题

### 上传报 “name contains invalid characters”

`SKILL.md` 的 `name` 必须是 `novel-to-manga`，不能有中文、大写、下划线、空格。

### 上传只识别到一个 Skill / 没有脚本

把整个 `novel-to-manga/` 目录打成 ZIP，保留 `scripts/`、`references/`、`assets/`；不要只传 `SKILL.md`。单文件 `.skill` 只适合纯提示词技能。

### 中文显示成方框

运行 `doctor` 看 `CJK font`；安装 Noto Sans CJK / 思源黑体，或设置 `NTM_FONT`。不要用图片模型生成中文来“绕过”。

### PDF 导入报错

```bash
python3 -m pip install pypdf
# 或
sudo apt install poppler-utils
```

都不可用时，用豆包/Office 把 PDF 转成 TXT/DOCX，再 `ingest`。

### 渲染时报 “没有可用的 CJK 字体”

同上。`render` 不会输出带方框的“成品”。

### QC 一直 FAIL

按顺序看 `qc/report.md`：

1. 是否还有页面没 render；
2. 是否用了 `--placeholder`；
3. 是否有人物未 `approve`；
4. 是否有画格缺图；
5. 是否有文字溢出/气泡数量不匹配；
6. 是否小说还没读完。

### 即梦生成的中文乱码

不要把中文写进生图提示词要求模型生成。画面必须无文字，中文由 `render` 排版层写入。提示词包已包含“无文字、无对白框”。

### 人物每页都不一样

按 `references/character-consistency.md` 做：

- 先确认三视图/脸部特写；
- 固定 `consistency_token`；
- 每格最多 2 个主要人物；
- 参考图 ≤5 张，按人物 sheet → 服装 → 场景排序；
- 逐页 QC，漂移就重生成该格，不要整章重来。

## E. 打包检查

```bash
python3 - <<'PY'
import zipfile
z=zipfile.ZipFile('novel-to-manga.zip')
print('files', len(z.namelist()))
print('has SKILL.md', any(n.endswith('/SKILL.md') or n=='SKILL.md' for n in z.namelist()))
print('size MB', round(sum(i.file_size for i in z.infolist())/1024/1024,2))
PY
```

上传前删除 `__pycache__`、测试临时目录；不要把 API key 写进项目或 ZIP。
