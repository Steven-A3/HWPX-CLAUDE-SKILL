---
name: "hwpx"
description: "**HWPX Document Generator**: Create Korean government-style HWPX (한글) documents with proper formatting, tables, headers, and cover pages based on the 이노베이션아카데미 standard report template. Supports structured reports with title headers, hierarchical content (□/ㅇ/-/* markers), data tables, and appendix sections; also fills existing government forms (양식) and audits their layout against Hancom rendering. - MANDATORY TRIGGERS: HWPX, .hwpx, 한글, 한글파일, HWP, 보고서, 업무보고, 양식, 서식 채우기, 한컴, Hancom"
---

# HWPX Document Generator

## Overview

HWPX is the modern XML-based format for Hancom Office (한글). It is a ZIP archive containing XML files following the OWPML (KS X 6101) standard. This skill generates properly formatted HWPX documents that open correctly in Hancom Office.

The bundled template (`assets/template.hwpx`) is the **MS_YOON 이노베이션아카데미 standard report** — a real government-style report carrying the correct fonts (HY헤드라인M, 휴먼명조, 맑은 고딕 …), the main title bar, and the 붙임/참고 attachment bars. The canonical document shape is **one main body (본문) + one attachment (붙임)**; see `examples/sample_report.json`.

## Architecture: Template-Based Generation

This skill uses a **template-based approach** for reliable HWPX generation:

1. **header.xml** is copied verbatim from a known-good template (contains all font, style, border definitions)
2. **Section skeletons** (title bar, date line, spacer) are extracted from the template's section1.xml and section2.xml, with dynamic text injected via structural pattern matching
3. **Content paragraphs** (headings, bullets, tables, etc.) are generated dynamically and appended after the skeleton
4. **META-INF**, **version.xml**, **settings.xml** are copied from the template
5. **BinData** (logos/images) are preserved from the template

This approach ensures Hancom Office compatibility because the complex header.xml and structural section XML (secPr, colPr, title bar tables) come directly from a Hancom-saved template. If the template sections cannot be parsed, the generator falls back to fully-generated XML.

**Template customization**: Editing the template in Hancom Office (e.g., changing fonts, colors, or layout in the title bar) will propagate to all generated documents automatically.

### Byte-Preserving Editing Architecture

For reading and modifying existing HWPX files, a separate set of modules enforces **byte-level XML preservation**:

```
┌─────────────────┐     ┌──────────────────┐     ┌─────────────────┐
│  zip_handler.py │────→│  read_hwpx.py    │────→│ (analysis only) │
│  (ZIP I/O with  │     │  (etree parsing   │     │  structure info  │
│  compress_type  │     │   for analysis,   │     │  style catalog   │
│  preservation)  │     │   NO tostring())  │     │  table inventory │
└────────┬────────┘     └──────────────────┘     └─────────────────┘
         │
         │              ┌──────────────────┐     ┌─────────────────┐
         └─────────────→│  modify_hwpx.py  │────→│ (byte surgery)  │
                        │  (str.replace &  │     │  text replace    │
                        │   regex on raw   │     │  para insert     │
                        │   XML bytes)     │     │  row insert      │
                        └────────┬─────────┘     └─────────────────┘
                                 │
                    ┌────────────┼────────────┐
                    ▼            ▼            ▼
            ┌──────────┐ ┌────────────┐ ┌────────────┐
            │xml_templ │ │table_fixer │ │zip_handler │
            │ates.py   │ │.py         │ │.py         │
            │(pattern  │ │(rowCnt,    │ │(repackage  │
            │ extract  │ │ cellAddr,  │ │ with same  │
            │ & render)│ │ rowAddr    │ │ compress   │
            │          │ │ auto-fix)  │ │ types)     │
            └──────────┘ └────────────┘ └────────────┘
```

**Core principle**: `etree.parse()`는 분석(read) 전용. 수정(write)은 반드시 원본 바이트에 문자열 연산으로 수행. `etree.tostring()`은 최종 출력에 절대 사용 금지.

## How to Use

Run the Python script to generate HWPX:

```bash
python SKILL_DIR/scripts/generate_hwpx.py --output OUTPUT_PATH --config CONFIG_JSON
```

Where `SKILL_DIR` is the directory containing this SKILL.md file, and `CONFIG_JSON` is a JSON file describing the document content.

### Filling or editing an existing form — workflow (MANDATORY)

Most failures on government forms are layout failures that XML validation never sees: the file opens, but Hancom draws it from stale line data. Every edit therefore ends with a layout pass and an audit.

1. **Read** the form: which cells are guide text (grey/italic sample style, Rule 20), which rows are sample rows (`…`, Rule 21), which tables span pages (Rule 14).
2. **Edit** by string surgery (Rule 9), replacing guide style with the form's body style as you fill (Rule 20).
3. **Keep words whole and set the rhythm** — per paragraph `layout.fit_spacing()` (Rule 24); spacer sizes and page breaks per Rule 25.
4. **Re-lay out every paragraph you touched** with `scripts/layout.py` — text, width, paraPr or charPr changes all count. Then set row heights from the new content and `sz` per Rule 14. Never keep line data from another width or another text.
   ```python
   import sys; sys.path.insert(0, 'SKILL_DIR/scripts'); import layout
   book = layout.FontBook(header_xml)
   new_sub, content_h = layout.reflow_sublist(cell_body_xml, book, width=cell_inner_width)
   ```
5. **Audit** the result and fix every ERROR before handing it over:
   ```bash
   python3 SKILL_DIR/scripts/audit_hwpx.py OUT.hwpx        # exit 1 on ERROR
   ```
6. **Look at it.** When the user can export a PDF from Hancom, ask for it and inspect every page (`pdftoppm -r 80 -png file.pdf pg`, then view each PNG). Check the list in Rule 23. A clean audit is not proof — only Hancom's own rendering is.

A file the user opened and saved in Hancom is **not** clean: Hancom keeps the stored line data of paragraphs nobody edited and keeps a stale table `sz`. Audit it as if you had written it.

### Config JSON Structure

```json
{
  "title": "보고서 제목",
  "subtitle": "부제목 (optional)",
  "date": "2026.02.14.",
  "department": "담당부서",
  "include_cover": true,
  "sections": [
    {
      "type": "body",
      "title_bar": "본문 제목",
      "content": [
        {"type": "heading", "text": "첫 번째 항목"},
        {"type": "paragraph", "text": "본문 내용입니다."},
        {"type": "bullet", "text": "하위 항목"},
        {"type": "dash", "text": "세부 항목"},
        {"type": "star", "text": "상세 내용"},
        {"type": "table", "caption": "표 제목",
         "headers": ["항목", "내용", "비고"],
         "rows": [["데이터1", "설명1", "비고1"], ["데이터2", "설명2", "비고2"]]},
        {"type": "note", "text": "참고 내용"}
      ]
    },
    {
      "type": "appendix",
      "title_bar": "붙임",
      "appendix_title": "붙임 제목",
      "content": [...]
    }
  ]
}
```

**Appendix / attachment sections (붙임 · 참고):**

- `title_bar` is the **tab label** in the bar's left cell — use `"붙임"` for an
  attachment or `"참고1"`, `"참고2"`, … for numbered references.
- `appendix_title` is the **bar title text** (the right cell). It is
  **required** for `appendix` sections — generation raises `ValueError` if it is
  missing or blank, so a 붙임/참고 bar can never ship with an empty title.
