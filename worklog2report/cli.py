import argparse
import json
import sys
from datetime import date
from pathlib import Path

import yaml

from . import history, llm, render
from .collect import collect
from .report import build, monthly, weekly


def parser():
    p = argparse.ArgumentParser(prog="worklog2report", description="업무 메모 → 보고서 초안")
    sub = p.add_subparsers(dest="kind", required=True)
    w = sub.add_parser("weekly", help="주간 보고서")
    w.add_argument("--date", required=True, type=date.fromisoformat, help="보고 주의 아무 날짜")
    m = sub.add_parser("monthly", help="월간 보고서")
    m.add_argument("--month", required=True, help="YYYY-MM")
    for s in (w, m):
        s.add_argument("--input", type=Path, default=Path("sample_data"))
        s.add_argument("--out", type=Path, default=Path("output"))
        s.add_argument("--config", type=Path, default=Path("config.yaml"))
        s.add_argument("--llm", choices=["none", "claude"], default="none")
    return p


def run(args) -> Path:
    config = yaml.safe_load(args.config.read_text(encoding="utf-8")) or {}
    period = weekly(args.date) if args.kind == "weekly" else monthly(args.month)
    items, warnings = collect(args.input, config.get("replacements", {}), config.get("author", ""))
    report = build(items, period, config, warnings)

    args.out.mkdir(parents=True, exist_ok=True)
    previous = history.versions(args.out, f"report_{period.kind}_{period.previous().label}")
    if previous:
        history.check_carryover(report, previous[-1], items, period.start, period.end)
    machine = history.generated(report)
    kept, latest = history.merge_manual(report, args.out)

    if args.llm == "claude":
        try:
            accepted, rejected = llm.polish(report)
            print(f"LLM 문장 다듬기: 채택 {accepted}건, 검증 실패로 원문 유지 {rejected}건")
            machine = sorted(set(machine) | {history.shown(e) for e in report["highlights"]["주요 성과"]
                                             if not e.get("manual")})
        except Exception as error:   # LLM은 선택 기능: 실패해도 보고서는 만든다
            print(f"LLM 사용 불가, 규칙 기반으로 진행: {error}", file=sys.stderr)

    path = history.next_path(args.out, history.stem(report))
    path.with_name(path.stem + "_changes.md").write_text(
        history.changes(report, latest, kept), encoding="utf-8")
    path.with_suffix(".md").write_text(render.to_markdown(report, config), encoding="utf-8")
    render.to_docx(report, config, path)
    path.with_suffix(".json").write_text(
        json.dumps({**report, "generated": machine}, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"수집 {len(items)}건 → {report['label']} 보고서 초안")
    print("  " + " / ".join(f"{k} {len(v)}" for k, v in report["highlights"].items())
          + f" / 확인 필요 {len(report['checks'])}")
    if kept:
        print(f"  수기 수정 {len(kept)}줄 보존")
    print(f"저장: {path.as_posix()} (+ .md, .json, _changes.md)")
    return path


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")   # Windows 콘솔
    try:
        run(parser().parse_args(argv))
    except (FileNotFoundError, ValueError) as error:
        print(f"오류: {error}", file=sys.stderr)
        return 1
    return 0
