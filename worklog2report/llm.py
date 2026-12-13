"""선택 기능: Claude API로 '주요 성과' 문장 다듬기. 검증에 실패하면 원문 유지."""
import json
import os
import re
from pathlib import Path

NUMBER = re.compile(r"\d+(?:[.,/:]\d+)*")
SYSTEM = (
    "업무 보고서 편집자다. 입력은 JSON 배열이다. 각 text를 성과 중심의 간결한 개조식 "
    "한국어 한 줄로 다듬는다. 원문에 없는 사실·수치·날짜를 만들지 말고, 맨 앞 [과제] "
    "표시와 끝의 (MM/DD)는 그대로 둔다. 같은 순서·같은 개수의 문자열 JSON 배열만 출력한다."
)


def load_env(path: Path = Path(".env")):
    if path.exists():
        for raw in path.read_text(encoding="utf-8-sig").splitlines():
            if "=" in raw and not raw.lstrip().startswith("#"):
                key, value = raw.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip())


def is_faithful(original: str, rewritten: str) -> bool:
    """과제 표시 유지, 수치 집합 동일, 길이 1.5배 이내."""
    head = original.split("]", 1)[0] + "]"
    return (
        isinstance(rewritten, str)
        and rewritten.startswith(head)
        and sorted(NUMBER.findall(rewritten)) == sorted(NUMBER.findall(original))
        and len(rewritten) <= len(original) * 1.5
    )


def call_claude(texts: list) -> list:
    try:
        import anthropic
    except ImportError as error:
        raise RuntimeError("pip install -r requirements-llm.txt 를 먼저 실행하세요.") from error
    load_env()
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise RuntimeError(".env 또는 환경변수에 ANTHROPIC_API_KEY가 없습니다.")
    response = anthropic.Anthropic().messages.create(
        model=os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5"),
        max_tokens=4000,
        system=SYSTEM,
        messages=[{"role": "user", "content": json.dumps(texts, ensure_ascii=False)}],
    )
    answer = "".join(b.text for b in response.content if b.type == "text")
    return json.loads(answer[answer.index("["): answer.rindex("]") + 1])


def polish(report: dict, caller=call_claude):
    """(채택 수, 거절 수)를 돌려준다. 호출 실패 시 규칙 기반 결과를 그대로 쓴다."""
    entries = [e for e in report["highlights"]["주요 성과"] if not e.get("manual")]
    if not entries:
        return 0, 0
    results = caller([e["text"] for e in entries])
    if len(results) != len(entries):
        return 0, len(entries)
    accepted = rejected = 0
    for entry, new in zip(entries, results):
        if is_faithful(entry["text"], new):
            entry["text"], accepted = new, accepted + 1
        else:
            rejected += 1
    return accepted, rejected
