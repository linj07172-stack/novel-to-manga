# Novel to Manga

[中文说明](README.md) · [Install](INSTALL.md) · [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)

Turn a full-length novel into a **commercial-format manga volume** — A5, full colour, Simplified-Chinese dialogue, left-to-right — with an AI-agent skill plus a deterministic production toolchain.

This is not "a novel illustration generator". The work is split into ten checkable stages:

```text
read → parse → character sheets → plot split → manga script → storyboard
→ visual design → panel generation → lettering/layout → QC → archive/PDF
```

The core idea: **characters stay consistent through assets, long stories stay coherent through project files, Chinese text lives in the layout layer, quality is enforced page by page.**

## Why the split

Image models cannot reliably draw readable Chinese, keep a cast consistent across 30 chapters, or guarantee a page is finished. So the pipeline never asks them to:

- **Text is drawn by code.** Prompts require "no text, no balloons, no watermark"; the lettering layer draws every balloon, caption and sound effect with a real CJK font.
- **Continuity is a file.** Every `explicit` fact needs a quotable sentence from the novel; the canon ledger rejects unsourced claims.
- **Quality is a gate.** Missing art, placeholder art, unapproved characters, three consecutive pages with the same layout, or overflowing text fail QC instead of shipping.
- **No faking.** The CLI reports what it cannot verify (`doctor`), and auto-QC never claims a face or a hand looks right.

## Quick start

Requirements: Python ≥3.9, Pillow, a CJK font (Noto Sans CJK / Source Han Sans). PDF input additionally needs `pypdf` or `pdftotext`.

```bash
git clone https://github.com/linj07172-stack/novel-to-manga.git
cd novel-to-manga
python3 scripts/ntm.py doctor      # tells you exactly what is missing
```

Create a project and ingest a novel:

```bash
python3 scripts/ntm.py init ./projects/demo --title "Rain" --author "Anonymous" --direction ltr
python3 scripts/ntm.py ingest ./projects/demo ./novel.docx
python3 scripts/ntm.py read-next ./projects/demo --count 1
```

Build characters, storyboards, panel prompts, pages and the final PDF:

```bash
python3 scripts/ntm.py character prompt ./projects/demo --id lin --name "Lin"
python3 scripts/ntm.py storyboard new ./projects/demo --chapter 1 --pages 12
python3 scripts/ntm.py prompt page ./projects/demo --chapter 1 --page 1
python3 scripts/ntm.py art import ./projects/demo --chapter 1 --page 1 --panel p01 ./p01.png
python3 scripts/ntm.py render ./projects/demo --chapter 1 --page 1
python3 scripts/ntm.py qc ./projects/demo --chapter 1
python3 scripts/ntm.py export ./projects/demo --format both --contact
```

Full command reference and the Chinese workflow guide live in [README.md](README.md).

## Three ways to get art

| Path | When | How |
| --- | --- | --- |
| Doubao + Jimeng plugin | Preferred on the platform | `prompt page` writes per-panel prompts; the agent generates in the plugin; `art import` stores them |
| Volcengine Ark (Seedream API) | Batch / local | `export ARK_API_KEY=...` then `art generate` |
| Any other tool | Manual | Use the generated prompt pack, import with `art import` |

All three share the same layout, QC and PDF stages.

## Quality gates

- The whole novel must be read in batches; `explicit` facts need a verifiable quote.
- Every main character needs an approved reference sheet, a fixed consistency token, and outfit states.
- Every panel needs shot, composition, action, expression, dialogue and lighting; three pages with the same layout fail.
- Full panel coverage, no overflowing text, no overlapping balloons, dialogue counts must match.
- Placeholder or missing art fails QC; auto-PASS is not human approval — faces, hands and story still need review before `--approve`.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

Ten scenarios: short-story end-to-end, 14-character long cast, multi-shot battle, long-text overflow and repair, outfit changes, resume after crash, DOCX/EPUB, prompt limits.

## Known limitations

- No AI-generated manga pages are shipped; `examples/` contains synthetic colour-block fixtures that validate layout only.
- The Jimeng plugin cannot be called from scripts; it runs inside the Doubao agent.
- Auto-QC cannot judge likeness, hands or story quality — human review is mandatory.
- Screen PDFs are A5 RGB without bleed or CMYK.

## License

Code is MIT (see `LICENSE`). The license covers this repository's code and docs only — it grants no rights to any novel, font, character design, generated page or third-party model. Fonts, image models, source novels and generated pages remain the user's responsibility, and commercial use needs its own copyright and platform review.
