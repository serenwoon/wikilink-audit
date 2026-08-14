"""기준 2·4·6·8 — 픽스처 기대값, 파일없음과 헤딩없음의 구분, 동명중복, 자리표시자."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from linkaudit.index import VaultIndex
from linkaudit.report import finding_id
from linkaudit.resolve import REASONS

from . import helpers


class FixtureExpectation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = helpers.fixture_report()
        cls.expected = helpers.expected()

    def test_counts_match_exactly(self):
        self.assertEqual(self.report["counts"], self.expected["counts"])

    def test_findings_match_exactly(self):
        self.assertEqual(
            helpers.strip_ids(self.report["findings"]), self.expected["findings"]
        )

    def test_ids_derive_from_file_line_raw(self):
        for row in self.report["findings"]:
            self.assertEqual(
                row["id"], finding_id(row["file"], row["line"], row["raw"])
            )
            self.assertEqual(len(row["id"]), 12)

    def test_every_reason_is_one_of_six(self):
        _, findings, _, _ = helpers.scan()
        for finding in findings:
            self.assertIn(finding.reason, REASONS)

    def test_counts_add_up(self):
        counts = self.report["counts"]
        total = (
            counts["resolved"]
            + counts["missing_file"]
            + counts["missing_heading"]
            + counts["missing_block"]
            + counts["ambiguous"]
            + counts["placeholder_excluded"]
        )
        self.assertEqual(total, counts["links"])


class MissingFileVersusMissingHeading(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = helpers.fixture_report()

    def test_both_reasons_exist_and_stay_apart(self):
        counts = self.report["counts"]
        self.assertGreater(counts["missing_file"], 0)
        self.assertGreater(counts["missing_heading"], 0)

    def test_missing_heading_keeps_the_file_it_found(self):
        rows = [r for r in self.report["findings"] if r["reason"] == "missing_heading"]
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertEqual(len(row["candidates"]), 1)

    def test_missing_file_has_no_candidate(self):
        rows = [r for r in self.report["findings"] if r["reason"] == "missing_file"]
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertEqual(row["candidates"], [])


class Ambiguous(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = helpers.fixture_report()

    def test_two_candidates_and_anchor_left_unchecked(self):
        rows = [r for r in self.report["findings"] if r["reason"] == "ambiguous"]
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertGreaterEqual(len(row["candidates"]), 2)
            self.assertEqual(row["reason"], "ambiguous")
        anchored = [r for r in rows if r["heading"]]
        self.assertEqual(len(anchored), 1)
        self.assertEqual(anchored[0]["heading"], "설계 근거")


class Placeholder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = helpers.fixture_report()

    def test_not_reported_but_counted(self):
        raws = {row["raw"] for row in self.report["findings"]}
        self.assertNotIn("[[TODO]]", raws)
        self.assertNotIn("[[TBD|나중에]]", raws)
        self.assertEqual(self.report["counts"]["placeholder_excluded"], 2)

    def test_reason_never_leaks_into_findings(self):
        for row in self.report["findings"]:
            self.assertNotEqual(row["reason"], "placeholder")
            self.assertNotEqual(row["reason"], "resolved")


class AnchorSwitch(unittest.TestCase):
    def test_no_heading_check_folds_anchors_into_resolved(self):
        report = helpers.fixture_report(check_anchors=False)
        counts = report["counts"]
        self.assertEqual(counts["missing_heading"], 0)
        self.assertEqual(counts["missing_block"], 0)
        self.assertFalse(report["notice"]["heading_check"])


if __name__ == "__main__":
    unittest.main()


class NearestCandidateWins(unittest.TestCase):
    """동명 후보가 여럿이면 원본에서 가장 가까운 것을 고른다.

    실볼트에서 DECISIONS·OPEN_ISSUES 가 프로젝트 4곳에 같은 이름으로 있어
    286건이 동명중복으로 잡혔다(2026-08-14). 옵시디언은 그걸 근접순으로 풀고
    사용자는 몇 주째 문제를 못 느꼈다 — 도구만 「모르겠다」고 하고 있었다.
    판정을 아예 포기하는 것과 동점이라 못 정하는 것은 다르다.
    """

    def _index(self, tmp, files):
        for rel in files:
            p = Path(tmp) / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("x", encoding="utf-8")
        return VaultIndex(Path(tmp))

    def test_same_folder_beats_another_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            index = self._index(tmp, ["A/결정/DECISIONS.md", "B/결정/DECISIONS.md"])
            self.assertEqual(index.lookup("DECISIONS", "A/결정/OPEN.md"), ["A/결정/DECISIONS.md"])

    def test_same_project_beats_another_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            index = self._index(tmp, ["A/결정/DECISIONS.md", "B/결정/DECISIONS.md"])
            self.assertEqual(index.lookup("DECISIONS", "A/문서/노트.md"), ["A/결정/DECISIONS.md"])

    def test_a_genuine_tie_stays_ambiguous(self):
        """원본이 어느 후보와도 조상을 공유하지 않으면 고르지 않는다."""
        with tempfile.TemporaryDirectory() as tmp:
            index = self._index(tmp, ["A/DECISIONS.md", "B/DECISIONS.md"])
            self.assertEqual(
                index.lookup("DECISIONS", "C/노트.md"),
                ["A/DECISIONS.md", "B/DECISIONS.md"],
            )

    def test_equal_distance_stays_ambiguous(self):
        """같은 깊이의 형제 둘이면 판정하지 않는다."""
        with tempfile.TemporaryDirectory() as tmp:
            index = self._index(tmp, ["A/x/D.md", "A/y/D.md"])
            self.assertEqual(index.lookup("D", "A/노트.md"), ["A/x/D.md", "A/y/D.md"])
