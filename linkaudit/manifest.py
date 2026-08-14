"""볼트 매니페스트 생성과 대조. 도구 결함과 동기화 차이를 가른다."""

from __future__ import annotations

import hashlib
from typing import List

from .index import VaultIndex

HEADER = "# linkaudit-manifest/1"


def build(index: VaultIndex) -> str:
    """상대경로·바이트수·내용 해시를 NFC 이름 순으로 찍는다."""
    lines = [HEADER]
    for rel in index.files:
        digest = hashlib.sha256(index.read_bytes(rel)).hexdigest()
        lines.append("{}  {}  {}".format(digest, index.size(rel), rel))
    return "\n".join(lines) + "\n"


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _entries(text: str):
    table = {}
    for line in text.splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.split("  ", 2)
        if len(parts) != 3:
            continue
        table[parts[2]] = (parts[0], parts[1])
    return table


def compare(current: str, expected: str) -> List[str]:
    """어긋난 항목만 사람이 읽을 줄로 돌려준다. 빈 목록이면 같은 파일 집합이다."""
    now = _entries(current)
    then = _entries(expected)
    problems = []
    for rel in sorted(set(then) - set(now)):
        problems.append("없어짐  {}".format(rel))
    for rel in sorted(set(now) - set(then)):
        problems.append("새로생김  {}".format(rel))
    for rel in sorted(set(now) & set(then)):
        if now[rel] != then[rel]:
            problems.append("내용다름  {}".format(rel))
    return problems
