"""규칙 기반 판정: 태그, 날짜, 상태."""
import re
from datetime import date

TAGS = {"성과": "done", "완료": "done", "진행": "progress", "예정": "plan", "리스크": "risk"}
RISK = re.compile(r"지연|불가|반려|오류|초과|미확정|미완료|미통과|미납|부족|결함|실패|중단|못\s")
PLAN = re.compile(r"예정|계획|하겠|필요|준비")
DONE = re.compile(r"완료|통과|확정|승인|체결|선정|납품|제출|합격|등록|배포|발행")
MD = r"(\d{1,2})/(\d{1,2})"


def to_date(month, day, base: date):
    """'MM/DD'에 연도를 붙인다. 연말·연초를 넘는 경우를 보정."""
    year = base.year
    if int(month) - base.month < -6:
        year += 1
    elif int(month) - base.month > 6:
        year -= 1
    try:
        return date(year, int(month), int(day))
    except ValueError:
        return None


def parse_body(body: str, base: date) -> dict:
    out = {"coop": "", "event": None, "note": False, "due": None, "changed": False, "key": ""}
    status = ""

    if m := re.search(r"(?<!\S)#(\S+)\s*", body):
        out["key"], body = m[1], (body[:m.start()] + body[m.end():])

    def take(pattern):
        nonlocal body
        found = re.search(pattern, body)
        if found:
            body = (body[:found.start()] + body[found.end():]).strip()
        return found

    if m := take(r"\(협조\s*:\s*([^)]+)\)"):
        out["coop"] = m.group(1).strip()
    if m := take(rf"\(일정\s*:\s*{MD}\)"):
        out["event"] = to_date(m[1], m[2], base)
    if take(r"\(특이\)"):
        out["note"] = True
    if m := take(r"\((성과|완료|진행|예정|리스크)\)"):
        status = TAGS[m[1]]

    # 마감일: 변경 표기(→)가 있으면 뒤 날짜가 우선
    if m := re.search(rf"{MD}\s*(?:→|->)\s*{MD}", body):
        out["due"], out["changed"] = to_date(m[3], m[4], base), True
    elif m := re.search(rf"(?:~|마감\s*|기한\s*){MD}", body):
        out["due"] = to_date(m[1], m[2], base)
        out["changed"] = bool(re.search(r"변경|연기|조정", body))

    # 마감일은 따로 표시하므로 본문의 (~MM/DD)는 제거
    out["text"] = re.sub(rf"\s*\(~\s*{MD}\)", "", body).strip()
    out["status"] = status or classify(out["text"], has_due=out["due"] is not None)
    return out


def classify(text: str, has_due: bool = False) -> str:
    """리스크 우선. 계획·완료 표현이 함께 있으면 문장 뒤쪽 표현을 따른다.

    '계획서 제출 완료'는 성과, '제출 예정'은 계획이다.
    """
    if RISK.search(text):
        return "risk"
    plan = max((m.start() for m in PLAN.finditer(text)), default=-1)
    done = max((m.start() for m in DONE.finditer(text)), default=-1)
    if plan > done:
        return "plan"
    if done >= 0:
        return "done"
    return "plan" if has_due else "progress"
