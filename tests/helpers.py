"""테스트가 같이 쓰는 픽스처 스캔. `test*.py`가 아니라 discover가 수집하지 않는다."""

from __future__ import annotations

import json
from pathlib import Path

from linkaudit import manifest as manifest_mod
from linkaudit import report as report_mod
from linkaudit.index import VaultIndex
from linkaudit.parse import count_markdown_links, parse_links
from linkaudit.resolve import load_placeholders, resolve

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
VAULT = FIXTURES / "vault"
EXPECTED = FIXTURES / "expected.json"
PLACEHOLDER_FILE = ROOT / "labels" / "placeholders.txt"

FINDING_FIELDS = (
    "file",
    "line",
    "col",
    "raw",
    "target",
    "heading",
    "block",
    "reason",
    "candidates",
)


def placeholders():
    return load_placeholders(PLACEHOLDER_FILE.read_text(encoding="utf-8"))


def scan(check_anchors: bool = True):
    index = VaultIndex(VAULT)
    names = placeholders()
    findings = []
    markdown_links = 0
    total_links = 0
    for rel in index.markdown_files():
        text = index.read_text(rel)
        markdown_links += count_markdown_links(text)
        for link in parse_links(text, rel):
            total_links += 1
            findings.append(resolve(link, index, names, check_anchors))
    return index, findings, markdown_links, total_links


def fixture_report(check_anchors: bool = True):
    index, findings, markdown_links, total_links = scan(check_anchors)
    return report_mod.build(
        vault_path=str(index.root),
        findings=findings,
        markdown_links=markdown_links,
        total_links=total_links,
        check_anchors=check_anchors,
        files=len(index.files),
        total_bytes=index.total_bytes,
        manifest_sha256=manifest_mod.sha256(manifest_mod.build(index)),
    )


def expected():
    return json.loads(EXPECTED.read_text(encoding="utf-8"))


def strip_ids(rows):
    return [{key: row[key] for key in FINDING_FIELDS} for row in rows]
