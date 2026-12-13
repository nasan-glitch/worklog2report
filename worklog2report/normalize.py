"""민감정보 마스킹과 표기 통일."""
import re

MASKS = [
    (re.compile(r"\b\d{6}-[1-4]\d{6}\b"), "[주민번호]"),
    (re.compile(r"\b01[016789][- .]?\d{3,4}[- .]?\d{4}\b"), "[전화번호]"),
    (re.compile(r"\b0\d{1,2}-\d{3,4}-\d{4}\b"), "[전화번호]"),
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[이메일]"),
]


def mask(text: str) -> str:
    for pattern, label in MASKS:
        text = pattern.sub(label, text)
    return text


def normalize(text: str, replacements: dict) -> str:
    for wrong, right in (replacements or {}).items():
        text = text.replace(wrong, right)
    return mask(text)
