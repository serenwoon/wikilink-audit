"""라벨 대조. 정밀도를 값 하나가 아니라 구간으로 낸다."""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from pathlib import Path

from linkaudit import out

SCHEMA = "linkaudit-precision/1"
VALID_LABELS = ("broken", "ok", "unknown")
MIN_DENOMINATOR = 40

# 도구가 「깨졌다」고 주장하지 않은 사유. 판정을 보류한 건을 분모에 넣으면
# 도구가 정직할수록 정밀도가 나빠진다 — 실볼트 첫 측정에서 동명중복 309건이
# 오탐으로 세어져 0.19가 나왔다(2026-08-14). 보류는 따로 세어 리포트에 남긴다.
WITHHELD_REASONS = ("ambiguous",)


def _fail(message: str) -> int:
    print("오류: {}".format(message), file=sys.stderr)
    return 1


def read_labels(text: str):
    labels = {}
    reader = csv.reader(io.StringIO(text))
    for row in reader:
        if not row or not row[0].strip() or row[0].strip().startswith("#"):
            continue
        if row[0].strip() == "id":
            continue
        if len(row) < 2:
            continue
        label = row[1].strip()
        if label not in VALID_LABELS:
            continue
        labels[row[0].strip()] = label
    return labels


def measure(report: dict, labels: dict) -> dict:
    all_findings = report.get("findings", [])
    reported = len(all_findings)
    findings = [
        row for row in all_findings if row.get("reason") not in WITHHELD_REASONS
    ]
    withheld = reported - len(findings)
    true_broken = false_positive = undetermined = unlabeled = 0
    for row in findings:
        label = labels.get(row.get("id"))
        if label is None:
            unlabeled += 1
        elif label == "broken":
            true_broken += 1
        elif label == "ok":
            false_positive += 1
        else:
            undetermined += 1

    labeled = true_broken + false_positive + undetermined
    denominator = labeled + unlabeled
    result = {
        "schema": SCHEMA,
        "verdict": "ok",
        "reported": reported,
        "withheld": withheld,
        "labeled": labeled,
        "unlabeled_reported": unlabeled,
        "true_broken": true_broken,
        "false_positive": false_positive,
        "undetermined": undetermined,
        "denominator": denominator,
        "precision_lower": None,
        "precision_upper": None,
        "precision_excluding_unknown": None,
        "denominator_excluding_unknown": true_broken + false_positive,
    }
    if denominator < MIN_DENOMINATOR:
        result["verdict"] = "denominator_too_small"
        result["note"] = "분모 {} < {}. 수치를 주장하지 않는다.".format(
            denominator, MIN_DENOMINATOR
        )
        return result

    result["precision_lower"] = true_broken / denominator
    result["precision_upper"] = true_broken / labeled if labeled else None
    if true_broken + false_positive:
        result["precision_excluding_unknown"] = true_broken / (
            true_broken + false_positive
        )
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="tools.precision", description="봉인 라벨과 스캔 결과를 대조한다."
    )
    parser.add_argument("--report", required=True)
    parser.add_argument("--labels", required=True)
    parser.add_argument("--meta", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)

    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

    for label, path in (
        ("리포트", args.report),
        ("라벨", args.labels),
        ("메타", args.meta),
    ):
        if not Path(path).is_file():
            return _fail("{} 파일이 없다 — {}".format(label, path))

    meta = json.loads(Path(args.meta).read_text(encoding="utf-8"))
    relabel_round = int(meta.get("relabel_round", 0) or 0)
    if relabel_round >= 2:
        print(
            "재라벨 {}회차다. 중단조건 8에 걸려 멈춘다.".format(relabel_round),
            file=sys.stderr,
        )
        return 3

    report = json.loads(Path(args.report).read_text(encoding="utf-8"))
    labels = read_labels(Path(args.labels).read_text(encoding="utf-8"))
    result = measure(report, labels)
    result["meta"] = {
        "vault_commit": meta.get("vault_commit", ""),
        "vault_manifest_sha256": meta.get("vault_manifest_sha256", ""),
        "labeled_at": meta.get("labeled_at", ""),
        "label_count": meta.get("label_count", len(labels)),
        "relabel_round": relabel_round,
    }
    result["manifest_match"] = bool(
        meta.get("vault_manifest_sha256")
        and meta.get("vault_manifest_sha256")
        == (report.get("vault") or {}).get("manifest_sha256")
    )

    vault_path = (report.get("vault") or {}).get("path") or None
    out.write_text(
        Path(args.out),
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        Path(vault_path) if vault_path else None,
    )
    print(
        "정밀도 {} · 보고 {}건 · 라벨없음 {}건".format(
            result["verdict"], result["reported"], result["unlabeled_reported"]
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
