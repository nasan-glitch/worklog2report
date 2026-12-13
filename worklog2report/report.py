"""수집한 항목을 보고서 구조로 정리."""
from collections import OrderedDict
from dataclasses import dataclass
from datetime import date, timedelta


@dataclass
class Period:
    kind: str          # weekly | monthly
    start: date
    end: date
    next_start: date
    next_end: date

    @property
    def label(self):
        if self.kind == "weekly":
            year, week, _ = self.start.isocalendar()
            return f"{year}-W{week:02d}"
        return f"{self.start:%Y-%m}"

    def previous(self):
        if self.kind == "weekly":
            return weekly(self.start - timedelta(days=7))
        last = self.start - timedelta(days=1)
        return monthly(f"{last:%Y-%m}")


def weekly(any_day: date) -> Period:
    start = any_day - timedelta(days=any_day.weekday())
    end = start + timedelta(days=6)
    return Period("weekly", start, end, end + timedelta(days=1), end + timedelta(days=7))


def monthly(text: str) -> Period:
    year, month = map(int, text.split("-"))
    start = date(year, month, 1)
    next_start = date(year + month // 12, month % 12 + 1, 1)
    after = date(next_start.year + next_start.month // 12, next_start.month % 12 + 1, 1)
    return Period("monthly", start, next_start - timedelta(days=1),
                  next_start, after - timedelta(days=1))


def line(item, day=None, extra=""):
    shown = day or item.day
    return {"text": f"[{item.project}] {item.text} ({extra}{shown:%m/%d})", "source": item.source}


def group(items):
    groups = OrderedDict()
    for number, item in enumerate(items):
        key = (item.project, item.key) if item.key else (item.project, f"__{number}")
        groups.setdefault(key, []).append(item)
    return groups


def build(items, period: Period, config: dict, warnings=()):
    items = [i for i in items if i.day <= period.end]
    highlights = {"주요 성과": [], "마감 임박": [], "리스크·의사결정": [], "특이사항": []}
    projects, coop, checks, schedule = OrderedDict(), [], [], {}
    for name in config.get("projects", []):
        projects[name] = {"owners": [], "done": [], "next": []}

    for history in group(items).values():
        last = history[-1]
        current = [i for i in history if i.day >= period.start]
        dues = [i for i in history if i.due]
        due = dues[-1].due if dues else None
        open_ = last.status != "done"
        # 이번 기간 기록이 없어도 마감이 남은 미완료 업무는 이월
        if not current and not (open_ and due):
            continue

        values = {i.due for i in dues}
        if len(values) > 1 and not any(i.changed for i in dues[1:]):
            shown = ", ".join(f"{i.due:%m/%d}({i.source})" for i in dues)
            checks.append({"text": f"[{last.project}] 마감일 불일치: {shown}", "source": last.source})
        if open_ and due and due <= period.end:
            checks.append(line(last, due, "기한 경과, 마감 "))

        row = projects.setdefault(last.project, {"owners": [], "done": [], "next": []})
        for owner in (i.owner for i in current or history):
            if owner and owner not in row["owners"]:
                row["owners"].append(owner)

        happened = [i for i in current if i.status != "plan"]
        if happened:
            row["done"].append(line(happened[-1]))
        if open_ and (last.status == "plan" or (due and due > period.end)):
            row["next"].append(line(last, due, "~") if due else line(last))

        if last.status == "done" and current:
            highlights["주요 성과"].append(line(last))
        if open_ and due and period.next_start <= due <= period.next_end:
            highlights["마감 임박"].append({**line(last, due, "마감 "), "order": due.isoformat()})
        if last.status == "risk":
            highlights["리스크·의사결정"].append(line(last))
        for item in current:
            if item.note:
                highlights["특이사항"].append(line(item))
        if open_ and last.coop:
            coop.append({"project": last.project, "text": last.text, "to": last.coop,
                         "source": last.source})

        if due and open_:
            schedule.setdefault(due, []).append(f"[{last.project}] 마감")
        for item in history:
            if item.event:
                schedule.setdefault(item.event, []).append(f"[{item.project}] 일정")

    highlights["마감 임박"].sort(key=lambda x: x["order"])
    checks += [{"text": text, "source": ""} for text in warnings]
    for row in projects.values():
        row["owner"] = ", ".join(row.pop("owners"))
    return {
        "kind": period.kind,
        "label": period.label,
        "period": [period.start.isoformat(), period.end.isoformat()],
        "next_period": [period.next_start.isoformat(), period.next_end.isoformat()],
        "highlights": highlights,
        "projects": projects,
        "coop": coop,
        "checks": checks,
        "schedule": {d.isoformat(): sorted(set(v)) for d, v in sorted(schedule.items())},
    }
