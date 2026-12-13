"""샘플 데이터 회귀 점검: 정답지 항목 반영, 근거 표기, 원문에 없는 수치.

주의: 정답지는 샘플 데이터를 만든 쪽에서 함께 작성했으므로 실제 업무 정확도가 아니다.
"""
from datetime import date
from pathlib import Path

import yaml

from worklog2report.collect import collect
from worklog2report.llm import NUMBER
from worklog2report.report import build, weekly

ROOT = Path(__file__).parent
key = yaml.safe_load((ROOT / "sample_data" / "answer_key.yml").read_text(encoding="utf-8"))
config = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
items, warnings = collect(ROOT / "sample_data", config["replacements"], config["author"])
report = build(items, weekly(date.fromisoformat(str(key["date"]))), config, warnings)

sections = {**report["highlights"], "확인 필요": report["checks"], "협조 요청": report["coop"]}
missed = [e for e in key["expected"]
          if not any(e["contains"] in x["text"] for x in sections[e["section"]])]

source_numbers = {}
for item in items:
    source_numbers.setdefault(item.source, set()).update(NUMBER.findall(item.text))
lines = [x for entries in report["highlights"].values() for x in entries]
cited = sum(1 for x in lines if x["source"])
invented = []
for x in lines:
    body = x["text"].rsplit(" (", 1)[0]   # 끝의 날짜 표시는 제외
    invented += [n for n in NUMBER.findall(body) if n not in source_numbers.get(x["source"], set())]

total = len(key["expected"])
print(f"정답지 항목 반영: {total - len(missed)}/{total}")
for entry in missed:
    print(f"  누락: {entry['section']} - {entry['contains']}")
print(f"핵심 사항 근거 표기: {cited}/{len(lines)}")
print(f"원문에 없는 수치: {len(invented)}건 {invented or ''}")
raise SystemExit(1 if missed or invented else 0)