- The title is injected whether the template's title cell uses a single combined
  text run or a separate space-run + title-run.

#### Bold keywords in body text

For `paragraph`, `bullet`, `dash`, `star`, and `note` items, `text` may be either
a plain string (no emphasis) or an array of segments to mark keywords bold:

```json
{ "type": "paragraph",
  "text": [
    {"t": "올해 "},
    {"t": "목표 달성률", "bold": true},
    {"t": "은 95%로 상승했다."}
  ] }
```

Each segment is `{"t": "<text>", "bold": <true|false>}` (`bold` defaults to false).
`heading` items ignore the array form (rendered as plain text); table cells do not
support segments. The bold style is discovered from the template; if you swap in a
template whose body styles lack a bold twin, run
`python3 scripts/prepare_template_bold_twins.py path/to/template.hwpx` to bake the
twins in (otherwise those segments render at normal weight, with a build warning).

### Content Types and Style Mapping

| Type | Marker | Role |
|------|--------|------|
| `heading` | □ | Section heading (LEFT-aligned, large) |
| `paragraph` | (none) | Plain body text |
| `bullet` | ㅇ | First-level bullet (JUSTIFY, hanging indent) |
| `dash` | - | Second-level item (JUSTIFY, hanging indent) |
| `star` | * | Footnote/detail (smaller) |
| `note` | ▷ | Post-table note |
| `table` | (table) | Data table with header row + body rows |
| `title_bar` | (bar) | Body section title bar (3×1) |
| `appendix_bar` | (bar) | 붙임/참고 attachment bar (1×3: tab │ sep │ title) |

