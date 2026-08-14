"""기준 17·18·19·20 — 정밀도 구간, 판정불가 포함, 분모 하한, 재라벨 중단."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools.precision import measure

from . import helpers

ROOT = helpers.ROOT


def make_report(tmp: Path, count: int):
    return {
        "schema": "linkaudit/1",
        "vault": {"path": str(tmp / "vault"), "manifest_sha256": "deadbeef"},
        "counts": {"links": count},
        "findings": [{"id": "id{:02d}".format(n)} for n in range(count)],
    }


def make_labels(broken: int, ok: int, unknown: int, offset: int = 0):
    rows = ["id,label"]
    cursor = offset
    for _ in range(broken):
        rows.append("id{:02d},broken".format(cursor))
        cursor += 1
    for _ in range(ok):
        rows.append("id{:02d},ok".format(cursor))
        cursor += 1
    for _ in range(unknown):
        rows.append("id{:02d},unknown".format(cursor))
        cursor += 1
    return "\n".join(rows) + "\n"


def run_precision(tmp: Path, report: dict, labels: str, meta: dict, out_name="p.json"):
    report_path = tmp / "report.json"
    labels_path = tmp / "labels.csv"
    meta_path = tmp / "meta.json"
    out_path = tmp / "made" / out_name
    report_path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
    labels_path.write_text(labels, encoding="utf-8")
    meta_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "tools.precision",
            "--report",
            str(report_path),
            "--labels",
            str(labels_path),
            "--meta",
            str(meta_path),
            "--out",
            str(out_path),
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc, out_path


class IntervalNotPointEstimate(unittest.TestCase):
    """보고 45건 = broken 30 · ok 8 · unknown 5 · 라벨없음 2."""

    def setUp(self):
        self.report = {"findings": [{"id": "id{:02d}".format(n)} for n in range(45)]}
        self.labels = {}
        for n in range(30):
            self.labels["id{:02d}".format(n)] = "broken"
        for n in range(30, 38):
            self.labels["id{:02d}".format(n)] = "ok"
        for n in range(38, 43):
            self.labels["id{:02d}".format(n)] = "unknown"

    def test_upper_lower_and_unlabeled_are_all_present(self):
        result = measure(self.report, self.labels)
        for key in (
            "precision_lower",
            "precision_upper",
            "unlabeled_reported",
            "denominator",
        ):
            self.assertIn(key, result)
        self.assertEqual(result["verdict"], "ok")
        self.assertEqual(result["unlabeled_reported"], 2)
        self.assertLess(result["precision_lower"], result["precision_upper"])

    def test_arithmetic_matches_hand_calculation(self):
        result = measure(self.report, self.labels)
        self.assertEqual(result["reported"], 45)
        self.assertEqual(result["labeled"], 43)
        self.assertEqual(result["true_broken"], 30)
        self.assertEqual(result["false_positive"], 8)
        self.assertEqual(result["undetermined"], 5)
        self.assertEqual(result["denominator"], 45)
        self.assertAlmostEqual(result["precision_lower"], 30 / 45)
        self.assertAlmostEqual(result["precision_upper"], 30 / 43)

    def test_unknown_sits_in_the_denominator(self):
        result = measure(self.report, self.labels)
        # 판정불가 5건을 분모에 넣은 값과, 참고로 뺀 값을 같이 낸다.
        self.assertAlmostEqual(result["precision_upper"], 30 / (30 + 8 + 5))
        self.assertAlmostEqual(result["precision_excluding_unknown"], 30 / (30 + 8))
        self.assertEqual(result["denominator_excluding_unknown"], 38)


class WritesTheInterval(unittest.TestCase):
    def test_cli_writes_both_bounds(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            proc, out_path = run_precision(
                tmp,
                make_report(tmp, 45),
                make_labels(30, 8, 5),
                {"relabel_round": 1, "label_count": 43},
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertEqual(data["verdict"], "ok")
            self.assertAlmostEqual(data["precision_lower"], 30 / 45)
            self.assertAlmostEqual(data["precision_upper"], 30 / 43)
            self.assertEqual(data["unlabeled_reported"], 2)


class SmallDenominator(unittest.TestCase):
    def test_verdict_instead_of_a_number(self):
        result = measure(
            {"findings": [{"id": "id{:02d}".format(n)} for n in range(10)]},
            {"id{:02d}".format(n): "broken" for n in range(10)},
        )
        self.assertEqual(result["verdict"], "denominator_too_small")
        self.assertIsNone(result["precision_lower"])
        self.assertIsNone(result["precision_upper"])

    def test_exit_code_is_still_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            proc, out_path = run_precision(
                tmp,
                make_report(tmp, 10),
                make_labels(10, 0, 0),
                {"relabel_round": 1, "label_count": 10},
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertEqual(data["verdict"], "denominator_too_small")

    def test_thirty_nine_is_too_small_and_forty_is_not(self):
        small = measure(
            {"findings": [{"id": "id{:02d}".format(n)} for n in range(39)]},
            {"id{:02d}".format(n): "broken" for n in range(39)},
        )
        big = measure(
            {"findings": [{"id": "id{:02d}".format(n)} for n in range(40)]},
            {"id{:02d}".format(n): "broken" for n in range(40)},
        )
        self.assertEqual(small["verdict"], "denominator_too_small")
        self.assertEqual(big["verdict"], "ok")


class RelabelStop(unittest.TestCase):
    def test_second_round_exits_three(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            proc, out_path = run_precision(
                tmp,
                make_report(tmp, 45),
                make_labels(30, 8, 5),
                {"relabel_round": 2, "label_count": 43},
            )
            self.assertEqual(proc.returncode, 3, proc.stderr)
            self.assertFalse(out_path.exists())

    def test_first_round_is_fine(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            proc, _ = run_precision(
                tmp,
                make_report(tmp, 45),
                make_labels(30, 8, 5),
                {"relabel_round": 1, "label_count": 43},
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)


if __name__ == "__main__":
    unittest.main()


class DenominatorCountsOnlyBrokenClaims(unittest.TestCase):
    """실볼트에서 동명중복 309건이 오탐으로 세어져 정밀도가 0.19로 찍혔다.

    도구는 그 309건을 「어느 파일인지 모른다」고 분류만 했지 깨졌다고 주장한 적이 없다.
    판정을 보류한 사유를 분모에 넣으면 도구가 정직할수록 점수가 나빠진다.
    """

    def test_ambiguous_stays_out_of_the_denominator(self):
        findings = [
            {"id": "c{:02d}".format(n), "reason": "missing_file"} for n in range(40)
        ] + [{"id": "w{:02d}".format(n), "reason": "ambiguous"} for n in range(10)]
        labels = {row["id"]: "broken" for row in findings if row["id"].startswith("c")}
        labels.update({row["id"]: "ok" for row in findings if row["id"].startswith("w")})
        result = measure({"findings": findings}, labels)
        self.assertEqual(result["reported"], 50)
        self.assertEqual(result["withheld"], 10)
        self.assertEqual(result["denominator"], 40)
        self.assertEqual(result["verdict"], "ok")
        self.assertEqual(result["precision_lower"], 1.0)

    def test_missing_heading_is_a_claim(self):
        findings = [{"id": "h1", "reason": "missing_heading"}]
        result = measure({"findings": findings}, {"h1": "broken"})
        self.assertEqual(result["denominator"], 1)
        self.assertEqual(result["withheld"], 0)

    def test_findings_without_a_reason_count_as_claims(self):
        """옛 리포트에는 reason 칸이 없다 — 보류로 오해하면 분모가 0이 된다."""
        result = measure({"findings": [{"id": "x1"}, {"id": "x2"}]}, {"x1": "broken"})
        self.assertEqual(result["denominator"], 2)
        self.assertEqual(result["withheld"], 0)
