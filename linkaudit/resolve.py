"""옵시디언 해결 규칙 재현. 사유는 여섯 개뿐이다."""

from __future__ import annotations

from typing import List, NamedTuple, Set

from . import headings as headings_mod
from .index import VaultIndex, norm
from .parse import Link

REASONS = (
    "resolved",
    "missing_file",
    "missing_heading",
    "missing_block",
    "ambiguous",
    "placeholder",
)


class Finding(NamedTuple):
    link: Link
    reason: str
    candidates: List[str]


def load_placeholders(text: str) -> Set[str]:
    names = set()
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        names.add(norm(stripped))
    return names


def resolve(
    link: Link,
    index: VaultIndex,
    placeholders: Set[str],
    check_anchors: bool = True,
) -> Finding:
    if link.target and norm(link.target) in (placeholders or set()):
        return Finding(link, "placeholder", [])

    if not link.target:
        candidates = [link.file]
    else:
        candidates = index.lookup(link.target, link.file)

    if not candidates:
        return Finding(link, "missing_file", [])
    if len(candidates) > 1:
        return Finding(link, "ambiguous", list(candidates))

    rel = candidates[0]
    if not check_anchors or (link.heading is None and link.block is None):
        return Finding(link, "resolved", [rel])
    if not index.is_text(rel):
        return Finding(link, "resolved", [rel])

    text = index.read_text(rel)
    if link.block is not None:
        ids = {headings_mod.norm_anchor(b) for b in headings_mod.block_ids(text)}
        if headings_mod.norm_anchor(link.block) in ids:
            return Finding(link, "resolved", [rel])
        return Finding(link, "missing_block", [rel])

    titles = {headings_mod.norm_anchor(h) for h in headings_mod.headings(text)}
    if headings_mod.norm_anchor(link.heading) in titles:
        return Finding(link, "resolved", [rel])
    return Finding(link, "missing_heading", [rel])
