"""Markdown / DOCX 출력 (일반화한 보고 양식)."""
from datetime import date, timedelta
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor

from .history import shown

WEEKDAYS = "일월화수목금토"


def _short(period):
    start, end = map(date.fromisoformat, period)
    return f"{start:%m.%d}~{end:%m.%d}"


def titles(report, config):
    weekly = report["kind"] == "weekly"
    columns = config.get("columns", {}).get(report["kind"], {})
    return {
        "title": f"{report['label']} {'주간' if weekly else '월간'} 업무 보고서",
        "done": f"{columns.get('done', '금주 실적' if weekly else '당월 실적')} ({_short(report['period'])})",
        "next": f"{columns.get('next', '차주 계획' if weekly else '차월 계획')} ({_short(report['next_period'])})",
    }


def _bullets(entries, limit=None):
    if not entries:
        return ["없음"]
    lines = [f"- {shown(e)}" for e in entries[:limit]]
    if limit and len(entries) > limit:
        lines.append(f"- 외 {len(entries) - limit}건 (과제별 표 참조)")
    return lines


def _calendar(report):
    """직전 1주부터 5주. 각 칸은 (날짜, [일정], 보고기간 여부)."""
    start, end = map(date.fromisoformat, report["period"])
    anchor = start if report["kind"] == "weekly" else end
    first = anchor - timedelta(days=(anchor.weekday() + 1) % 7 + 7)
    weeks = []
    for week in range(5):
        days = [first + timedelta(days=week * 7 + i) for i in range(7)]
        weeks.append([(d, report["schedule"].get(d.isoformat(), []), start <= d <= end) for d in days])
    return weeks


def to_markdown(report, config) -> str:
    t, limit = titles(report, config), config.get("highlight_limit", 5)
    cell = lambda lines: "<br>".join(x.replace("|", "\\|") for x in lines)
    out = [f"# {t['title']}", "",
           f"- 소속: {config.get('team', '')} / 작성자: {config.get('author', '')}",
           f"- 보고 기간: {report['period'][0]} ~ {report['period'][1]}",
           "- 상태: **초안** (담당자 검토 필요)", "", "## 1. 핵심 사항", ""]
    for name, entries in report["highlights"].items():
        out += [f"### {name}", *_bullets(entries, limit), ""]
    out += ["## 2. 과제별 진행 현황", "", f"| 과제 | 담당 | {t['done']} | {t['next']} |", "|---|---|---|---|"]
    for name, row in report["projects"].items():
        out.append(f"| {name} | {row['owner']} | {cell(_bullets(row['done']))} | {cell(_bullets(row['next']))} |")
    out += ["", "## 3. 협조 요청", "", "| 과제 | 요청 내용 | 협조 대상 |", "|---|---|---|"]
    out += [f"| {c['project']} | {c['text']} | {c['to']} |" for c in report["coop"]] or ["| - | 없음 | - |"]
    out += ["", "## 4. 확인 필요", "", *_bullets(report["checks"]), "", "## 5. 일정표", "",
            "| " + " | ".join(WEEKDAYS) + " |", "|" + "---|" * 7]
    for week in _calendar(report):
        out.append("| " + " | ".join(
            cell([f"**{d:%m/%d}**" if inside else f"{d:%m/%d}", *events]) for d, events, inside in week) + " |")
    return "\n".join(out) + "\n"


def _shade(cell, color):
    element = OxmlElement("w:shd")
    element.set(qn("w:val"), "clear")
    element.set(qn("w:fill"), color)
    cell._tc.get_or_add_tcPr().append(element)


def _fill(cell, lines, size=9, bold=False):
    cell.text = ""
    for index, text in enumerate(lines):
        paragraph = cell.paragraphs[0] if index == 0 else cell.add_paragraph()
        paragraph.paragraph_format.space_after = Pt(1)
        body, tag, source = text.partition(" [근거:")
        run = paragraph.add_run(body)
        run.font.size, run.bold = Pt(size), bold
        if tag:   # 근거는 작고 흐리게
            small = paragraph.add_run(tag + source)
            small.font.size, small.font.color.rgb = Pt(7), RGBColor(0x70, 0x70, 0x70)


def _table(document, header, rows, widths):
    table = document.add_table(rows=1, cols=len(header))
    table.style, table.alignment = "Table Grid", WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    for cell, text in zip(table.rows[0].cells, header):
        _fill(cell, [text], bold=True)
        _shade(cell, "D9E2F3")
    repeat = OxmlElement("w:tblHeader")
    table.rows[0]._tr.get_or_add_trPr().append(repeat)
    for values in rows:
        row = table.add_row()
        row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))   # 행이 페이지에 걸리지 않게
        for cell, lines in zip(row.cells, values):
            _fill(cell, lines)
    for column, width in zip(table.columns, widths):
        column.width = Mm(width)
        for cell in column.cells:
            cell.width = Mm(width)
    return table


def to_docx(report, config, path: Path):
    t, limit = titles(report, config), config.get("highlight_limit", 5)
    document = Document()
    section = document.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width, section.page_height = Mm(297), Mm(210)
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(section, side, Mm(15))
    for name in ("Normal", "Title", "Heading 1"):
        style = document.styles[name]
        style.font.name = "맑은 고딕"
        fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
        for attribute in ("w:ascii", "w:hAnsi", "w:eastAsia"):
            fonts.set(qn(attribute), "맑은 고딕")
        for attribute in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme"):
            fonts.attrib.pop(qn(attribute), None)
    document.styles["Normal"].font.size = Pt(10)
    document.styles["Title"].font.size = Pt(18)

    document.add_heading(t["title"], 0)
    document.add_paragraph(
        f"소속: {config.get('team', '')}   작성자: {config.get('author', '')}   "
        f"보고 기간: {report['period'][0]} ~ {report['period'][1]}   상태: 초안(담당자 검토 필요)")

    document.add_heading("1. 핵심 사항", 1)
    _table(document, ["구분", "내용"],
           [[[name], _bullets(e, limit)] for name, e in report["highlights"].items()], [35, 232])
    document.add_heading("2. 과제별 진행 현황", 1)
    _table(document, ["과제", "담당", t["done"], t["next"]],
           [[[name], [row["owner"]], _bullets(row["done"]), _bullets(row["next"])]
            for name, row in report["projects"].items()], [28, 22, 112, 105])
    document.add_heading("3. 협조 요청", 1)
    _table(document, ["과제", "요청 내용", "협조 대상"],
           [[[c["project"]], [c["text"]], [c["to"]]] for c in report["coop"]] or [[["-"], ["없음"], ["-"]]],
           [35, 187, 45])
    document.add_heading("4. 확인 필요", 1)
    for text in _bullets(report["checks"]):
        document.add_paragraph(text)
    document.add_heading("5. 일정표", 1)
    weeks = _calendar(report)
    table = _table(document, list(WEEKDAYS),
                   [[[f"{d:%m/%d}", *events] for d, events, _ in week] for week in weeks], [38] * 7)
    for row, week in zip(table.rows[1:], weeks):
        for cell, (_, _, inside) in zip(row.cells, week):
            if inside:
                _shade(cell, "FFF2CC")
    document.save(path)
