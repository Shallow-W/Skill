---
name: weekly-report-docx
description: Generate formal, grounded Chinese lab or engineering weekly report Word documents (.docx) from Codex/ZCode session logs, git commits, and user notes. Clones exact OOXML paragraph styles from historical weekly report templates, enforces formal non-abstract writing and project redlines, targets 1 page by default, and requires visual inspection of rendered pages. Use when the user asks to write or refine a weekly report (写周报, 生成周报, 本周周报, 周报精简, weekly report docx).
license: MIT
triggers:
  - 写周报
  - 生成周报
  - 本周周报
  - 写一份周报
  - 精简周报
  - weekly report
  - weekly-report-docx
tags:
  - weekly-report
  - docx
  - lab-report
  - codex-session
  - office
---

# Weekly Report DOCX Generator

Turn a week's real engineering or research work (Codex sessions, ZCode sessions, git commits, local notes) into a formal, template-matched Chinese weekly report `.docx`.

## Workflow

### 1. Load Local Config & Locate Template

1. Check if `~/.config/weekly-report-docx/config.json` exists. If present, read:
   - `report_dir`: target folder containing historical weekly reports (e.g. `~/Desktop/Lab/WeeklyReports/2026`)
   - `filename_pattern`: naming convention (default `{name}-{YYYY}-{M}-{D}.docx`, using unpadded month/day if historical reports do)
   - `title_pattern`: document title line (default `周报 · {YYYY}/{M}/{D}`)
   - `target_pages`: default `1` (use `2` only when multiple projects or figures require it)
   - `redlines`: project-specific terminology or compliance constraints
2. Inspect `report_dir` and pick the latest historical `.docx` as the style template. Read its paragraphs to verify:
   - Exact date/naming conventions and continuity from last week's `二、下周计划`
   - Tone, paragraph density, and vocabulary level

### 2. Gather Grounded Evidence (Never Fabricate)

Collect facts strictly from primary sources before drafting:

- **Codex threads (`codex://threads/<uuid>`)**: Run the bundled extractor to pull user prompts and completed task summaries after the previous report's timestamp:
  ```bash
  python3 scripts/extract_session_work.py --codex-id <uuid> --since "<YYYY-MM-DDTHH:MM:SS>"
  ```
- **ZCode sessions (`sess_<uuid>`)**: Extract user requirements or session work from ZCode's local SQLite DB / rollout logs:
  ```bash
  python3 scripts/extract_session_work.py --zcode-id <sess_uuid>
  # Add --user-only when extracting report formatting requirements from a prior session
  ```
- **Git history**: Cross-check with `git log --since="<last-report-time>"` in the relevant project repository to verify actual changes and dates.
- **Boundary discipline**: Never inspect directories explicitly marked off-limits/confidential, and never invent work outside the reporting window.

### 3. Draft Report Following Writing Rules

Read [references/writing-and-layout-rules.md](references/writing-and-layout-rules.md) for the full checklist. Core rules:

- **Concrete work, not abstract fluff**: State *what* business logic, technical mechanism, experiment, or bug root cause was actually addressed — never write vague summaries like "完成多项优化与联调".
- **Formal written Chinese, coherent paragraphs**:
  - Use continuous prose paragraphs (first-line indented); **no bullet lists** in body sections.
  - Omit informal/process metrics: never write raw unit-test counts ("后端 303 项测试全部通过"), raw file counts ("共 190 个文件"), or git branch/PR chores ("拆成四个分支提交并合入主干", "合并 PR #12").
- **Default 1-page budget**: Aim for **~650–760 Chinese characters** total (2–3 sub-sections of ~160–210 chars each + 2 concise single-line next-week plan items) so the entire report lands cleanly on 1 page with balanced margins. Expand to 2 pages only if the user asks for more detail or includes multiple projects/figures.
- **Apply Redlines**: Enforce all project redlines from local config or prior sessions (for example, Xinchuang/compliance projects must avoid commercial database vendor names and raw SQL table/trigger identifiers, using functional terms instead).

### 4. Build the `.docx` from the Template

Write a JSON specification and run `scripts/build_weekly_report.py` with a Python environment that has `python-docx` and `lxml`:

```bash
python3 scripts/build_weekly_report.py \
  --template "/path/to/latest-weekly-report.docx" \
  --spec "/path/to/report-spec.json" \
  --output "/path/to/output-YYYY-M-D.docx"
```

Expected JSON spec format:

```json
{
  "title": "周报 · 2026/11/23",
  "sections": [
    {
      "project": "1、项目名称（子系统）",
      "items": [
        {
          "heading": "1. 子项标题",
          "body": "连贯正式的段落正文……"
        }
      ]
    }
  ],
  "next_week_plan": [
    "（一）第一条下周计划（尽量控制在单行内，避免末行孤字）",
    "（二）第二条下周计划"
  ]
}
```

The script automatically:
- Clones exact OOXML `<w:pPr>` prototypes (`title`, `h1`, `h2`, `h3` with `<w:keepNext/>`, `body` with `firstLine=420` & `<w:keepLines/>`, `plan_item`) and `<w:sectPr>` from the template
- Strips stale unreferenced `word/media/*` assets inherited from previous reports
- Reopens the output with `python-docx` to verify structure and report character count

### 5. Render & Visually Verify Every Page

Always render the generated `.docx` to PNG and inspect every page visually before delivery:

- Prefer bundled LibreOffice Kit (`render --input <file.docx> --output-dir <tmp>/render --pages "1"`), or fallback to `soffice --headless --convert-to pdf` + `pdftoppm -png -r 150`.
- Verify:
  1. Page count matches `target_pages` (default 1 page; never let 2 lines spill onto page 2).
  2. Zero missing fonts, clipping, or broken indentation.
  3. Zero orphan headings at the bottom of a page and zero single-character widow lines (especially on `（一）`/`（二）` plan lines).
- If any layout flaw appears, tighten wording, regenerate, and re-verify. Remove temporary preview directories afterward.

### 6. Deliver

Present the final `.docx` file and give a concise summary of the sections covered and visual check outcome.
