from dataclasses import dataclass
from datetime import date
from typing import Optional


@dataclass
class Item:
    day: date
    project: str
    text: str
    status: str               # done | progress | plan | risk
    source: str               # 파일명:줄번호
    owner: str = ""
    key: str = ""             # #키 : 같은 업무를 날짜를 넘어 연결
    due: Optional[date] = None
    changed: bool = False     # 일정 변경이 원문에 명시됨
    coop: str = ""            # 협조 대상
    event: Optional[date] = None
    note: bool = False        # (특이)
