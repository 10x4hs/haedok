"""report.md 하나에서 report.docx 와 report.pdf 를 만든다.

    uv run --no-project --with python-docx --with playwright --with pypdf \
        python docs/report/tools/build.py            # 둘 다
    ... build.py docx                                # Word 만
    ... build.py pdf                                 # PDF 만 (Playwright Chromium 필요)

report.md 의 쓰임새(이 스크립트가 아는 문법)
- 맨 위 front matter(--- … ---): 표지 값(title · subtitle · year · team · members · teacher · school)
- # 장(새 쪽에서 시작) · ## 절 · ### 항 · #### 가) 소제목
- ![설명](img/…) 한 줄 = 그림, 바로 아래 *그림 N. …* 한 줄 = 캡션
- *표 N. …* 한 줄 다음의 | 표 | = 표와 캡션
- <details> … </details> 는 GitHub 에서만 보이는 Mermaid 원본이라 건너뛴다
- "> **작성 메모" 로 시작하는 인용은 Word 에서는 노란 메모로, PDF 에서는 뺀다
"""

from __future__ import annotations

import html
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # docs/report
SRC = HERE / "report.md"


# --------------------------------------------------------------------------- 파싱


@dataclass
class Block:
    kind: str  # h1 h2 h3 h4 p img caption table quote memo ul code
    text: str = ""
    rows: list[list[str]] = field(default_factory=list)
    items: list[str] = field(default_factory=list)
    src: str = ""


