# Writing, Style & OOXML Layout Rules

## 1. Content & Tone Standards

### Do
- Write in formal, concise Chinese prose suitable for a lab advisor or project lead.
- Ground every claim in verified session logs, code commits, or local documents.
- Explain concrete work: what rules were aligned, what mechanism was redesigned, what bug root cause was identified, and what was verified.
- Keep continuity with the previous week's `二、下周计划`.
- Keep each body section to a single coherent paragraph (3–5 sentences, ~160–210 Chinese characters for 1-page reports).

### Avoid
- **Abstract filler**: "完成核心模块优化与全面联调" -> instead specify *which* workflows were aligned and *what* behavior changed.
- **Informal process / vanity counts**:
  - Bad: "后端 342 项测试、前端 24 项测试全部通过，共 190 个文件，拆成四个分支合入主干"
  - Good: "在真实后端与测试库上逐项跑通正常流程与异常分支，同步清理主干中的冗余测试资料"
- **Bullet lists inside body paragraphs**: Use continuous prose paragraphs with standard two-character first-line indentation (`firstLine=420`).
- **Leaking confidential or non-compliant identifiers**:
  - Follow project redlines (e.g., Xinchuang / 信创 compliance): omit commercial database product names and raw SQL table/trigger/error-code identifiers; express them in functional terms (e.g., "现有数据库", "标签业务库", "状态变更触发器", "仓储应答接口表").
  - Do not include internal server IP addresses, credentials, or personal machine paths in the report.

## 2. Page Budget Calibration

| Target Length | Recommended Structure | Approximate Total Chars |
|---|---|---|
| **1 page (default)** | 1 project, 3 sub-items + 2 single-line plan items | **650 – 760 chars** |
| **2 pages** | 1–2 projects, 4–5 sub-items (or with embedded figures) + 2–3 plan items | **1,050 – 1,350 chars** |

Tip for `二、下周计划`: keep each `（一）`/`（二）` item under ~32 Chinese characters so it stays on one crisp line without wrapping a single widow character onto a second line.

## 3. OOXML Template Contract

Historical weekly report templates define styles via `w:pStyle` numeric IDs and explicit `<w:pPr>` attributes. Always clone `<w:pPr>` directly from the template rather than reconstructing styles from scratch:

| Semantic Role | Template `w:pStyle` | Key `<w:pPr>` Properties | Example Text |
|---|---|---|---|
| Document Title | `2` | `<w:jc w:val="center"/>` | `周报 · 2026/11/23` |
| Section Heading (H1) | `2` | Left-aligned | `一、本周工作`, `二、下周计划` |
| Project Heading (H2) | `3` | Left-aligned | `1、某项目（子系统）` |
| Sub-item Heading (H3) | `4` | `<w:keepNext/>` (prevents orphan heading) | `1. 核心业务流程对齐` |
| Body Paragraph | *(none / Normal)* | `<w:ind w:firstLine="420"/>`, `<w:keepLines/>` | 连贯正文段落…… |
| Next-Week Plan Item | `4` | Left-aligned, no first-line indent | `（一）……` |

Notes:
- Do not add author name or date-range header blocks unless the template already uses them.
- Always preserve `<w:sectPr>` (page size, margins, document grid) from the template.
- If the template previously contained images (`word/media/*`), remove unreferenced media files and relationships when generating a text-only report.

## 4. Optional Local Configuration (`~/.config/weekly-report-docx/config.json`)

Keep personal paths, author naming conventions, and project-specific redlines in a local (non-git) config file:

```json
{
  "report_dir": "/path/to/weekly-reports/2026",
  "author_prefix": "YourName",
  "filename_pattern": "{author_prefix}-{YYYY}-{M}-{D}.docx",
  "title_pattern": "周报 · {YYYY}/{M}/{D}",
  "target_pages": 1,
  "redlines": [
    "信创/对外项目周报不出现具体商业数据库产品名，统一使用“现有数据库”“测试库”等表述",
    "不使用原始数据表名、触发器名、测试条数、文件数、分支/PR过程性表述"
  ]
}
```
