"""위키링크 추출. 여기서는 판정하지 않는다."""

from __future__ import annotations

import re
from typing import List, NamedTuple, Optional

WIKILINK = re.compile(r"(!?)\[\[([^\[\]\n]+?)\]\]")
MARKDOWN_LINK = re.compile(r"(?<!!)\[[^\[\]\n]*\]\([^()\n]*\)")

# 코드 안의 링크는 링크가 아니라 예시다. 볼트 CLAUDE.md 두 곳이 백틱 안에서
# 링크 문법을 설명하는데 도구가 그걸 깨진 링크로 보고했다(2026-08-14).
FENCED_BLOCK = re.compile(r"^[ \t]*(`{3,}|~{3,})[^\n]*\n.*?^[ \t]*\1[ \t]*$",
                          re.MULTILINE | re.DOTALL)
INLINE_CODE = re.compile(r"(`+)[^\n]*?\1")


def _blank(match: "re.Match") -> str:
    """줄 수를 보존하며 지운다 — 뒤쪽 링크의 줄번호가 밀리면 안 된다."""
    return "".join("\n" if ch == "\n" else " " for ch in match.group(0))


def mask_code(text: str) -> str:
    """펜스 블록과 인라인 코드를 같은 길이의 공백으로 덮는다."""
    return INLINE_CODE.sub(_blank, FENCED_BLOCK.sub(_blank, text))


class Link(NamedTuple):
    file: str
    line: int
    col: int
    raw: str
    target: str
    alias: Optional[str]
    heading: Optional[str]
    block: Optional[str]
    embed: bool


def _split_inner(inner: str):
    alias = None
    if "|" in inner:
        link_part, alias = inner.split("|", 1)
        alias = alias.strip() or None
        # 표 안에서는 구분자를 `\|` 로 escape 한다. 그 역슬래시는 대상이 아니다.
        if link_part.endswith("\\"):
            link_part = link_part[:-1]
    else:
        link_part = inner

    heading = None
    block = None
    if "#" in link_part:
        target, anchor = link_part.split("#", 1)
        anchor = anchor.strip()
        if anchor.startswith("^"):
            block = anchor[1:].strip() or None
        else:
            heading = anchor.split("#")[-1].strip() or None
    else:
        target = link_part
    return target.strip(), alias, heading, block


def _line_starts(text: str) -> List[int]:
    starts = [0]
    for idx, ch in enumerate(text):
        if ch == "\n":
            starts.append(idx + 1)
    return starts


def parse_links(text: str, rel_path: str) -> List[Link]:
    """`[[...]]`과 `![[...]]`을 순서대로 뽑는다."""
    starts = _line_starts(text)
    links = []
    # 링크는 원문에서 찾고, 코드 안에서 시작한 것만 버린다. 덮은 사본에서 찾으면
    # 앵커에 백틱이 든 링크(`[[#`□`만 읽고…]]`)의 내용까지 공백이 된다.
    masked = mask_code(text)
    for match in WIKILINK.finditer(text):
        offset = match.start()
        if masked[offset] != text[offset]:
            continue

        line = 1
        lo, hi = 0, len(starts) - 1
        while lo <= hi:
            mid = (lo + hi) // 2
            if starts[mid] <= offset:
                line = mid + 1
                lo = mid + 1
            else:
                hi = mid - 1
        col = offset - starts[line - 1] + 1
        target, alias, heading, block = _split_inner(match.group(2))
        links.append(
            Link(
                file=rel_path,
                line=line,
                col=col,
                raw=match.group(0),
                target=target,
                alias=alias,
                heading=heading,
                block=block,
                embed=match.group(1) == "!",
            )
        )
    return links


def count_markdown_links(text: str) -> int:
    """표준 마크다운 링크를 센다. 깨졌는지는 보지 않는다."""
    masked = WIKILINK.sub(lambda m: " " * len(m.group(0)), text)
    return len(MARKDOWN_LINK.findall(masked))
