"""이전 보고서 활용: 계획 이월 확인, 수기 수정 보존, 버전 저장."""
import json
import re
from pathlib import Path

from docx import Document

from .rules import to_date

TAG = re.compile(r"\s*\[근거:\s*([^\]]+)\]\s*$")
SKIP = re.compile(r"^(없음|외 \d+건.*)$")


def shown(entry: dict) -> str:
    return f"{entry['text']} [근거: {entry['source']}]" if entry.get("source") else entry["text"]


def stem(report: dict) -> str:
    return f"report_{report['kind']}_{report['label']}"


def versions(out: Path, name: str):
    found = []
    for path in out.glob(f"{name}*.docx"):
        m = re.fullmatch(rf"{re.escape(name)}(?:_R(\d+))?", path.stem)
        if m:
            found.append((int(m[1] or 0), path))
    return [path for _, path in sorted(found)]


def next_path(out: Path, name: str) -> Path:
    existing = versions(out, name)
    if not existing:
        return out / f"{name}.docx"
    m = re.search(r"_R(\d+)$", existing[-1].stem)
    return out / f"{name}_R{int(m[1]) + 1 if m else 1:02d}.docx"


def _lines(cell):
    for paragraph in cell.paragraphs:
        text = paragraph.text.strip().removeprefix("- ").strip()
        if text and not SKIP.match(text):
            yield text


def read_cells(path: Path) -> dict:
    """보고서 DOCX의 핵심 사항·과제별 표를 {(영역, 이름): [줄]}로 읽는다."""
    cells = {}
    for table in Document(path).tables:
        head = [c.text.strip() for c in table.rows[0].cells]
        if head[:2] == ["구분", "내용"]:
            for row in table.rows[1:]:
                cells[("highlights", row.cells[0].text.strip())] = list(_lines(row.cells[1]))
        elif head[:2] == ["과제", "담당"]:
            for row in table.rows[1:]:
                name = row.cells[0].text.strip()
                cells[("done", name)] = list(_lines(row.cells[2]))
                cells[("next", name)] = list(_lines(row.cells[3]))
    return cells


def _targets(report: dict) -> dict:
    result = {("highlights", k): v for k, v in report["highlights"].items()}
    for name, row in report["projects"].items():
        result[("done", name)] = row["done"]
        result[("next", name)] = row["next"]
    return result


def generated(report: dict) -> list:
    return sorted({shown(e) for entries in _targets(report).values() for e in entries})


def merge_manual(report: dict, out: Path):
    """같은 기간의 최신본에서 사람이 추가·수정한 줄을 새 초안에 옮긴다."""
    existing = versions(out, stem(report))
    if not existing:
        return [], None
    latest = existing[-1]
    sidecar = latest.with_suffix(".json")
    machine = set(json.loads(sidecar.read_text(encoding="utf-8"))["generated"]) if sidecar.exists() else None
    targets, kept = _targets(report), []
    for key, lines in read_cells(latest).items():
        for text in lines:
            tag = TAG.search(text)
            is_machine = text in machine if machine is not None else bool(tag)
            if is_machine:
                continue
            if key not in targets:
                if key[0] == "highlights":
                    continue
                report["projects"][key[1]] = {"owner": "", "done": [], "next": []}
                targets = _targets(report)
            entries = targets[key]
            if tag:   # 고친 줄이 자동 생성 줄보다 우선
                entries[:] = [e for e in entries if e.get("source") != tag[1]]
            entry = {"text": TAG.sub("", text), "source": tag[1] if tag else "", "manual": True}
            if all(shown(e) != shown(entry) for e in entries):
                entries.insert(0, entry)
                kept.append(shown(entry))
    return kept, latest


def _words(text: str) -> set:
    text = TAG.sub("", text)
    text = re.sub(r"^\[[^\]]+\]|\([^)]*\)", " ", text)
    return {w[:2] for w in re.findall(r"[가-힣A-Za-z0-9]{2,}", text)}


def check_carryover(report: dict, previous: Path, items, start, end):
    """지난 보고서의 '계획'이 이번 기간 기록에 없으면 확인 필요로 표시."""
    current = {}
    for item in items:
        if start <= item.day <= end:
            current.setdefault(item.project, []).append(_words(item.text))
    for (area, project), lines in read_cells(previous).items():
        if area != "next":
            continue
        for text in lines:
            due = re.search(r"\(~(\d{2})/(\d{2})\)", text)
            if due and (to_date(due[1], due[2], end) or end) > end:
                continue   # 아직 기한 전인 계획은 누락이 아니다
            words = _words(text)
            matched = any(len(words & other) >= min(2, len(words)) for other in current.get(project, []))
            if words and not matched:
                report["checks"].append(
                    {"text": f"지난 보고 계획의 후속 기록 없음: {TAG.sub('', text)}", "source": previous.name})


def changes(report: dict, latest, kept) -> str:
    out = [f"# 변경 요약 ({report['label']})", ""]
    if latest:
        old = {t for lines in read_cells(latest).values() for t in lines}
        added = [t for t in generated(report) if t not in old]
        out += [f"- 기준 파일: {latest.name}", f"- 새로 반영한 줄: {len(added)}건"]
        out += [f"  - {t}" for t in added]
    else:
        out.append("- 해당 기간의 첫 번째 초안")
    out += [f"- 보존한 수기 줄: {len(kept)}건"] + [f"  - {t}" for t in kept]
    out += ["", "## 마감 임박"] + [f"- {shown(e)}" for e in report["highlights"]["마감 임박"]]
    out += ["", "## 확인 필요"] + [f"- {shown(e)}" for e in report["checks"]]
    return "\n".join(out) + "\n"
