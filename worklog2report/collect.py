"""입력 폴더에서 업무 기록 수집: 메모(.md/.txt), 진행 내역(.csv), 메일(.eml)."""
import csv
import re
from datetime import date
from email import policy
from email.parser import BytesParser
from email.utils import parsedate_to_datetime
from pathlib import Path

from .model import Item
from .normalize import normalize
from .rules import TAGS, parse_body, to_date

BULLET = re.compile(r"^\s*[-*]\s+(.*)$")
PROJECT = re.compile(r"^\[([^\]]+)\]\s*(.*)$")
FILE_DATE = re.compile(r"(\d{4})-?(\d{2})-?(\d{2})")


def collect(root: Path, replacements: dict, default_owner: str = ""):
    items, warnings = [], []
    if not root.is_dir():
        raise FileNotFoundError(f"입력 폴더가 없습니다: {root}")
    for path in sorted(root.rglob("*")):
        suffix = path.suffix.lower()
        if suffix in (".md", ".txt"):
            _memo(path, items, warnings, replacements, default_owner)
        elif suffix == ".csv":
            _table(path, items, warnings, replacements, default_owner)
        elif suffix == ".eml":
            _mail(path, items, warnings, replacements, default_owner)
    items.sort(key=lambda i: i.day)   # 안정 정렬: 같은 날은 파일·줄 순서 유지
    return items, warnings


def _item(day, line, source, owner, replacements):
    m = PROJECT.match(normalize(line, replacements))
    if not m:
        return None
    return Item(day=day, project=m[1].strip(), source=source, owner=owner,
                **parse_body(m[2], day))


def _memo(path, items, warnings, replacements, default_owner):
    found = FILE_DATE.search(path.stem)
    if not found:
        warnings.append(f"{path.name}: 파일명에 날짜가 없어 건너뜀")
        return
    day = date(*map(int, found.groups()))
    # memos/<담당자>/날짜.md 구조면 폴더 이름이 담당자
    owner = path.parent.name if path.parent.parent.name == "memos" else default_owner
    for number, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        m = BULLET.match(raw)
        if not m:
            continue
        item = _item(day, m[1], f"{path.name}:{number}", owner, replacements)
        if item:
            items.append(item)
        else:
            warnings.append(f"{path.name}:{number}: [과제] 표시가 없는 줄")


def _table(path, items, warnings, replacements, default_owner):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for number, row in enumerate(csv.DictReader(handle), 2):
            try:
                day = date.fromisoformat(row["date"].strip())
                project, task = row["project"].strip(), row["task"].strip()
            except (KeyError, ValueError, AttributeError):
                warnings.append(f"{path.name}:{number}: date/project/task 확인 필요")
                continue
            body = task + (f", {row['note'].strip()}" if (row.get("note") or "").strip() else "")
            if (row.get("key") or "").strip():
                body = f"#{row['key'].strip()} {body}"
            item = _item(day, f"[{project}] {body}", f"{path.name}:{number}",
                         (row.get("owner") or "").strip() or default_owner, replacements)
            status = (row.get("status") or "").strip()
            if status:
                item.status = "risk" if status == "지연" else TAGS.get(status, item.status)
            if (row.get("due") or "").strip():
                try:
                    item.due = date.fromisoformat(row["due"].strip())
                except ValueError:
                    warnings.append(f"{path.name}:{number}: 마감일 형식 오류")
            items.append(item)


def _mail(path, items, warnings, replacements, default_owner):
    message = BytesParser(policy=policy.default).parsebytes(path.read_bytes())
    try:
        day = parsedate_to_datetime(str(message["Date"])).date()
    except (TypeError, ValueError):
        warnings.append(f"{path.name}: 메일 날짜를 읽지 못함")
        return
    part = message.get_body(preferencelist=("plain",))
    lines = part.get_content().splitlines() if part else []
    found = []
    for number, raw in enumerate(lines, 1):
        m = BULLET.match(raw)
        if m and (item := _item(day, m[1], f"{path.name}:{number}", default_owner, replacements)):
            found.append(item)
    if not found:   # 본문에 항목이 없으면 제목을 사용
        item = _item(day, str(message["Subject"] or ""), f"{path.name}:제목",
                     default_owner, replacements)
        if item:
            found.append(item)
    items.extend(found)
