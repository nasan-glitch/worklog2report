import shutil
from datetime import date
from pathlib import Path

import pytest
from docx import Document

from worklog2report import history, llm
from worklog2report.cli import main
from worklog2report.collect import collect
from worklog2report.normalize import mask
from worklog2report.report import build, monthly, weekly
from worklog2report.rules import classify, parse_body

ROOT = Path(__file__).resolve().parents[1]
DATA, CONFIG = ROOT / "sample_data", ROOT / "config.yaml"


def make(period):
    items, warnings = collect(DATA, {"중장": "출장", "중빙": "증빙"})
    return build(items, period, {}, warnings)


@pytest.mark.parametrize("text, expected", [
    ("비행시험 계획서 제출 완료", "done"),   # '계획' 때문에 계획으로 분류되던 버그
    ("결과보고서 제출 예정", "plan"),
    ("시험 미완료", "risk"),
    ("부품 납품 지연", "risk"),
    ("설계 검토 회의 진행", "progress"),
])
def test_classify(text, expected):
    assert classify(text) == expected


def test_due_change_and_key():
    parsed = parse_body("서류 #정산 12/04 → 12/11 변경", date(2026, 11, 30))
    assert parsed["key"] == "정산" and parsed["due"] == date(2026, 12, 11) and parsed["changed"]
    assert "#" not in parsed["text"]


def test_due_not_duplicated_and_year_rollover():
    parsed = parse_body("보고서 작성 (~01/08)", date(2026, 12, 28))
    assert parsed["due"] == date(2027, 1, 8) and parsed["text"] == "보고서 작성"


def test_mask():
    assert mask("010-1234-5678 a@b.co.kr") == "[전화번호] [이메일]"


def test_periods():
    week = weekly(date(2026, 12, 2))
    assert (week.start, week.end, week.label) == (date(2026, 11, 30), date(2026, 12, 6), "2026-W49")
    assert monthly("2026-12").next_end == date(2027, 1, 31)


def test_weekly_sample():
    report = make(weekly(date(2026, 11, 30)))
    assert any("진동시험 완료" in e["text"] for e in report["highlights"]["주요 성과"])
    assert any("마감일 불일치" in e["text"] for e in report["checks"])
    assert all(e["source"] for entries in report["highlights"].values() for e in entries)


def run(out):
    assert main(["weekly", "--date", "2026-11-30", "--input", str(DATA),
                 "--config", str(CONFIG), "--out", str(out)]) == 0


def test_manual_lines_survive_and_files_are_versioned(tmp_path):
    run(tmp_path)
    first = tmp_path / "report_weekly_2026-W49.docx"
    document = Document(first)
    cell = document.tables[0].rows[1].cells[1]   # 주요 성과
    cell.add_paragraph("- [공통] 담당자가 직접 추가한 줄")
    document.save(first)
    before = first.read_bytes()
    run(tmp_path)
    second = tmp_path / "report_weekly_2026-W49_R01.docx"
    assert first.read_bytes() == before        # 기존 파일은 덮어쓰지 않음
    assert "[공통] 담당자가 직접 추가한 줄" in history.read_cells(second)[("highlights", "주요 성과")]
    run(tmp_path)                              # 다시 실행해도 보존
    third = history.read_cells(tmp_path / "report_weekly_2026-W49_R02.docx")
    assert third[("highlights", "주요 성과")].count("[공통] 담당자가 직접 추가한 줄") == 1


def test_llm_output_is_rejected_when_numbers_change():
    report = make(weekly(date(2026, 11, 30)))
    count = len(report["highlights"]["주요 성과"])
    original = [e["text"] for e in report["highlights"]["주요 성과"]]
    accepted, rejected = llm.polish(report, caller=lambda texts: [t + " 99%" for t in texts])
    assert (accepted, rejected) == (0, count)
    assert [e["text"] for e in report["highlights"]["주요 성과"]] == original


def test_missing_input_folder(tmp_path):
    assert main(["weekly", "--date", "2026-11-30", "--input", str(tmp_path / "none"),
                 "--config", str(CONFIG), "--out", str(tmp_path)]) == 1
