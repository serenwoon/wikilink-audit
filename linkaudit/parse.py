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


# 블록인용 표시. CommonMark 에서 블록인용은 컨테이너라 그 안의 내용이 따로
# 파싱된다 — 인용 안에서 연 펜스는 인용 안에서 닫힌다. 그래서 표시를 떼고
# 안쪽만 따로 덮어야 한다. 안 그러면 콜아웃 안 펜스의 링크가 샌다(2026-09-03).
BLOCKQUOTE = re.compile(r"^([ \t]*(?:>[ \t]?)+)(.*)$")


def _blank(match: "re.Match") -> str:
    """줄 수를 보존하며 지운다 — 뒤쪽 링크의 줄번호가 밀리면 안 된다."""
    return "".join("\n" if ch == "\n" else " " for ch in match.group(0))


def _mask_plain(text: str) -> str:
    """인용 표시가 없는 덩어리를 덮는다."""
    return INLINE_CODE.sub(_blank, FENCED_BLOCK.sub(_blank, text))


def _quote_depth(line: str) -> int:
    match = BLOCKQUOTE.match(line)
    return match.group(1).count(">") if match else 0


def mask_code(text: str) -> str:
    """펜스 블록과 인라인 코드를 같은 길이의 공백으로 덮는다.

    블록인용 안팎을 섞지 않는다. 인용 깊이가 같은 줄이 이어지는 구간을 하나의
    덩어리로 보고, 표시를 뗀 뒤 그 덩어리만 덮고 표시를 도로 붙인다. 표시의
    길이를 그대로 두므로 원문과 글자 수가 같다 — parse_links 가 원문의 자리로
    코드 여부를 판정하기 때문에 이게 지켜져야 한다.

    ⚠️ 인용 깊이가 오가며 한 펜스를 쪼개는 문서는 제대로 못 읽는다.
    그런 문서는 아직 못 봤다.
    """
    lines = text.split("\n")
    out = list(lines)

    start = 0
    while start < len(lines):
        depth = _quote_depth(lines[start])
        end = start
        while end + 1 < len(lines) and _quote_depth(lines[end + 1]) == depth:
            end += 1

        chunk = lines[start:end + 1]
        if depth == 0:
            out[start:end + 1] = _mask_plain("\n".join(chunk)).split("\n")
        else:
            prefixes, bodies = [], []
            for line in chunk:
                match = BLOCKQUOTE.match(line)
                prefixes.append(match.group(1))
                bodies.append(match.group(2))
            masked = _mask_plain("\n".join(bodies)).split("\n")
            out[start:end + 1] = [p + b for p, b in zip(prefixes, masked)]
        start = end + 1

    return "\n".join(out)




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


def _collect(text: str, rel_path: str, inside_code: bool) -> List[Link]:
    """`[[...]]`과 `![[...]]`을 순서대로 뽑는다.

    inside_code 가 False 면 코드 밖의 것만, True 면 코드 안의 것만 낸다.
    """
    starts = _line_starts(text)
    links = []
    # 링크는 원문에서 찾고, 자리로 코드 여부를 판정한다. 덮은 사본에서 찾으면
    # 앵커에 백틱이 든 링크(`[[#`□`만 읽고…]]`)의 내용까지 공백이 된다.
    masked = mask_code(text)
    for match in WIKILINK.finditer(text):
        offset = match.start()
        if (masked[offset] != text[offset]) != inside_code:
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


def parse_links(text: str, rel_path: str) -> List[Link]:
    """코드 밖의 위키링크. 옵시디언이 실제로 링크로 만드는 것들이다."""
    return _collect(text, rel_path, inside_code=False)


def links_in_code(text: str, rel_path: str) -> List[Link]:
    """코드 **안**에 쓰인 위키링크. 옵시디언은 이것을 링크로 렌더링하지 않는다.

    대개는 링크 문법을 설명하는 예시라 세지 않는 것이 맞다. 그런데 볼트를
    재보니 다른 것이 섞여 있었다(2026-09-03) — 저자가 줄을 맞추려고 콜아웃
    안에 펜스를 열고 그 안에 **진짜 내비게이션 링크**를 적어 둔 자리다. 눈에는
    링크로 보이는데 눌러도 안 간다. 볼트 15편에 23개가 그랬다.

    그래서 버리기만 하지 않고 따로 세어 돌려준다. 예시인지 죽은 링크인지는
    이 도구가 못 가른다 — 사람이 본다.
    """
    return _collect(text, rel_path, inside_code=True)


def count_markdown_links(text: str) -> int:
    """표준 마크다운 링크를 센다. 깨졌는지는 보지 않는다."""
    masked = WIKILINK.sub(lambda m: " " * len(m.group(0)), text)
    return len(MARKDOWN_LINK.findall(masked))