def parse(path: Path) -> tuple[dict[str, str], list[Block]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    meta: dict[str, str] = {}
    i = 0
    if lines and lines[0].strip() == "---":
        i = 1
        while lines[i].strip() != "---":
            k, _, v = lines[i].partition(":")
            meta[k.strip()] = v.strip().strip('"')
            i += 1
        i += 1
    blocks: list[Block] = []
    while i < len(lines):
        line = lines[i]
        s = line.strip()
        if not s:
            i += 1
            continue
        if s.startswith("<details"):
            while not lines[i].strip().startswith("</details>"):
                i += 1
            i += 1
            continue
        if s.startswith("```"):
            j = i + 1
            buf = []
            while not lines[j].strip().startswith("```"):
                buf.append(lines[j])
                j += 1
            blocks.append(Block("code", "\n".join(buf)))
            i = j + 1
            continue
        m = re.match(r"^(#{1,4}) (.*)$", s)
        if m:
            blocks.append(Block(f"h{len(m.group(1))}", m.group(2).strip()))
            i += 1
            continue
        m = re.match(r"^!\[(.*?)\]\((.*?)\)$", s)
        if m:
            blocks.append(Block("img", m.group(1), src=m.group(2)))
            i += 1
            continue
        if re.match(r"^\*(그림|표) \d+\..*\*$", s):
            blocks.append(Block("caption", s.strip("*")))
            i += 1
            continue
        if s.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                row = lines[i].strip()
                if not re.match(r"^\|[\s:|-]+\|$", row):
                    cells = [c.strip() for c in row.strip("|").split(" | ")]
                    rows.append(cells)
                i += 1
            blocks.append(Block("table", rows=rows))
            continue
        if s.startswith(">"):
            buf = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                buf.append(lines[i].strip().lstrip(">").strip())
                i += 1
            text = "\n".join(x for x in buf if x)
            blocks.append(Block("memo" if text.startswith("**작성 메모") else "quote", text))
            continue
        if re.match(r"^(- |\d+\. )", s):
            items = []
            ordered = bool(re.match(r"^\d+\. ", s))
            while i < len(lines) and re.match(r"^(- |\d+\. )", lines[i].strip()):
                items.append(re.sub(r"^(- |\d+\. )", "", lines[i].strip()))
                i += 1
            blocks.append(Block("ol" if ordered else "ul", items=items))
            continue
        buf = [s]
        i += 1
        while (
            i < len(lines)
            and lines[i].strip()
            and not re.match(r"^(#|!\[|\||>|- |\d+\. |```|<details|\*(그림|표) )", lines[i].strip())
        ):
            buf.append(lines[i].strip())
            i += 1
        blocks.append(Block("p", " ".join(buf)))
    return meta, blocks


# 인라인: **굵게**, `코드`, *기울임*, [글](주소)
INLINE = re.compile(r"(\*\*.+?\*\*|`[^`]+`|\[[^\]]+\]\([^)]+\)|(?<![\w*])\*[^*\s][^*]*?\*(?!\*))")


def spans(text: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    pos = 0
    for m in INLINE.finditer(text):
        if m.start() > pos:
            out.append(("t", text[pos : m.start()]))
        tok = m.group(0)
        if tok.startswith("**"):
            out.append(("b", re.sub(r"`([^`]*)`", r"\1", tok[2:-2])))
        elif tok.startswith("`"):
            out.append(("c", tok[1:-1]))
        elif tok.startswith("["):
            lm = re.match(r"\[([^\]]+)\]\(([^)]+)\)", tok)
            out.append(("a", lm.group(1)))
        else:
            out.append(("i", tok[1:-1]))
        pos = m.end()
    if pos < len(text):
        out.append(("t", text[pos:]))
    return out


def plain(text: str) -> str:
    return "".join(t for _, t in spans(text))


def toc_entries(blocks: list[Block]) -> list[tuple[int, str]]:
    return [(int(b.kind[1]), b.text) for b in blocks if b.kind in ("h1", "h2")]


# --------------------------------------------------------------------------- Word


BODY_FONT = "함초롬바탕"
HEAD_FONT = "맑은 고딕"
CODE_FONT = "Consolas"


def build_docx(meta: dict[str, str], blocks: list[Block], out: Path, toc_pages: dict[str, int]) -> None:
    from docx import Document
    from docx.enum.section import WD_SECTION
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import (
        WD_ALIGN_PARAGRAPH,
        WD_BREAK,
        WD_COLOR_INDEX,
        WD_LINE_SPACING,
        WD_TAB_ALIGNMENT,
        WD_TAB_LEADER,
    )
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    doc = Document()

    def set_font(run_or_style, name: str, size: float | None = None, bold: bool | None = None) -> None:
        f = run_or_style.font
        f.name = name
        if size:
            f.size = Pt(size)
        if bold is not None:
            f.bold = bold
        el = run_or_style.element if hasattr(run_or_style, "element") else run_or_style._element
        rpr = el.get_or_add_rPr()
        rfonts = rpr.find(qn("w:rFonts"))
        if rfonts is None:
            rfonts = OxmlElement("w:rFonts")
            rpr.append(rfonts)
        for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
            rfonts.set(qn(attr), name)

    # 쪽 설정: A4
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    sec.left_margin = sec.right_margin = Cm(2.5)
    sec.top_margin, sec.bottom_margin = Cm(2.5), Cm(2.0)
    sec.footer_distance = Cm(1.0)
    sec.different_first_page_header_footer = True

    normal = doc.styles["Normal"]
    set_font(normal, BODY_FONT, 10.5)
    pf = normal.paragraph_format
    pf.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
    pf.line_spacing = 1.6
    pf.space_after = Pt(4)

    sizes = {1: 16, 2: 13, 3: 11.5, 4: 10.5}
    for lvl, size in sizes.items():
        st = doc.styles[f"Heading {lvl}"]
        set_font(st, HEAD_FONT, size, True)
        st.font.color.rgb = RGBColor(0, 0, 0)
        st.font.italic = False
        st.paragraph_format.space_before = Pt({1: 0, 2: 16, 3: 12, 4: 8}[lvl])
        st.paragraph_format.space_after = Pt({1: 14, 2: 8, 3: 6, 4: 4}[lvl])
        st.paragraph_format.keep_with_next = True
        st.paragraph_format.line_spacing = 1.3

    def add_runs(p, text: str, size: float | None = None, bold: bool = False) -> None:
        for kind, t in spans(text):
            if kind == "c":
                r = p.add_run(t)
                set_font(r, CODE_FONT, (size or 10.5) - 1)
                r.font.color.rgb = RGBColor(0x33, 0x33, 0x66)
            else:
                r = p.add_run(t)
                if size:
                    r.font.size = Pt(size)
                r.bold = bold or kind == "b"
                r.italic = kind == "i"

    def insert_ordered(parent, el, successors: tuple[str, ...]) -> None:
        """OOXML 은 자식 순서가 정해져 있다 — 뒤에 와야 할 요소 앞에 끼워 넣는다."""
        for child in parent:
            if child.tag in {qn(t) for t in successors}:
                child.addprevious(el)
                return
        parent.append(el)

    PPR_AFTER_SHD = (
        "w:tabs",
        "w:suppressAutoHyphens",
        "w:kinsoku",
        "w:wordWrap",
        "w:overflowPunct",
        "w:topLinePunct",
        "w:autoSpaceDE",
        "w:autoSpaceDN",
        "w:bidi",
        "w:adjustRightInd",
        "w:snapToGrid",
        "w:spacing",
        "w:ind",
        "w:contextualSpacing",
        "w:mirrorIndents",
        "w:suppressOverlap",
        "w:jc",
        "w:textDirection",
        "w:textAlignment",
        "w:textboxTightWrap",
        "w:outlineLvl",
        "w:divId",
        "w:cnfStyle",
        "w:rPr",
        "w:sectPr",
        "w:pPrChange",
    )

    def page_field(p, instr: str) -> None:
        r = p.add_run()
        b = OxmlElement("w:fldChar")
        b.set(qn("w:fldCharType"), "begin")
        r._r.append(b)
        r2 = p.add_run()
        t = OxmlElement("w:instrText")
        t.set(qn("xml:space"), "preserve")
        t.text = instr
        r2._r.append(t)
        r3 = p.add_run()
        e = OxmlElement("w:fldChar")
        e.set(qn("w:fldCharType"), "end")
        r3._r.append(e)

    # 쪽 번호: - N -
    fp = sec.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fp.add_run("- ")
    page_field(fp, "PAGE")
    fp.add_run(" -")

    # ---- 표지
    p = doc.add_paragraph()
    p.paragraph_format.tab_stops.add_tab_stop(Cm(16.0), WD_TAB_ALIGNMENT.RIGHT)
    r = p.add_run(meta.get("year", ""))
    set_font(r, BODY_FONT, 12, True)
    r.underline = True
    if meta.get("cohort"):
        r = p.add_run("\t" + meta["cohort"])
        set_font(r, BODY_FONT, 12, True)
    for _ in range(5):
        doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("팀 프로젝트 보고서")
    set_font(r, HEAD_FONT, 28, True)
    doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(meta.get("title", ""))
    set_font(r, HEAD_FONT, 24, True)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(meta.get("subtitle", ""))
    set_font(r, BODY_FONT, 11)
    for _ in range(3):
        doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(meta.get("team", ""))
    set_font(r, HEAD_FONT, 16, True)
    for _ in range(2):
        doc.add_paragraph()
    t = doc.add_table(rows=2, cols=2)
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for row, (k, v) in zip(
        t.rows,
        [("명단", meta.get("members", "")), ("담당교사 확인", "\u3000" * 10 + meta.get("teacher", ""))],
        strict=True,
    ):
        row.cells[0].width, row.cells[1].width = Cm(3.5), Cm(11)
        for cell, txt, bold in ((row.cells[0], k, True), (row.cells[1], v, False)):
            cp = cell.paragraphs[0]
            cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            cr = cp.add_run(txt)
            set_font(cr, BODY_FONT, 11, bold)
            cp.paragraph_format.space_before = cp.paragraph_format.space_after = Pt(6)
    for _ in range(6):
        doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(meta.get("school", ""))
    set_font(r, HEAD_FONT, 16, True)
    p.add_run().add_break(WD_BREAK.PAGE)

    # ---- 목차: Word 의 목차 필드(열 때 갱신) — 미리 채운 줄은 PDF 기준 쪽 번호
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("목  차")
    set_font(r, HEAD_FONT, 16, True)
    p.paragraph_format.space_after = Pt(18)
    first = doc.add_paragraph()
    rb = first.add_run()
    fb = OxmlElement("w:fldChar")
    fb.set(qn("w:fldCharType"), "begin")
    rb._r.append(fb)
    ri = first.add_run()
    it = OxmlElement("w:instrText")
    it.set(qn("xml:space"), "preserve")
    it.text = 'TOC \\o "1-2" \\h \\z \\u'
    ri._r.append(it)
    rs = first.add_run()
    fs = OxmlElement("w:fldChar")
    fs.set(qn("w:fldCharType"), "separate")
    rs._r.append(fs)
    entries = toc_entries(blocks)
    last = first
    for n, (lvl, text) in enumerate(entries):
        tp = first if n == 0 else doc.add_paragraph()
        tp.paragraph_format.tab_stops.add_tab_stop(Cm(16.0), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
        tp.paragraph_format.left_indent = Cm(0 if lvl == 1 else 0.8)
        tp.paragraph_format.space_after = Pt(2)
        tr = tp.add_run(f"{plain(text)}\t{toc_pages.get(plain(text), '')}")
        tr.bold = lvl == 1
        last = tp
    re_ = last.add_run()
    fe = OxmlElement("w:fldChar")
    fe.set(qn("w:fldCharType"), "end")
    re_._r.append(fe)
    # 열 때 필드를 갱신하라고 묻게 한다
    settings = doc.settings.element
    upd = OxmlElement("w:updateFields")
    upd.set(qn("w:val"), "true")
    insert_ordered(
        settings,
        upd,
        (
            "w:hdrShapeDefaults",
            "w:footnotePr",
            "w:endnotePr",
            "w:compat",
            "w:docVars",
            "w:rsids",
            "m:mathPr",
            "w:attachedSchema",
            "w:themeFontLang",
            "w:clrSchemeMapping",
            "w:doNotIncludeSubdocsInStats",
            "w:doNotAutoCompressPictures",
            "w:forceUpgrade",
            "w:captions",
            "w:readModeInkLockDown",
            "w:smartTagType",
            "w:schemaLibrary",
            "w:shapeDefaults",
            "w:doNotEmbedSmartTags",
            "w:decimalSymbol",
            "w:listSeparator",
        ),
    )

    # ---- 본문
    content_w = 16.0  # cm
    pending_caption_table: str | None = None
    first_h1 = True
    refs = False
    for b in blocks:
        if b.kind == "h1":
            hp = doc.add_paragraph(style="Heading 1")
            refs = b.text.startswith("부록 B")
            cont = b.text.startswith(("부록", "용어"))
            hp.paragraph_format.page_break_before = not cont
            if cont:
                hp.paragraph_format.space_before = Pt(24)
            add_runs(hp, b.text)
            first_h1 = False
        elif b.kind in ("h2", "h3", "h4"):
            hp = doc.add_paragraph(style=f"Heading {b.kind[1]}")
            add_runs(hp, b.text)
        elif b.kind == "p":
            pp = doc.add_paragraph()
            pp.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            pp.paragraph_format.first_line_indent = Cm(0.35)
            add_runs(pp, b.text)
        elif b.kind in ("ul", "ol"):
            for k, item in enumerate(b.items, 1):
                lp = doc.add_paragraph()
                lp.paragraph_format.left_indent = Cm(0.9)
                lp.paragraph_format.first_line_indent = Cm(-0.45)
                lp.paragraph_format.space_after = Pt(2)
                lp.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                small = 8.5 if refs else None
                if refs:
                    lp.paragraph_format.line_spacing = 1.25
                r0 = lp.add_run(f"{k}. " if b.kind == "ol" else "- ")
                if small:
                    r0.font.size = Pt(small)
                add_runs(lp, item, size=small)
        elif b.kind in ("quote", "memo"):
            qp = doc.add_paragraph()
            qp.paragraph_format.left_indent = Cm(0.8)
            qp.paragraph_format.right_indent = Cm(0.8)
            shd = OxmlElement("w:shd")
            shd.set(qn("w:val"), "clear")
            shd.set(qn("w:fill"), "FFF6C8" if b.kind == "memo" else "F2F4F7")
            insert_ordered(qp._p.get_or_add_pPr(), shd, PPR_AFTER_SHD)
            for n, qline in enumerate(b.text.split("\n")):
                if n:
                    qp.add_run().add_break()
                add_runs(qp, qline, size=10)
            if b.kind == "memo":
                for r in qp.runs:
                    r.font.highlight_color = WD_COLOR_INDEX.YELLOW
        elif b.kind == "code":
            cp = doc.add_paragraph()
            r = cp.add_run(b.text)
            set_font(r, CODE_FONT, 8.5)
        elif b.kind == "img":
            path = (HERE / b.src).resolve()
            w, h = image_size(path)
            max_w, max_h = (13.0, 15.0) if Path(b.src).name.startswith("scr-") else (15.5, 16.0)
            width = min(max_w, max_h * w / h)
            ip = doc.add_paragraph()
            ip.alignment = WD_ALIGN_PARAGRAPH.CENTER
            ip.paragraph_format.keep_with_next = True
            ip.paragraph_format.space_before = Pt(6)
            ip.add_run().add_picture(str(path), width=Cm(width))
        elif b.kind == "caption":
            if b.text.startswith("표"):
                pending_caption_table = b.text
                continue
            cp = doc.add_paragraph()
            cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            cp.paragraph_format.space_after = Pt(10)
            r = cp.add_run(b.text)
            set_font(r, HEAD_FONT, 9.5, True)
        elif b.kind == "table":
            if pending_caption_table:
                cp = doc.add_paragraph()
                cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                cp.paragraph_format.keep_with_next = True
                cp.paragraph_format.space_before = Pt(6)
                r = cp.add_run(pending_caption_table)
                set_font(r, HEAD_FONT, 9.5, True)
                pending_caption_table = None
            rows = b.rows
            ncol = len(rows[0])
            tb = doc.add_table(rows=len(rows), cols=ncol)
            tb.style = "Table Grid"
            tb.alignment = WD_TABLE_ALIGNMENT.CENTER
            widths = column_widths(rows, content_w)
            for ri_, row in enumerate(rows):
                for ci, cell_text in enumerate(row[:ncol]):
                    cell = tb.rows[ri_].cells[ci]
                    cell.width = Cm(widths[ci])
                    cp = cell.paragraphs[0]
                    cp.paragraph_format.line_spacing = 1.25
                    cp.paragraph_format.space_after = Pt(0)
                    add_runs(cp, cell_text, size=9, bold=ri_ == 0)
                    if ri_ == 0:
                        shd = OxmlElement("w:shd")
                        shd.set(qn("w:val"), "clear")
                        shd.set(qn("w:fill"), "E7EBF0")
                        cell._tc.get_or_add_tcPr().append(shd)
            # 머리글 행 반복
            trpr = tb.rows[0]._tr.get_or_add_trPr()
            th = OxmlElement("w:tblHeader")
            th.set(qn("w:val"), "true")
            trpr.append(th)
            doc.add_paragraph().paragraph_format.space_after = Pt(2)
    del first_h1, WD_SECTION
    doc.core_properties.title = f"{meta.get('title', '')} 프로젝트 보고서"
    doc.core_properties.author = meta.get("team", "")
    doc.save(out)
    print("docx →", out)


def column_widths(rows: list[list[str]], total: float) -> list[float]:
    n = len(rows[0])
    lens = [0.0] * n
    for row in rows:
        for i, c in enumerate(row[:n]):
            lens[i] = max(lens[i], min(len(plain(c)), 60))
    lens = [max(x, 4) ** 0.8 for x in lens]
    s = sum(lens)
    return [max(1.6, total * x / s) for x in lens]


def image_size(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    # JPEG: SOF 마커에서 크기
    i = 2
    while i < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xC0, 0xC1, 0xC2):
            return int.from_bytes(data[i + 7 : i + 9], "big"), int.from_bytes(data[i + 5 : i + 7], "big")
        i += 2 + int.from_bytes(data[i + 2 : i + 4], "big")
    raise ValueError(path)


# --------------------------------------------------------------------------- HTML → PDF


CSS = """
@page { size: A4; margin: 20mm 20mm 18mm 20mm; }
:root { --ink:#16202c; --muted:#5b6675; --rule:#c9d1db; --head:#e9edf2; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body {
  font-family: "Noto Serif KR", "AppleMyungjo", serif;
  font-size: 10pt;
  line-height: 1.62;
  color: var(--ink);
  background:#fff;
  margin:0;
}
h1,h2,h3,h4,.cover,.caption,th,.toc {
  font-family: "Noto Sans KR", "Apple SD Gothic Neo", sans-serif;
}
h1 {
  font-size: 16pt;
  break-before: page;
  margin: 0 0 14pt;
  padding-bottom: 6pt;
  border-bottom: 2px solid var(--ink);
}
h2 { font-size: 13.2pt; margin: 18pt 0 8pt; break-after: avoid; }
h3 { font-size: 11.4pt; margin: 14pt 0 6pt; break-after: avoid; }
h4 { font-size: 10.6pt; margin: 10pt 0 4pt; break-after: avoid; }
p { margin: 0 0 6pt; text-align: justify; text-indent: 0.6em; orphans: 3; widows: 3; }
ul, ol { margin: 2pt 0 8pt 1.2em; padding-left: 0.6em; }
li { margin: 0 0 3pt; text-align: justify; }
code {
  font-family: "D2Coding", "Menlo", monospace;
  font-size: 0.86em;
  color:#2c3a66;
  background:#f1f3f7;
  padding: 0 2px;
  border-radius: 2px;
}
figure { margin: 10pt 0 12pt; text-align: center; break-inside: avoid; }
figure img { max-width: 100%; max-height: 118mm; height: auto; }
figure.scr img { width: 64%; max-height: none; }
figure.tall img { max-height: 112mm; }
.caption {
  font-size: 9.4pt;
  font-weight: 700;
  text-align: center;
  margin: 4pt 0 0;
  color: var(--ink);
  text-indent:0;
}
.tcap { break-after: avoid; margin-top: 10pt; margin-bottom: 4pt; }
table {
  width: 100%;
  border-collapse: collapse;
  margin: 0 0 10pt;
  font-size: 8.6pt;
  line-height: 1.42;
}
thead { display: table-header-group; }
th, td { border: 1px solid var(--rule); padding: 4pt 5pt; vertical-align: top; text-align: left; }
th { background: var(--head); font-weight: 700; }
tr { break-inside: avoid; }
blockquote {
  margin: 8pt 1.2em;
  padding: 6pt 10pt;
  background: #f2f4f7;
  border-left: 3px solid #8a97a8;
  font-size: 10pt;
}
blockquote p { text-indent: 0; margin: 0; }
.cover { height: 255mm; position: relative; text-align: center; }
.cover .year { display: flex; justify-content: space-between; font-weight: 700; font-size: 12pt; }
.cover .year span:first-child { text-decoration: underline; }
.cover .kind { margin-top: 52mm; font-size: 28pt; font-weight: 800; letter-spacing: 0.06em; }
.cover .title { margin-top: 16mm; font-size: 30pt; font-weight: 800; }
.cover .subtitle {
  margin: 4mm auto 0;
  font-size: 11pt;
  color: var(--muted);
  max-width: 140mm;
  font-family: "Noto Serif KR", serif;
}
.cover .team { margin-top: 22mm; font-size: 16pt; font-weight: 700; }
.cover table { width: 140mm; margin: 12mm auto 0; font-size: 11pt; }
.cover td { text-align: center; padding: 8pt; border: 1px solid #333; }
.cover td.k { font-weight: 700; width: 36mm; }
.cover .school { position: absolute; bottom: 0; width: 100%; font-size: 16pt; font-weight: 800; }
.toc-page { break-before: page; }
h1.cont { break-before: auto; margin-top: 22pt; }
.refs p, .refs li { font-size: 8.6pt; line-height: 1.45; text-indent: 0; }
.refs h4 { font-size: 9.4pt; margin: 8pt 0 2pt; }
.toc-title {
  text-align: center;
  font-size: 17pt;
  font-weight: 800;
  letter-spacing: 0.4em;
  margin: 0 0 16pt;
  border: 0;
  font-family: "Noto Sans KR", sans-serif;
}
.toc { list-style: none; margin: 0; padding: 0; font-size: 10.6pt; }
.toc li { display: flex; align-items: baseline; margin: 0 0 5pt; }
.toc li.l1 { font-weight: 700; margin-top: 9pt; }
.toc li.l2 { padding-left: 1.6em; }
.toc .dots { flex: 1; border-bottom: 1px dotted #888; margin: 0 6pt; transform: translateY(-3pt); }
"""


def inline_html(text: str) -> str:
    out = []
    for kind, t in spans(text):
        e = html.escape(t)
        out.append(
            {"t": e, "b": f"<strong>{e}</strong>", "c": f"<code>{e}</code>", "a": e, "i": f"<em>{e}</em>"}[
                kind
            ]
        )
    return "".join(out)


def build_html(meta: dict[str, str], blocks: list[Block], toc_pages: dict[str, int]) -> str:
    parts = [
        "<!doctype html><html lang='ko'><head><meta charset='utf-8'>",
        "<link rel='preconnect' href='https://fonts.googleapis.com'>",
        "<link rel='stylesheet' href='https://fonts.googleapis.com/css2?"
        "family=Noto+Sans+KR:wght@400;700;800&family=Noto+Serif+KR:wght@400;700&display=block'>",
        f"<title>{html.escape(meta.get('title', ''))} 프로젝트 보고서</title>",
        f"<style>{CSS}</style></head><body>",
        "<section class='cover'>",
        f"<div class='year'><span>{html.escape(meta.get('year', ''))}</span>"
        f"<span class='cohort'>{html.escape(meta.get('cohort', ''))}</span></div>",
        "<div class='kind'>팀 프로젝트 보고서</div>",
        f"<div class='title'>{html.escape(meta.get('title', ''))}</div>",
        f"<div class='subtitle'>{html.escape(meta.get('subtitle', ''))}</div>",
        f"<div class='team'>{html.escape(meta.get('team', ''))}</div>",
        "<table>",
        f"<tr><td class='k'>명단</td><td>{html.escape(meta.get('members', ''))}</td></tr>",
        f"<tr><td class='k'>담당교사 확인</td><td style='text-align:right;padding-right:16mm'>"
        f"{html.escape(meta.get('teacher', ''))}</td></tr>",
        "</table>",
        f"<div class='school'>{html.escape(meta.get('school', ''))}</div>",
        "</section>",
        "<section class='toc-page'><div class='toc-title'>목차</div><ul class='toc'>",
    ]
    for lvl, text in toc_entries(blocks):
        pg = toc_pages.get(plain(text), "")
        parts.append(
            f"<li class='l{lvl}'><span>{inline_html(text)}</span>"
            f"<span class='dots'></span><span>{pg}</span></li>"
        )
    parts.append("</ul></section>")
    pending_tcap = None
    in_refs = False
    i = 0
    while i < len(blocks):
        b = blocks[i]
        if b.kind in ("h1", "h2", "h3", "h4"):
            cls = ""
            if b.kind == "h1" and b.text.startswith(("부록", "용어")):
                cls = " class='cont'"
            if b.kind == "h1" and b.text.startswith("부록 B"):
                parts.append("<div class='refs'>")
                in_refs = True
            parts.append(f"<{b.kind}{cls}>{inline_html(b.text)}</{b.kind}>")
        elif b.kind == "p":
            parts.append(f"<p>{inline_html(b.text)}</p>")
        elif b.kind in ("ul", "ol"):
            parts.append(
                f"<{b.kind}>" + "".join(f"<li>{inline_html(x)}</li>" for x in b.items) + f"</{b.kind}>"
            )
        elif b.kind == "quote":
            parts.append(f"<blockquote><p>{inline_html(b.text).replace(chr(10), '<br>')}</p></blockquote>")
        elif b.kind == "memo":
            pass  # PDF 에서는 작성 메모를 뺀다
        elif b.kind == "code":
            parts.append(f"<pre><code>{html.escape(b.text)}</code></pre>")
        elif b.kind == "img":
            cap = ""
            if (
                i + 1 < len(blocks)
                and blocks[i + 1].kind == "caption"
                and blocks[i + 1].text.startswith("그림")
            ):
                cap = f"<figcaption class='caption'>{inline_html(blocks[i + 1].text)}</figcaption>"
                i += 1
            src = (HERE / b.src).resolve().as_uri()
            cls = (
                "scr"
                if Path(b.src).name.startswith("scr-")
                else ("tall" if image_size(HERE / b.src)[1] > 1.4 * image_size(HERE / b.src)[0] else "")
            )
            parts.append(f"<figure class='{cls}'><img src='{src}' alt='{html.escape(b.text)}'>{cap}</figure>")
        elif b.kind == "caption":
            if b.text.startswith("표"):
                pending_tcap = b.text
            else:
                parts.append(f"<div class='caption'>{inline_html(b.text)}</div>")
        elif b.kind == "table":
            if pending_tcap:
                parts.append(f"<div class='caption tcap'>{inline_html(pending_tcap)}</div>")
                pending_tcap = None
            head, *body = b.rows
            parts.append(
                "<table><thead><tr>"
                + "".join(f"<th>{inline_html(c)}</th>" for c in head)
                + "</tr></thead><tbody>"
            )
            for row in body:
                parts.append("<tr>" + "".join(f"<td>{inline_html(c)}</td>" for c in row) + "</tr>")
            parts.append("</tbody></table>")
        i += 1
    if in_refs:
        parts.append("</div>")
    parts.append("</body></html>")
    return "\n".join(parts)


FOOTER = (
    "<div style='font-size:9px;width:100%;text-align:center;font-family:sans-serif;color:#333'>"
    "- <span class='pageNumber'></span> -</div>"
)


def render_pdf(html_text: str, out: Path) -> None:
    from playwright.sync_api import sync_playwright

    tmp = out.with_suffix(".html")
    tmp.write_text(html_text, encoding="utf-8")
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.goto(tmp.as_uri(), wait_until="networkidle")
        page.evaluate("document.fonts.ready")
        page.pdf(
            path=str(out),
            format="A4",
            print_background=True,
            display_header_footer=True,
            header_template="<div></div>",
            footer_template=FOOTER,
            margin={"top": "20mm", "bottom": "18mm", "left": "20mm", "right": "20mm"},
            prefer_css_page_size=True,
        )
        browser.close()
    tmp.unlink()


def find_pages(pdf: Path, blocks: list[Block]) -> dict[str, int]:
    from pypdf import PdfReader

    reader = PdfReader(str(pdf))
    texts = [re.sub(r"\s+", "", p.extract_text() or "") for p in reader.pages]
    found: dict[str, int] = {}
    start = 2  # 표지 · 목차 다음부터 찾는다
    for _, text in toc_entries(blocks):
        key = re.sub(r"\s+", "", plain(text))
        for n in range(start, len(texts)):
            if key in texts[n]:
                found[plain(text)] = n + 1
                start = n
                break
    return found


def to_plain(text: str) -> str:
    """인라인 마크다운을 걷어 낸 평문(굵게 · 코드 · 기울임 · 링크)."""
    return re.sub(r"\s+", " ", plain(text)).strip()


def plain_lines(meta: dict[str, str], blocks: list[Block]) -> list[str]:
    """HWP 편집기에 붙여 넣을 평문 줄. 문단 사이는 빈 줄 하나, 표는 탭으로 나눈 행."""
    out = [
        f"{meta.get('year', '')} {meta.get('cohort', '')}".strip(),
        "팀 프로젝트 보고서",
        f"{meta.get('title', '')} — {meta.get('subtitle', '')}",
        f"팀명 {meta.get('team', '')}",
        f"명단 {meta.get('members', '')}",
        f"담당교사 확인 {meta.get('teacher', '')}",
        meta.get("school", ""),
        "",
    ]
    i = 0
    while i < len(blocks):
        b = blocks[i]
        if b.kind in ("h1", "h2", "h3", "h4", "p"):
            out += [to_plain(b.text), ""]
        elif b.kind == "quote":
            out += [to_plain(x) for x in b.text.split("\n")] + [""]
        elif b.kind in ("ul", "ol"):
            out += [
                ("• " if b.kind == "ul" else f"{k}. ") + to_plain(x) for k, x in enumerate(b.items, 1)
            ] + [""]
        elif b.kind == "img":
            cap = to_plain(b.text)
            if i + 1 < len(blocks) and blocks[i + 1].kind == "caption":
                cap = to_plain(blocks[i + 1].text)
                i += 1
            out += [f"[{cap} — {b.src}]", ""]
        elif b.kind == "caption":
            out.append(to_plain(b.text))  # 표 캡션 — 바로 다음에 표가 온다
        elif b.kind == "table":
            out += ["\t".join(to_plain(c) for c in row) for row in b.rows] + [""]
        i += 1
    while out and not out[-1]:
        out.pop()
    return out


def build_plain(meta: dict[str, str], blocks: list[Block], out: Path) -> None:
    text = "\n".join(plain_lines(meta, blocks)) + "\n"
    out.write_text(text, encoding="utf-8")
    print("plain →", out, f"({len(text.encode('utf-8')):,}바이트)")


def sync_mermaid() -> None:
    """report.md 안의 Mermaid 원본(<details>)을 diagrams/*.mmd 와 똑같이 맞춘다."""
    text = SRC.read_text(encoding="utf-8")

    def fill(m: re.Match[str]) -> str:
        name = m.group(1)
        code = (HERE / "diagrams" / f"{name}.mmd").read_text(encoding="utf-8").rstrip()
        return (
            f"<details><summary>Mermaid 원본 (<code>diagrams/{name}.mmd</code>)</summary>\n\n"
            f"```mermaid\n{code}\n```\n\n</details>"
        )

    new = re.sub(
        r"<details><summary>Mermaid 원본 \(<code>diagrams/([\w-]+)\.mmd</code>\)</summary>.*?</details>",
        fill,
        text,
        flags=re.S,
    )
    if new != text:
        SRC.write_text(new, encoding="utf-8")
        print("report.md 의 Mermaid 원본을 diagrams/ 와 맞췄다")


def main() -> None:
    what = sys.argv[1:] or ["docx", "pdf", "plain"]
    sync_mermaid()
    meta, blocks = parse(SRC)
    toc_pages: dict[str, int] = {}
    pdf = HERE / "report.pdf"
    if "pdf" in what:
        # 1차: 쪽 번호 없이 찍어 제목이 놓인 쪽을 찾고, 2차: 목차에 쪽 번호를 넣어 다시 찍는다
        render_pdf(build_html(meta, blocks, {}), pdf)
        toc_pages = find_pages(pdf, blocks)
        render_pdf(build_html(meta, blocks, toc_pages), pdf)
        from pypdf import PdfReader

        print("pdf →", pdf, f"({len(PdfReader(str(pdf)).pages)}쪽)")
        missing = [t for _, t in toc_entries(blocks) if plain(t) not in toc_pages]
        if missing:
            print("목차 쪽 번호를 못 찾은 제목:", missing)
    elif pdf.exists():
        toc_pages = find_pages(pdf, blocks)
    if "docx" in what:
        build_docx(meta, blocks, HERE / "report.docx", toc_pages)
    if "plain" in what:
        build_plain(meta, blocks, HERE / "report-plain.txt")


if __name__ == "__main__":
    main()
