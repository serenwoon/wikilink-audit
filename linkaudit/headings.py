"""헤딩과 블록 ID 추출. 코드블록·프론트매터·인용문 안은 보지 않는다."""

from __future__ import annotations

import re
import unicodedata
from typing import Set

HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
BLOCK_ID = re.compile(r"\^([A-Za-z0-9][A-Za-z0-9-]*)\s*$")
FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
QUOTE = re.compile(r"^\s{0,3}>")


def norm_anchor(value: str) -> str:
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def _body_lines(text: str):
    """프론트매터·코드블록·인용문을 걷어낸 줄만 흘려보낸다."""
    lines = text.splitlines()
    idx = 0
    if lines and lines[0].strip() == "---":
        idx = 1
        while idx < len(lines) and lines[idx].strip() != "---":
            idx += 1
        idx = min(idx + 1, len(lines))

    fence = None
    while idx < len(lines):
        line = lines[idx]
        idx += 1
        opened = FENCE.match(line)
        if fence is None:
            if opened:
                fence = opened.group(1)[0]
                continue
            if QUOTE.match(line):
                continue
            yield line
        else:
            if opened and opened.group(1)[0] == fence:
                fence = None


def headings(text: str) -> Set[str]:
    found = set()
    for line in _body_lines(text):
        match = HEADING.match(line)
        if match:
            title = match.group(2).rstrip("#").strip()
            if title:
                found.add(title)
    return found


def block_ids(text: str) -> Set[str]:
    found = set()
    for line in _body_lines(text):
        match = BLOCK_ID.search(line.rstrip())
        if match:
            found.add(match.group(1))
    return found