The concrete fonts, sizes and `charPr`/`paraPr` IDs are **auto-discovered from the
template** at generation time (the discovered map is cached in
`assets/default_styles.json`, keyed by the template's hash). The skill matches the
five marker glyphs (`□`/`ㅇ`/`-`/`*` and the post-table note) by text and binds
each to the template's most-common paraPr for that marker — so changing the
template's marker styles in Hancom propagates automatically and no IDs are
hard-coded against a specific template.

### Section Types

- **`body`** (본문): Standard report body section with title bar and content.
- **`appendix`** (붙임 · 참고): Attachment section with a tab-style bar. Set
  `title_bar` to the tab label (`"붙임"`, `"참고1"`, …) and `appendix_title` to the
  bar title (**required** — see above).

## 개조식 Authoring Rules (MANDATORY)

When turning any source material into report content, you MUST produce Korean
government 개조식(個條式) style. Never paste or lightly-edit source text verbatim.

1. **Summarize, never transcribe.** Reduce each source passage to its essential
   point(s). Copying a sentence and tweaking it is a violation.
2. **Nominalized / 음슴체 endings.** End each line on a noun or nominal form
   (`~함, ~필요, ~추진, ~예정, ~검토, ~전환`), never 서술식 (`~한다 / ~이다 / ~했다`).
3. **One idea per line, with hierarchy** `□` heading → `○` bullet → `-` dash →
   `*` detail. Split compound sentences into separate lines.
4. **Lead with a label** where natural: `(배경)`, `(현황)`, `(추진방향)`, `(기대효과)`.
5. **Strip connectives and redundant subjects;** keep numbers, proper nouns, and
   key terms.
6. **Bold the key term** in each line using the `{ "t": "...", "bold": true }`
   segment form (see "Bold keywords in body text").
7. **Tabulate enumerable / comparative data** (years, figures, categories) instead
   of writing it as prose. Tables automatically reuse the template's table style.

**Example — before → after**

- 서술식 (WRONG, verbatim): "AI가 인간 주니어 개발자보다 더 빠르고 정확하게 코드를 짜는
  2026년, 진짜 중요한 능력은 '문법'이 아니라 '의도(Intent)'를 설계하는 능력이다."
- 개조식 (RIGHT): `○ (핵심역량 전환)` AI가 코드 작성 대체 → 인간 경쟁력은
  **'의도(Intent) 설계'** 로 이동

## HWPX File Structure Reference

```
document.hwpx (ZIP)
├── mimetype                    # "application/hwp+zip" (STORED, first entry)
├── version.xml                 # Format version
├── settings.xml                # Application settings
├── META-INF/
│   ├── container.xml           # Root file references
│   ├── container.rdf           # RDF relationships
│   └── manifest.xml            # Manifest
├── Preview/
│   └── PrvText.txt             # Preview text
├── Contents/
│   ├── content.hpf             # OPF package manifest
│   ├── header.xml              # Style definitions (fonts, charPr, paraPr, borderFills, styles)
│   ├── section0.xml            # Cover page
│   ├── section1.xml            # Body section(s)
│   └── section2.xml            # Appendix section(s)
└── BinData/
    ├── image1.png              # Logo image
    └── image2.jpg              # Organization image
```

## Critical HWPX Rules

1. **mimetype must be first ZIP entry**, stored uncompressed (no compression)
2. **Section root tag**: `<hs:sec>` (NOT `<hp:sec>`)
3. **First paragraph** in each section must contain `<hp:secPr>` with page layout
4. **Namespace URIs**: `http://www.hancom.co.kr/hwpml/2011/...` (section, paragraph, core, head)
5. **Tables**: `<hp:tbl>` → `<hp:tr>` → `<hp:tc>` → `<hp:subList>` → `<hp:p>`
6. **Each paragraph must have** `<hp:linesegarray>` after all runs — and its line data must match Hancom's own layout (Rules 15, 18), because Hancom draws a freshly opened file from the stored line data, not from its own layout
7. **charPrIDRef** and **paraPrIDRef** must reference valid IDs in header.xml
8. **content.hpf** must list all sections and binary data in manifest and spine

## Critical Integrity Rules (Lessons Learned)

These rules were discovered through production failures where generated files were rejected by Hancom Office:

### Rule 9: NO lxml/etree Serialization on Original XML
- **Problem**: 원본 HWPX XML은 한 줄 compact 포맷이다. `lxml`이나 `etree.tostring()`으로 재직렬화하면 pretty-print/속성 재정렬이 발생하여 한컴오피스가 변조(corruption)로 감지한다.
- **Solution**: 최종 출력에 `etree.tostring()` 절대 사용 금지. 원본 XML 바이트를 그대로 보존하고, 문자열 삽입(string surgery) 방식으로 수정한다.
- **Pattern**: 파싱은 `etree.parse()`로 하되 분석 전용. 수정은 원본 바이트에 `str.replace()` 또는 정규식으로 처리.
- **Applies to**: `read_hwpx.py` (분석만), `modify_hwpx.py` (바이트 보존 편집), `xml_templates.py` (문자열 치환)

### Rule 10: Table rowCnt/cellAddr Consistency (with colSpan + rowSpan)
- **Problem**: `<hp:tbl>` 의 `rowCnt` 속성이 실제 `<hp:tr>` 개수와 불일치하면 파일 열기 오류 발생.
- **Solution**: 테이블 수정(행 추가/삭제) 후 반드시 `rowCnt`, `cellAddr`, `rowAddr` 를 일괄 업데이트한다.
- **Validation**: `table_fixer.py`가 모든 테이블의 정합성을 자동 검증/수정.
- **Formula**: `rowCnt = len(tr_elements)`, `rowAddr = row_idx` (0-based)
- **colAddr Formula**: 셀 병합(colSpan)과 행 병합(rowSpan)을 모두 고려한 논리적 그리드 위치 계산:
  ```
  # 1단계: 모든 행의 rowSpan 점유 열을 한 번에 계산 (O(R*C))
  occupied_sets = _build_occupied_sets(rows_addrs)

  # 2단계: 각 행에서 점유된 열을 건너뛰며 colAddr 할당
  for row_idx, row in enumerate(rows):
      occupied = occupied_sets[row_idx]
      logical_col = 0
      for cell in row:
          while logical_col in occupied:
              logical_col += 1   # rowSpan으로 점유된 열 건너뜀
          cell.colAddr = logical_col
          logical_col += cell.colSpan   # colSpan>1이면 병합 열 건너뜀
  ```
- **colSpan Example**: colCnt=3, Row 0에 colSpan=2 셀 + 일반 셀 → colAddr=0, colAddr=2 (1을 건너뜀)
- **rowSpan Example**: colCnt=3, Row 0의 첫 셀이 rowSpan=2 → Row 1의 셀들은 colAddr=1부터 시작 (col 0은 점유됨)
- **Nested Table Safety**: `_extract_col_span()` / `_extract_row_span()`은 마지막 `</hp:subList>` 이후의 메타데이터만 검색하여 중첩 테이블의 cellSpan 값과 혼동하지 않음

### Rule 12: Validate XML Well-Formedness at Integration Boundary
- **Problem**: 문자열 수술(string surgery) 후 잘못된 위치에 삽입하면 XML 구조가 깨질 수 있으나, 같은 파서로 검증하면 동일한 버그를 공유하여 발견 불가.
- **Solution**: `update_section()` / `update_sections()`에서 수정 전후 XML을 `ET.fromstring()`으로 검증 (기본값 `validate=True`). 이는 읽기 전용 검증이며 `ET.tostring()`은 절대 사용하지 않음.
- **Pattern**: 입력 검증(corrupted source 탐지) + 출력 검증(string surgery 오류 탐지) = 이중 안전망

### Rule 13: Unclosed CDATA/Comment Safety
- **Problem**: 손상된 XML에서 `<![CDATA[`가 열리고 `]]>`로 닫히지 않으면, 파서가 CDATA 내부의 태그형 문자열을 실제 태그로 잘못 인식하여 phantom 요소를 생성함.
- **Solution**: `_skip_cdata()` / `_skip_comment()`에서 닫는 태그를 찾지 못하면 `len(xml)`을 반환하여 나머지 전체를 스킵. 보수적 접근: 데이터 손실보다 안전 우선.
- **Detection**: `check_for_unclosed_constructs(xml)`로 파싱 전 미리 미닫힘 CDATA/comment를 탐지 가능. 빈 리스트면 안전, 비어있지 않으면 파싱 결과가 불완전할 수 있음.
- **Pattern**: 탐지 → 판단 → 파싱 (탐지 단계에서 위험 신호를 명시적으로 제공)

### Rule 11: ZIP Compress Type Preservation
- **Problem**: 원본 HWPX ZIP의 각 엔트리별 압축방식(`STORED`/`DEFLATED`)을 변경하면 무결성 검증 실패.
- **Solution**: 원본과 동일한 `compress_type`을 엔트리별로 보존한다. `mimetype`은 반드시 `STORED`, 나머지는 원본의 압축방식을 따른다.
- **Implementation**: `zip_handler.py`가 원본 ZIP 엔트리 메타데이터를 기록하고, 재패키징 시 동일한 `compress_type` 적용.

### Rule 14: Table `<hp:sz height>` Must Match cellSz Row Heights
- **Problem**: 행을 추가/삭제한 뒤 `rowCnt`, `cellAddr`만 갱신하고 `<hp:tbl>`의 외부 `<hp:sz height="N">`을 그대로 두면 한컴오피스가 파일 열기 자체를 실패시킨다(XML 형식은 well-formed이지만 한컴이 거부). 증상: `validate_wellformed`은 통과하지만 한컴이 열리지 않음.
- **Rule**: `<hp:sz height>` 는 모든 행의 col-0 `<hp:cellSz height>` 합과 정확히 일치해야 한다.
- **Solution**: `table_fixer.fix_table()` 가 자동으로 `<hp:sz height>`를 col-0 cellSz 합으로 갱신한다. 행 추가 코드에서 별도로 신경 쓸 필요 없다 — `fix_table()`만 호출하면 된다.
- **Validation**: `table_fixer.validate_table()`이 `sz.height` 필드 불일치를 명시적으로 보고한다.
- **쪽을 넘는 표는 예외**: 한글이 저장한 파일에서 쪽을 넘는 표는 `sz height` 가 행 높이 합보다 작다(양식 원본: 첫 쪽에 놓인 행들의 높이 합과 같았다. `assets/template.hwpx` 52개 표 중 39개만 sz = 행 합). 이런 표의 행을 지우거나 더하면서 sz 를 같은 양만큼 빼거나 더하면, 한글이 다음 쪽에서 표 뒤 문단을 표 위에 겹쳐 그린다(실제 사고: 「□ 초기사업화 지원 자금 집행계획(안)」 제목이 합계 행과 겹침).
- **다시 확인한 것 (2026-12-21)**: 같은 양식을 한글이 다시 저장했을 때는 쪽을 넘는 상자 표도 sz = 행 높이 합(89,782)으로 적었다. 증거가 엇갈리므로, 행을 바꿨으면 sz 는 늘 행 높이 합으로 적고 PDF 로 확인한다.
- **그래서**: 고친 표는 **한 쪽 안에 들어가게** 만들고(빈 예시 행 삭제, 열 너비 조정, Rule 22) sz = 행 높이 합으로 적는다. 쪽을 넘을 수밖에 없는 표는 sz 를 건드리지 않고 사용자에게 한글에서 열어 확인하도록 알린다.

### Rule 15: Lineseg Flags — First Line 393216, Continuation Lines 1441792 (셀 안 포함)
- **Symptom**: 내어쓰기(intent 음수) 문단이 파일을 열 때 잘못 그려진다. 둘째 줄부터가 첫 줄 위치에서 시작하고, 문단을 한 번 편집하면 제 모양이 된다.
- **Cause**: `flags` 의 0x100000 비트(1441792 = 0x160000)가 「문단의 이어지는 줄」 표시다. 이 비트가 없으면(393216 = 0x60000) 한글은 그 줄을 첫 줄로 보고 첫 줄 위치(left + intent)에 놓는다. 모든 줄을 393216 으로 적으면 내어쓰기가 깨진다.
- **Rule**: 표 칸(`<hp:tc>`) 안이든 밖이든 **첫 줄은 `flags="393216"`, 둘째 줄부터는 `flags="1441792"`**. 한 줄 문단은 393216 하나.
- **Evidence**: 한글이 저장한 파일은 칸 안 문단도 이어지는 줄을 1441792 로 적는다(양식 원본 29곳, 한글에서 다시 저장한 파일 108곳). 이 규칙으로 만든 파일에서 변조 경고는 뜨지 않았다. 「칸 안 1441792 → 변조 경고」는 사실이 아니다.
- **Also**: 이어지는 줄도 `horzpos="0"`, `horzsize` = 칸 안쪽 폭(내어쓰기 폭만큼 줄이지 않음). `vertpos` 는 줄마다 (글자 크기 + spacing) 씩 누적한다. 한글은 열 때 이 값을 다시 계산하지 않는다.
- **Code**: `modify_hwpx.IN_CELL_LINESEG_FLAGS` 를 모든 줄에 쓰지 말고 `393216 if line_index == 0 else 1441792` 를 쓴다. `append_to_cell_subList()`, `replace_cell_subList()` 도 같다. `layout.reflow_paragraph()` 가 이렇게 적는다.
- **실제 사고 (PDF 감사)**: 셀 안 ◦·- 문단의 모든 줄을 393216 으로 적은 파일은 둘째 줄이 칸 왼쪽 끝에서 시작했다(내어쓰기 -3007 이 있는데도). 한글에서 열어 저장해도 그대로였다.
- **참고**: 한글이 저장한 파일에도 intent 가 0 인 셀 문단은 이어지는 줄이 393216 인 경우가 많다(template.hwpx 70곳). 그래서 `audit_hwpx.py` 는 intent ≠ 0 일 때만 ERROR 로 본다.

### Rule 18: Line Breaks (`textpos`) Must Reproduce Hancom's Layout
- **Symptom**: 파일을 열면 내어쓰기·양쪽 정렬이 「거의 맞지만 정확하지 않다」. 줄 길이가 제멋대로다. 문단에 스페이스를 넣었다 지우면 정상이 된다.
- **Cause**: 한글은 저장된 `<hp:lineseg textpos>`(줄이 시작하는 글자 위치)대로 줄을 나눠 그린다. 줄 나눔이 한글의 계산과 다르면 그 문단을 고칠 때까지 어긋난 채로 보인다.
- **Hancom's layout (맑은 고딕, 양쪽 정렬, 한글이 저장한 문단 108줄과 105줄 일치, 본문 문단은 전부 일치)**:
  1. **한글은 글자 단위로 나눈다**(「CTO로|서」, 「품절|일」). `breakNonLatinWord="KEEP_WORD"` 로 적혀 있어도 그렇다. 어절 단위로 계산하면 한글보다 줄이 짧아진다.
  2. 영문·숫자 낱말은 나누지 않는다. 숫자와 한글 사이(「9|월」), 기호 `(` 앞, `·` `→` 뒤에서는 나눠도 된다.
  3. `, . ) ] · ~ % : ;` 와 닫는 따옴표는 줄 첫머리에 오지 않는다. 여는 괄호 뒤에서는 나누지 않는다.
  4. 줄 끝 띄어쓰기는 폭에 넣지 않고, 다음 줄의 `textpos` 는 띄어쓰기 뒤 첫 글자다.
  5. 줄 폭 = `horzsize`(칸 안쪽 폭). 내어쓰기 문단은 둘째 줄부터 |intent| 만큼 줄어든다. 내용 폭 ≤ 줄 폭이면 들어간다(여유를 빼지 않는다).
- **글자 폭(em 배수, 맑은 고딕)** — 한글이 만든 PDF 에 들어 있는 글꼴 폭에서 가져왔다.
  - 한글·자모·한자·①·□·◈ 1.0, **띄어쓰기 0.5**(글꼴 폭은 0.352 지만 한글은 줄을 배치할 때 0.5 로 둔다), 숫자 0.551
  - `, . : · ;` 0.219, `‘’` 0.231, `( )` 0.305, `-` 0.41, `*` 0.425, `+ = > ~ ×` 0.701, `※` 0.8, `&` 0.818, `%` 0.836, `→` 0.95, `—` 1.026
  - 대문자: I 0.27, L 0.48, F 0.499, E 0.517, T 0.534, S 0.543, P 0.571, B 0.583, K 0.59, R 0.61, C 0.635, A 0.658, U 0.703, D 0.717, N 0.765, O·Q 0.773, M 0.917, W 0.954
  - 소문자: i·l 0.246, f 0.316, t 0.345, r 0.354, s 0.433, z 0.462, x 0.465, c 0.473, v 0.487, y 0.493, a 0.52, e 0.535, n·u 0.578, h 0.579, o 0.599, b·p 0.601, d 0.602, w 0.736, m 0.88. 모르는 글자 0.6
  - 진하게는 폭이 같다(가짜 진하게). 자간 s% 는 글자마다 em × s/100 을 더한다(글자 모양 `<hh:spacing hangul>`).
- **다른 글꼴**: 같은 글꼴로 한글이 내보낸 PDF 에서 `pdfplumber` 로 글자마다 `min(width/size)` 를 모으면 폭표가 된다(양쪽 정렬로 늘어난 값은 최솟값에서 빠진다). 띄어쓰기 배치 폭은 PDF 에 나오지 않으므로, 한글이 저장한 문단의 `textpos` 와 대조해 맞춘다.
- **Verify**: 만든 파일을 한글에서 열어 저장하면, 한글이 다시 계산한 문단은 둘째 줄부터 flags 1441792 를 갖는다. 같은 문장의 `textpos` 목록을 내 파일과 비교해 일치율을 잰다.
- **글자 단위가 한글의 규칙이다 (재확인)**: 우리가 만든 양식 파일을 한글(macOS)이 열어 다시 배치하고 저장한 결과, 여러 줄 문단 33개 모두 `layout.py` 글자 단위(`BREAK_MODE='char'`, 기본값)와 줄 시작 위치가 같았다(맑은 고딕 표 칸 + 휴먼명조 본문, 2026-12-21). `assets/template.hwpx` 에서 어절 단위가 더 잘 맞은 것(66% 대 41%)은 한글이 다시 배치하지 않은 채 남은 줄 데이터였다. 낱말이 갈리는 것은 모드를 바꿔서가 아니라 자간으로 막는다(Rule 24).
- **줄 폭 = 칸 안쪽 폭, 단 `hasMargin="0"` 칸은 표의 `<hp:inMargin>` 으로 뺀다**: 칸에 `<hp:cellMargin left="450" …>` 이 적혀 있어도 `hasMargin="0"` 이면 한글은 표의 안쪽 여백(예: 141)을 쓴다. 10,100 폭 칸에 「1,700,000원×1대」(7,547)가 한 줄로 그려진 것으로 확인했다(9,200 이면 넘친다). `layout.cell_box()` 가 이 규칙으로 폭을 낸다.
- **장평·자간**: 글자 모양의 `<hh:ratio>`(장평)는 글자 폭에 곱하고 `<hh:spacing>`(자간)은 em 의 % 로 더한다. 장평을 빼면 「과기정통부」 같은 좁은 칸에서 줄 수가 틀린다. `layout.FontBook` 이 둘 다 읽는다.
- **실제 사고 (PDF 감사)**: 어림 폭으로 띄어쓰기에서만 끊어 적은 셀 문단은 한글에서 ① 양쪽 정렬 줄에 큰 빈칸, ② 「16,000,00 / 0」 처럼 숫자가 갈라짐, ③ 「재료·기계장 / 치 구입비」 같은 엉뚱한 줄바꿈으로 그려졌다. 셋 다 저장된 `textpos` 를 그대로 따른 결과다.

```python
def can_break(t, i):          # i 번째 글자 앞에서 나눌 수 있는가
    c, p = t[i], t[i - 1]
    if c == " " or c in ",.)]}·~%:;!?」』’”": return False
    if p == " ": return True
    if p in "([{「『‘“": return False
    if is_wide(c) or is_wide(p): return True      # 한글·한자·□ 등 전각
    return c in "([{「『‘“→" or p in "·→"

def breaks(t, width, em, hang=0, spacing=0):   # 줄 시작 위치 목록
    w = [em * (WIDTH.get(ch, 1.0 if is_wide(ch) else 0.6) + spacing / 100) for ch in t]
    def span(a, b):
        while b > a and t[b - 1] == " ": b -= 1
        return sum(w[a:b])
    out, a = [0], 0
    while True:
        lim = width - (hang if len(out) > 1 else 0)
        if span(a, len(t)) <= lim: return out
        ok = [e for e in range(a + 1, len(t)) if can_break(t, e) and span(a, e) <= lim]
        e = ok[-1] if ok else a + 1
        out.append(e); a = e
```

### Rule 19: Hanging Indent and Page-Spanning Tables (양식 채우기)
- **내어쓰기 폭 = 머리표 폭**: `ㅇ ` 문단은 intent = -(ㅇ 1.0 + 띄어쓰기 0.5) em = 12pt 에서 **-1800**. `* ` 주석은 앞 공백 없이 `* ` 로 시작하고 intent **-1300**(* 0.425 + 0.5 em 안팎). paraPr 의 `<hp:case>` 와 `<hp:default>`(값 두 배) 둘 다 고친다.
- **짧은 마지막 줄**: 마지막 줄에 한두 글자만 남으면 자간 -1 글자 모양(본문 글자 모양을 복제해 `<hh:spacing ... = -1>`)을 그 문단에 적용해 한 줄을 줄인다. `textpos` 는 자간 -1 로 다시 계산한다. 새 모양을 더하면 `itemCnt` 를 같이 올린다.
- **여러 쪽에 걸치는 표**: 표를 품은 문단의 표는 `treatAsChar="0"`(글자처럼 취급 끄기), 표를 품은 문단은 `pageBreak="1"` 과 한 줄짜리 lineseg. 켜 두면 표가 한 글자로 놓여 한 쪽을 넘는 부분이 잘린다. `pageBreak="CELL"` 표는 본문 행 하나가 한 쪽이다.

### Rule 20: Replace the Form's Guide Style When You Fill (작성 예시 서식)
- **Symptom**: 채운 값이 회색 기울임으로 나온다. 심사자에게는 「안 채운 예시 문구」로 보인다.
- **Cause**: 정부 양식의 예시 칸은 회색(#808080)·기울임 글자 모양(예: charPr 8)을 쓴다. 텍스트만 바꾸면 그 서식이 남는다.
- **Rule**: 채우는 순간 같은 글꼴·크기의 검정 본문 글자 모양으로 바꾼다(header.xml 에서 `textColor="#000000"`, 기울임 없음, 같은 `fontRef`·`height` 를 찾는다). 합계처럼 강조할 칸은 같은 계열의 진하게 모양을 쓴다.
- **Detection**: `audit_hwpx.py` R20.

### Rule 21: Delete the Form's Sample Rows and Placeholders
- 표의 `…` 행, 「OO」「○○」「예시」 같은 견본 행과 문구는 채운 뒤 지운다(행 삭제 → Rule 10·14). 남기면 표가 쓸데없이 길어져 다음 쪽으로 넘어간다.
- 사용자가 채워야 할 곳은 【 】 로 남기고, 넘겨줄 때 목록으로 알린다. `audit_hwpx.py` R21 이 찾는다.

### Rule 22: Fit Columns to the Content, Then Re-lay Out the Cells
- **Symptom**: 긴 품목 칸은 5~6줄로 늘고, 짧은 금액 칸은 비어 보이며, 「재료·기계장치 구입비」가 「재료·기계장 / 치」로 갈린다. 표가 길어져 쪽을 넘고(→ Rule 14 겹침), 합계 행만 다음 쪽에 남는다.
- **Rule**:
  - 열 너비는 내용에 맞춰 다시 나눈다. 합은 표 너비 그대로. 한 행의 모든 칸과 병합 칸(`colSpan`)의 `cellSz width` 를 같이 고친다(병합 칸 = 열 너비 합).
  - 낱말 하나(숫자·영문·「재료·기계장치」 같은 묶음)가 칸 안쪽 폭(셀 너비 − 좌우 여백)보다 넓으면 안 된다. 금액 칸은 「16,000,000」 이 한 줄에 들어가는 너비로.
  - 긴 설명 칸은 왼쪽 정렬, 금액은 오른쪽 정렬, 순번·짧은 칸은 가운데. 정렬을 바꿀 때는 기존 paraPr 을 복제해 `align` 만 바꾼 새 paraPr 을 더하고 `itemCnt` 를 올린다(기존 paraPr 을 고치면 같은 모양을 쓰는 다른 문단까지 바뀐다).
  - 합계 칸의 글자를 본문보다 크게 하지 않는다(12pt 진하게 → 칸 폭을 넘어 숫자가 갈라졌다).
  - 그다음 칸마다 `layout.reflow_sublist()` 로 줄을 다시 나누고, 행 높이 = 그 행 칸들의 내용 높이 최댓값(+ 위아래 여백), 표 sz = 행 높이 합.
- **Detection**: `audit_hwpx.py` R22(칸보다 넓은 낱말), R23(행보다 긴 줄 데이터).

### Rule 23: Audit the Rendered PDF — Checklist
사용자가 한글에서 PDF 로 내보내 주면 쪽마다 이미지로 보고 아래를 확인한다. 하나라도 보이면 해당 규칙으로 고치고 다시 내보내 달라고 한다.
| 보이는 것 | 원인 | 규칙 |
|---|---|---|
| 회색 기울임 글자로 채워진 값 | 예시 서식이 남음 | 20 |
| 둘째 줄이 칸 왼쪽 끝에서 시작(내어쓰기 없음) | 이어지는 줄 flags 393216 | 15 |
| 양쪽 정렬 줄에 큰 빈칸, 숫자·낱말이 엉뚱하게 갈라짐 | 저장된 textpos 가 한글 계산과 다름 | 18 |
| 다음 쪽 첫머리에서 표와 제목이 겹침 | 쪽을 넘는 표의 sz 를 임의로 바꿈 | 14 |
| 표 맨 끝 한두 행(합계)만 다음 쪽 | 빈 예시 행, 열 너비 | 21, 22 |
| 칸 위아래 여백이 지나치게 큼 | 행 높이를 줄이지 않음(늘리기만 함) | 22 |
| 【 】 · `…` 가 남음 | 채우지 않음 | 21 |
| 낱말이 줄 끝에서 갈림, 마지막 줄에 한두 글자 | 글자 단위 줄 나눔 | 24 |
| 묶음 사이와 절 사이 간격이 같음, 표 바로 밑 제목이 선에 붙음, 제목만 쪽 끝에 남음 | 간격 위계·쪽 나눔 없음 | 25 |
PDF 의 글자 폭은 `pdfplumber` 로 `min(width/size)` 를 모으면 그 글꼴의 폭표가 된다(Rule 18 「다른 글꼴」). macOS 한글은 없는 라틴 글꼴(HCI Poppy 등)을 다른 글꼴로 바꿔 그리므로, 라틴 글자 폭은 같은 파일이라도 운영체제마다 다를 수 있다.

### Rule 24: Keep Words Whole with 자간 (낱말이 줄 끝에서 갈리지 않게)
- **Symptom**: 「이용 범 / 위는」, 「나 / 오지만」, 「필요 조 / 도」, 「13,200,000원×1 / 식」처럼 낱말이 줄 끝에서 갈리거나, 「않음」 같은 한두 글자가 마지막 줄에 혼자 남는다. 한글은 글자 단위로 끊으므로(Rule 18) 그냥 두면 반드시 생긴다.
- **Rule** (공문서 관행): 문단마다 자간을 조금 좁히거나 넓혀 **줄이 띄어쓰기에서만 바뀌게** 한다. 마지막 줄은 3글자 이상. 12글자가 넘거나 줄 폭의 60% 를 넘는 긴 낱말만 예외로 자를 수 있다.
  - `layout.fit_spacing(p, book, width)` 가 0, −1, +1, −2, … −8 % 중 가장 작은 변화를 고른다(줄 수가 늘지 않는 것 먼저). 찾으면 그 문단의 글자 모양을 복제해 `<hh:spacing>` 의 모든 언어 값에 더하고(`charProperties itemCnt` 증가) 런의 `charPrIDRef` 를 바꾼 뒤 `reflow_paragraph` 로 다시 배치한다.
  - 자간으로 안 되면(좁은 칸, 괄호가 붙은 낱말) 문구를 줄이거나 순서를 바꾼다: 「검수대 시제품에 재사용」→「검수대 시제품 재사용」, 「상자 윗면 전체 촬영(16mm), 근접 판독(25mm)」→「윗면 전체(16mm)·근접 판독(25mm) 촬영」. 표 머리글처럼 두 줄이 정해진 것은 문단을 둘로 나눈다(「산출근거」 / 「(단가×수량)」).
  - 자간은 −8 ~ +5 % 안에서. 그 밖은 글자가 눈에 띄게 뭉치거나 벌어진다.
  - **한글의 실제 폭은 우리 폭표와 조금 다르다** (2026-12-21 PDF 대조): macOS 한글은 라틴 글꼴을 바꿔 그려 숫자가 더 좁았고, 자간이 띄어쓰기에도 걸리는지는 문단마다 엇갈렸다(−3 % 문단은 안 걸린 듯, −6 % 문단은 걸린 듯). 그래서 `fit_spacing` 은 **두 가정(띄어쓰기에 자간 적용/미적용)과 폭 ±0.8 % 에서 모두 같은 줄 나눔이 나오는 자간**만 먼저 고른다(`ROBUST`). 그런 자간이 없으면 `fit_spacing.last_pass[0]` 이 False 다 — 이때는 문구를 고쳐 자간 0 에서 안정되게 만든다(자간 0 이면 두 가정이 같아진다).
  - 한글 PDF 에서 낱말이 갈리지 않음을 확인한 문단은 그 자간을 그대로 둔다(모형보다 PDF 가 우선).
  - **표 밖 본문 문단은 저장된 줄 나눔 그대로 그려졌다**(같은 −6 % 확약 문단이 우리가 적은 textpos 에 따라 「목적에 | 적합함을」, 「목적 | 에」로 바뀌어 나왔다). 이때 자간은 띄어쓰기에도 걸린 폭으로 맞았다 — 표 밖 문단은 `book.space_spacing = True` 로 줄을 나눠 적는다. 표 칸 안 문단은 한글이 다시 나눴다.
  - 괄호에 붙은 영문·숫자(「촬영(16mm)」)와 긴 단위 묶음(「0.13mm/px(2mm」)은 좁은 칸·양쪽 정렬에서 큰 빈칸을 만든다. 괄호를 풀어 띄어 쓰거나(「윗면 전체용 16mm」) 항목을 나눈다(사양 / 해상도 / 판독 여유).
- **Detection**: `audit_hwpx.py` R24.

### Rule 25: Vertical Rhythm Between Paragraphs and Sections (문단·절 간격)
- **Symptom**: ◦ 묶음 사이 빈 줄이 본문 한 줄만큼 커서 절(②·③) 사이와 구분되지 않는다. 표 바로 아래 「□ 제목」이 표 아래 선에 붙어 겹쳐 보인다. 절 제목과 상자 머리만 쪽 끝에 남고 내용은 다음 쪽에서 시작한다.
- **Rule**:
  - 간격의 위계: **절 사이(②·③ 앞) > 묶음 사이(◦ 묶음끼리) > 줄 사이**. 양식이 빈 문단으로 간격을 만들면, 묶음 사이 빈 문단은 작은 글자(예: 6pt, 줄 0.4줄)로, 절 사이 빈 문단은 본문 크기(약 1줄)로 둔다. 새 글자 모양은 기존 것을 복제해 `height` 만 바꾼다.
  - 「□」 제목 앞에는 언제나 간격이 있어야 한다. 표 바로 뒤에 오면 빈 문단을 넣거나, 그 절을 새 쪽에서 시작한다(`<hp:p pageBreak="1">`).
  - 제목·상자 머리가 쪽 끝에 홀로 남으면 그 제목 문단에 `pageBreak="1"` 을 둔다(이번 양식: 「□ 초기사업화 지원 자금 집행계획(안)」).
  - 간격을 바꾼 뒤 칸 안 vertpos 를 다시 쌓고(`reflow_sublist`), 행 높이와 표 sz 를 다시 낸다.

### Rule 26: New Header Items Need New IDs — borderFill Ids Start at 1 (새 서식 번호)
- **Symptom**: 새로 만든 표의 테두리 굵기가 칸마다 달라 세로선이 어긋나고, 음영이 엉뚱한 칸에 들어가며 바깥 굵은 선이 끊긴다. XML 은 well-formed 이고 감사도 통과한다.
- **Cause**: header.xml 에 항목을 복제해 넣을 때 새 id 를 `itemCnt` 로 정했다. `charPr`·`paraPr` 은 0번부터라 `itemCnt` 가 비어 있는 다음 번호지만, **`borderFill` 은 1번부터**라 `itemCnt` 가 마지막 기존 id 와 같다 → 같은 id 가 둘이 되어 한글이 다른 테두리를 가져다 쓴다.
- **Rule**: 새 id 는 언제나 **그 목록에 있는 id 의 최댓값 + 1** 로 정하고, `itemCnt` 는 1 늘린다. 넣은 뒤 id 가 겹치지 않는지 센다(`len(ids) == len(set(ids))`).
- **Also**: 새 표의 칸마다 테두리를 고를 때 위치를 본다 — 바깥쪽 변(첫 열의 왼쪽, 끝 열의 오른쪽, 첫 행의 위, 끝 행의 아래)만 굵게, 머리칸·항목칸만 음영. 같은 조합은 한 번만 만들어 다시 쓴다.

### Rule 27: Inline Tables Cannot Split Across Pages (글자처럼 취급한 표의 높이)
- **Symptom**: 양식 원본은 한 쪽인데, 채운 뒤 마지막 한 줄(「멘토기관장 귀하」)만 다음 쪽으로 넘어간다.
- **Cause**: 양식의 쪽 여유가 수백 단위뿐인데, 맥 한글의 글자 폭·줄 높이가 조금 달라 넘친다. `treatAsChar="1"` 표는 쪽 사이에서 나뉘지 않는다.
- **Rule**: 내용을 다 채운 뒤 큰 칸(세부내용 상자 등)의 높이를 **필요 높이 + 여백 1~1.5줄** 로 줄여 쪽 여유를 만든다. 칸 `cellSz`, 표 `sz`, 표를 품은 문단의 줄 높이(vertsize)를 같은 차이만큼 함께 줄인다.

### Rule 16: Empty-Cell Text Injection Requires subList Swap
- **Problem**: 빈 셀(`<hp:run charPrIDRef="X"/>`, `<hp:t>` 없음)에 인라인으로 `<hp:t>NEW</hp:t>`를 추가하면, 그 셀의 paraPr/charPr이 "빈 셀용"(작은 크기·투명 등)이라 텍스트가 비정상적으로 렌더링된다.
- **Rule**: 같은 행의 채워진 셀(filled cell)의 `<hp:subList>` 내용을 통째로 복사한 뒤 `<hp:t>` 텍스트만 교체한다.
- **Solution**: `modify_hwpx.set_cell_text(... filled_cell_template=...)`이 자동 처리. 채워진 셀 본문을 `filled_cell_template`로 전달하면 빈 셀일 때는 subList를 swap, 채워진 셀일 때는 단순 텍스트 교체.

### Rule 17: Hancom Tamper Detection on Section-Level Insertions
- **Symptom**: "문서가 손상되었거나 변조되었을 가능성이 있습니다. 이 문서를 불러오려면 [문서 보안 설정]을 [낮음]으로 설정해야 합니다." 경고. XML도 well-formed, 모든 reference도 유효한데 한컴이 거부.
- **Empirical Trigger**: **새 표 단락(self-contained `<hp:p>` containing `<hp:tbl>`)을 섹션 레벨에 삽입** + 같은 섹션의 **다른 어떤 변경**이라도 함께 있으면 트리거. 단독 삽입은 통과. 다른 변경 단독도 통과. 둘이 합쳐졌을 때만 발생.
- **What's safe (R-style)**:
  - 새 단락 삽입 (텍스트 본문, ㅇ·- 마커 등, 표 없음): OK
  - 기존 표의 행 추가 (in-place table row insertion): OK
  - 기존 셀의 텍스트 변경 / `<hp:subList>` 내용 추가·교체: OK
  - 위 셋의 임의 조합: OK
- **What triggers**:
  - 새 표 단락 삽입 + 위 R-style 변경 중 하나 이상: TRIGGER
- **Workaround**: 새 표를 만들지 말고, 기존 가까운 표/단락의 내용을 확장(append) 한다. 예: 새 요구사항을 별도 표로 추가하는 대신, 기존 마지막 요구사항 표의 `세부 내용` 셀(`<hp:subList>`)에 ㅇ 항목으로 append. `modify_hwpx.append_to_cell_subList()` 가 이 패턴을 지원.
- **표 칸 안의 새 표 (2026-12-21, 미확인)**: 「주요 일정」을 상자 칸 안의 글자처럼 취급하는 표(`treatAsChar="1"`)로 새로 넣었다. 기존 표의 머리·몸 칸을 복제하고, 표 `id` 는 문서의 최댓값보다 크게, `zOrder` 는 최댓값 + 1 로 두었다. 이 경우에 변조 경고가 뜨는지는 사용자 확인 전이다. 칸 안 문단을 다룰 때는 `layout.table_rows()` · `row_cells()` 로 중첩을 건너뛴다 — 정규식 `<hp:tc .*?</hp:tc>` 는 안쪽 표의 `</hp:tc>` 에서 끊겨 칸을 잘못 자른다.
- **Last resort**: 사용자가 한컴 환경설정에서 **문서 보안 설정 → 낮음** 으로 변경하면 외부 편집 파일도 경고 없이 열림 (일회성 설정 변경).

## Module Architecture

The HWPX skill uses a modular architecture. `generate_hwpx.py` handles new document creation from config JSON. The following modules handle reading and modifying existing HWPX files:

### scripts/read_hwpx.py — HWPX Parser & Structure Analyzer
- **Purpose**: 기존 HWPX 파일을 열어 구조를 분석하고, 섹션/테이블/스타일 정보를 추출
- **Key Functions**:
  - `open_hwpx(path)` → 압축 해제 + 엔트리 메타데이터(compress_type 포함) 기록
  - `parse_sections()` → section XML을 etree로 파싱 (분석 전용, 직렬화 금지)
  - `list_tables()` → 모든 테이블의 위치, 크기, 헤더 정보 반환
  - `get_styles()` → header.xml에서 charPr/paraPr/borderFill 카탈로그 추출
  - `get_structure_summary()` → 문서 구조 요약 (섹션 수, 테이블 수, 이미지 수 등)
- **Constraint**: `etree.tostring()` 절대 사용 금지 — 분석만 수행, 수정은 `modify_hwpx.py`에 위임

### scripts/modify_hwpx.py — Byte-Preserving HWPX Editor
- **Purpose**: 원본 XML 바이트를 보존하면서 HWPX 내용을 수정
- **Key Functions**:
  - `replace_text(section_bytes, old_text, new_text)` → 텍스트 내용 치환 (XML 태그 보존)
  - `insert_paragraph_after(section_bytes, anchor_pattern, new_para_xml)` → 특정 위치 뒤에 문단 삽입
  - `insert_table_row(section_bytes, table_pattern, row_xml, position)` → 테이블 행 삽입
  - `delete_paragraph(section_bytes, para_pattern)` → 문단 삭제
  - `update_section(hwpx_path, section_name, modifier_fn, output_path)` → 섹션 단위 수정 + ZIP 재패키징
- **Cell-content helpers (Rules 15-17)**:
  - `find_cell(paragraph_xml, col, row)` → 단락 안의 `<hp:tc>` 위치/본문 반환 (중첩 테이블 안전)
  - `set_cell_text(paragraph_xml, col, row, new_text, filled_cell_template=None)` → 셀 텍스트 설정. 빈 셀에는 `filled_cell_template`의 subList를 복제하여 올바른 paraPr/charPr 사용 (Rule 16)
  - `append_to_cell_subList(paragraph_xml, col, row, new_lines, ...)` → 셀의 `<hp:subList>` 끝에 ㅇ-bullet 단락 추가. **Rule 17의 권장 패턴** — 새 표를 추가하는 대신 기존 셀을 확장.
  - `replace_cell_subList(paragraph_xml, col, row, new_lines, ...)` → 셀 subList 전체 교체
  - 두 helper 모두 첫 줄 `flags=393216`, 이어지는 줄 `flags=1441792` (Rule 15). 줄 나눔과 `vertpos` 는 Rule 18 대로 계산해 적는다(한컴은 열 때 다시 계산하지 않음)
- **Constraint**: 모든 수정은 `str.replace()` 또는 정규식으로 원본 바이트에 직접 수행. DOM 직렬화 금지.

### scripts/xml_templates.py — XML Template Extraction & String Substitution
- **Purpose**: 원본 HWPX에서 XML 패턴을 추출하여 템플릿화하고, 문자열 치환으로 새 요소 생성
- **Key Functions**:
  - `extract_paragraph_template(section_bytes, para_pattern)` → 기존 문단을 템플릿으로 추출 (플레이스홀더 삽입)
  - `extract_table_template(section_bytes, table_pattern)` → 기존 테이블 구조를 템플릿으로 추출
  - `render_paragraph(template, text, charPrIDRef, paraPrIDRef)` → 템플릿에 값 주입하여 새 문단 XML 생성
  - `render_table_row(template, cells)` → 템플릿에 셀 데이터 주입하여 새 행 XML 생성
- **Constraint**: `etree.tostring()` 금지 — 템플릿은 문자열이며, `str.format()` 또는 `str.replace()`로 값 주입

### scripts/table_fixer.py — Table Consistency Validator & Auto-Fixer
- **Purpose**: 테이블의 rowCnt/cellAddr/rowAddr/sz-height 정합성을 자동 검증하고 수정
- **Key Functions**:
  - `validate_table(table_xml_bytes)` → 테이블 정합성 검증 (rowCnt, colAddr, rowAddr, sz.height)
  - `fix_table(table_xml_bytes)` → rowCnt, cellAddr, rowAddr, sz.height 자동 수정
  - `validate_all_tables(section_bytes)` → 섹션 내 모든 테이블 일괄 검증
  - `fix_all_tables(section_bytes)` → 섹션 내 모든 테이블 일괄 수정
- **Validation Rules**:
  - `rowCnt` == 실제 `<hp:tr>` 개수
  - `rowAddr` == `row_idx` (0-based)
  - `colAddr` == 논리적 그리드 열 위치 (colSpan 누적 + rowSpan 점유 열 건너뜀)
  - **`<hp:sz height>`** == col-0 `<hp:cellSz height>` 합 (Rule 14 — Hancom enforces this)
  - 중첩 테이블의 cellSpan은 무시 (마지막 `</hp:subList>` 이후 메타데이터만 검색)
  - 수정은 정규식으로 속성값만 교체 (XML 구조 보존)

### scripts/layout.py — Hancom Line Layout (Rules 15, 18, 19, 22)
- **Purpose**: 문단의 `<hp:linesegarray>` 를 한글과 같은 줄 나눔·flags·vertpos 로 다시 쓴다. 한글은 저장된 줄 데이터로 그리므로, 글자·폭·모양을 바꾼 문단은 모두 이것으로 다시 배치한다.
- **Key API**:
  - `FontBook(header_xml)` → charPr 별 크기·글꼴·장평·자간·색·기울임, paraPr 별 intent·left·줄 간격·정렬
  - `reflow_paragraph(p_xml, book, width=None, vstart=0)` → `(xml, vend, n_lines)`. 첫 줄 393216, 이어지는 줄 1441792, `horzsize` = 칸 안쪽 폭, 내어쓰기 줄은 |intent| 만큼 좁게 끊음. 표·그림을 품은 문단은 건드리지 않음
  - `reflow_sublist(cell_body, book, width)` → `(new_body, content_height)`; 칸 높이 = content_height + 위아래 여백
  - `breaks(chars, width, hang)`, `text_width(text, book, charPr)`; `BREAK_MODE = 'char'`(기본, 한글과 같음) `| 'word'` (Rule 18)
  - `fit_spacing(p_xml, book, width)` → `(자간 변화 %, 줄 수)`: 낱말을 자르지 않는 가장 작은 자간 변화(Rule 24). `None` 이면 문구를 고친다
  - `cell_box(tc_xml, tbl_head)` → `(안쪽 폭, 위아래 여백)`: `hasMargin="0"` 이면 표의 inMargin (Rule 22)
- **Width tables**: 맑은 고딕(Rule 18 표), 휴먼명조 한글 1.0·띄어쓰기 0.5(한글 PDF 측정), 라틴은 세리프 근사. 모르는 글꼴은 맑은 고딕 표.

### scripts/audit_hwpx.py — Layout Audit (read-only)
- `python3 scripts/audit_hwpx.py FILE.hwpx [--json] [--all]` — ERROR 가 있으면 exit 1
- R15 이어지는 줄 flags(intent ≠ 0 이면 ERROR), R18 저장된 줄 나눔 ≠ layout.py, R24 줄 끝에서 갈린 낱말·외톨이 마지막 줄, R14 sz ≠ 행 합(한 쪽 표만 WARN, 쪽을 넘는 표는 INFO), R10 rowCnt/rowAddr, R20 예시 서식(회색·기울임), R21 견본 행·【 】, R22 칸보다 넓은 낱말, R23 행보다 긴 줄 데이터
- 한글이 저장한 `assets/template.hwpx` 에서도 WARN 이 수백 개 나온다(라틴 폭 근사, 양식 원본의 393216). WARN 은 「볼 곳」 목록이고, 넘겨주기 전에 지울 것은 ERROR 다.

### scripts/zip_handler.py — Compress-Type Preserving ZIP Handler
- **Purpose**: 원본 ZIP 엔트리 메타데이터를 보존하며 HWPX 재패키징
- **Key Functions**:
  - `read_hwpx_zip(path)` → ZIP 읽기 + 엔트리별 compress_type/compress_level 기록
  - `write_hwpx_zip(entries, metadata, output_path)` → 원본 compress_type 보존하며 재패키징
  - `replace_entry(path, entry_name, new_bytes, output_path)` → 단일 엔트리 교체 (나머지 보존)
  - `add_entry(path, entry_name, data, output_path)` → 새 엔트리 추가 (기존 엔트리 보존)
- **Rules**:
  - `mimetype`은 항상 `ZIP_STORED`, 반드시 첫 번째 엔트리
  - 기존 엔트리의 `compress_type` 변경 금지
  - 새 엔트리는 `ZIP_DEFLATED` 기본값 사용

## Namespace Declarations

All section XML files must include these namespace declarations on `<hs:sec>`:

```xml
xmlns:ha="http://www.hancom.co.kr/hwpml/2011/app"
xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph"
xmlns:hp10="http://www.hancom.co.kr/hwpml/2016/paragraph"
xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section"
xmlns:hc="http://www.hancom.co.kr/hwpml/2011/core"
xmlns:hh="http://www.hancom.co.kr/hwpml/2011/head"
xmlns:hhs="http://www.hancom.co.kr/hwpml/2011/history"
xmlns:hm="http://www.hancom.co.kr/hwpml/2011/master-page"
xmlns:hpf="http://www.hancom.co.kr/schema/2011/hpf"
xmlns:dc="http://purl.org/dc/elements/1.1/"
xmlns:opf="http://www.idpf.org/2007/opf/"
xmlns:ooxmlchart="http://www.hancom.co.kr/hwpml/2016/ooxmlchart"
xmlns:hwpunitchar="http://www.hancom.co.kr/hwpml/2016/HwpUnitChar"
xmlns:epub="http://www.idpf.org/2007/ops"
xmlns:config="urn:oasis:names:tc:opendocument:xmlns:config:1.0"
```

## Example Usage

To generate a simple report:

```python
config = {
    "title": "2026년 1분기 업무 추진현황",
    "date": "2026.02.14.",
    "department": "전략기획팀",
    "include_cover": True,
    "sections": [
        {
            "type": "body",
            "title_bar": "업무 추진현황",
            "content": [
                {"type": "heading", "text": "주요 추진 실적"},
                {"type": "bullet", "text": "신규 프로젝트 3건 착수"},
                {"type": "dash", "text": "AI 기반 문서 자동화 시스템 개발"},
                {"type": "dash", "text": "클라우드 인프라 마이그레이션"},
                {"type": "heading", "text": "향후 계획"},
                {"type": "bullet", "text": "2분기 목표 수립 완료"},
                {"type": "table", "caption": "분기별 실적",
                 "headers": ["구분", "목표", "실적"],
                 "rows": [["1월", "100", "120"], ["2월", "100", "95"]]}
            ]
        }
    ]
}
```

Then save as JSON and run the script, or call `generate_hwpx()` directly from Python.