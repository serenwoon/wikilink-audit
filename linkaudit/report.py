"""리포트 직렬화. 머리글 고지는 텍스트와 JSON 양쪽에 박는다."""

from __future__ import annotations

import hashlib
import json
from typing import Dict, List

from . import SCHEMA
from .resolve import REASONS, Finding

NOTICE_SCOPE = "wikilink only"
NOTICE_RECALL = "unmeasured"
TEXT_NOTICE = (
    "고지: 위키링크 한정(wikilink only) · 재현율 미측정(recall unmeasured)"
)

REASON_LABEL = {
    "resolved": "해결됨",
    "missing_file": "파일없음",
    "missing_heading": "헤딩없음",
    "missing_block": "블록없음",
    "ambiguous": "동명중복",
    "placeholder": "자리표시자",
}


def finding_id(file: str, line: int, raw: str) -> str:
    key = "{}:{}:{}".format(file, line, raw)
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]


def build(
    vault_path: str,
    findings: List[Finding],
    markdown_links: int,
    total_links: int,
    check_anchors: bool,
    files: int = 0,
    total_bytes: int = 0,
    manifest_sha256: str = "",
    seconds: float = 0.0,
    in_code: List = (),
) -> Dict:
    counts = {"links": total_links, "resolved": 0}
    for reason in REASONS:
        if reason == "resolved":
            continue
        counts[reason if reason != "placeholder" else "placeholder_excluded"] = 0
    counts["markdown_links"] = markdown_links

    rows = []
    for finding in findings:
        link = finding.link
        if finding.reason == "resolved":
            counts["resolved"] += 1
            continue
        if finding.reason == "placeholder":
            counts["placeholder_excluded"] += 1
            continue
        counts[finding.reason] += 1
        rows.append(
            {
                "id": finding_id(link.file, link.line, link.raw),
                "file": link.file,
                "line": link.line,
                "col": link.col,
                "raw": link.raw,
                "target": link.target,
                "heading": link.heading,
                "block": link.block,
                "reason": finding.reason,
                "candidates": list(finding.candidates),
            }
        )

    rows.sort(key=lambda row: (row["file"], row["line"], row["col"]))
    ordered = {
        "links": counts["links"],
        "resolved": counts["resolved"],
        "missing_file": counts["missing_file"],
        "missing_heading": counts["missing_heading"],
        "missing_block": counts["missing_block"],
        "ambiguous": counts["ambiguous"],
        "placeholder_excluded": counts["placeholder_excluded"],
        "markdown_links": counts["markdown_links"],
        "in_code": len(in_code),
    }
    # 코드 안에 쓰인 링크. 옵시디언이 렌더링하지 않으므로 위 집계에 안 넣는다.
    # 대개는 문법 설명 예시지만, 저자가 링크로 의도한 것이 섞여 있을 수 있다.
    code_rows = sorted(
        (
            {
                "file": link.file,
                "line": link.line,
                "col": link.col,
                "raw": link.raw,
                "target": link.target,
            }
            for link in in_code
        ),
        key=lambda row: (row["file"], row["line"], row["col"]),
    )
    return {
        "schema": SCHEMA,
        "notice": {
            "scope": NOTICE_SCOPE,
            "recall": NOTICE_RECALL,
            "heading_check": bool(check_anchors),
        },
        "vault": {
            "path": vault_path,
            "files": files,
            "bytes": total_bytes,
            "manifest_sha256": manifest_sha256,
        },
        "counts": ordered,
        "findings": rows,
        "in_code": code_rows,
        "timing": {
            "seconds": round(seconds, 3),
            "files_per_second": round(files / seconds, 1) if seconds > 0 else 0.0,
        },
    }


def to_json(report: Dict) -> str:
    return json.dumps(report, ensure_ascii=False, indent=2, sort_keys=False) + "\n"


def to_text(report: Dict) -> str:
    counts = report["counts"]
    notice = report["notice"]
    out = [
        "linkaudit — 위키링크 점검",
        TEXT_NOTICE + " · 헤딩 검증 {}".format("on" if notice["heading_check"] else "off"),
        "",
        "볼트: {}".format(report["vault"]["path"]),
    ]
    if report["vault"]["files"]:
        out.append(
            "파일 {}개 · {} 바이트 · {:.1f} 파일/초".format(
                report["vault"]["files"],
                report["vault"]["bytes"],
                report["timing"]["files_per_second"],
            )
        )
    if report["vault"]["manifest_sha256"]:
        out.append("매니페스트 해시: {}".format(report["vault"]["manifest_sha256"]))
    out += [
        "",
        "| 사유 | 건수 |",
        "|---|---|",
        "| 링크 전체 | {} |".format(counts["links"]),
        "| 해결됨 | {} |".format(counts["resolved"]),
        "| 파일없음 | {} |".format(counts["missing_file"]),
        "| 헤딩없음 | {} |".format(counts["missing_heading"]),
        "| 블록없음 | {} |".format(counts["missing_block"]),
        "| 동명중복 | {} |".format(counts["ambiguous"]),
        "| 자리표시자 제외 | {} |".format(counts["placeholder_excluded"]),
        "| 표준 마크다운 링크(세기만 함) | {} |".format(counts["markdown_links"]),
        "| 코드 안에 쓰인 링크(렌더링 안 됨) | {} |".format(counts.get("in_code", 0)),
        "",
    ]
    if not report["findings"]:
        out.append("보고할 건이 없다.")
    else:
        out.append("보고 {}건".format(len(report["findings"])))
        for row in report["findings"]:
            line = "{}  {}:{}  {}  {}".format(
                row["id"],
                row["file"],
                row["line"],
                REASON_LABEL[row["reason"]],
                row["raw"],
            )
            if row["candidates"]:
                line += "  후보={}".format(", ".join(row["candidates"]))
            out.append(line)
    append_in_code(out, report)
    return "\n".join(out) + "\n"


def append_in_code(out: List[str], report: Dict) -> None:
    """코드 안 링크를 따로 적는다. 판정하지 않고 자리만 보인다.

    파일이 여럿이면 파일별 건수만 낸다. 전부 보려면 --json 을 쓴다 -- 이
    목록은 대개 링크 문법을 설명하는 예시라, 다 찍으면 리포트가 그것으로 덮인다.
    """
    rows = report.get("in_code") or []
    if not rows:
        return
    by_file: Dict = {}
    for row in rows:
        by_file.setdefault(row["file"], []).append(row)

    out += [
        "",
        "코드 안에 쓰인 링크 {}건 · 파일 {}편 — 옵시디언은 이것을 링크로 만들지 않는다".format(
            len(rows), len(by_file)
        ),
        "  대개는 링크 문법을 설명하는 예시다. 그런데 줄을 맞추려고 펜스를 열고",
        "  그 안에 진짜 내비게이션 링크를 적어 둔 자리가 섞여 있다. 눈에는 링크로",
        "  보이는데 눌러도 안 간다. 어느 쪽인지는 이 도구가 못 가른다.",
    ]
    ordered = sorted(by_file.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    for name, group in ordered[:15]:
        out.append("  {:>4}건  {}  (첫 줄 {})".format(len(group), name, group[0]["line"]))
    if len(ordered) > 15:
        out.append("  … 그리고 {}편 더. 전부 보려면 --json".format(len(ordered) - 15))
