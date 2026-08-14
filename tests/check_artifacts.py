"""기준 21·22·23 — 디스크에 떨어진 산출물을 읽는다.

파일 이름이 `test*.py`가 아니라서 `unittest discover`는 이 모듈을 수집하지 않는다.
검증 명령 2·3번 줄이 만든 `out/` 아래 파일이 있어야 성립하므로 4번 줄에서 따로 부른다.
"""

from __future__ import annotations

import json
import unittest

from linkaudit.report import finding_id

from . import helpers

OUT = helpers.ROOT / "out"
SCAN_JSON = OUT / "scan.json"
SCAN_TEXT = OUT / "scan.txt"
PRECISION_JSON = OUT / "precision.json"

MISSING = "{} 가 없다. 검증 명령 2·3번 줄을 먼저 돌린다."


def load(path):
    if not path.is_file():
        raise AssertionError(MISSING.format(path))
    return path.read_text(encoding="utf-8")


class HeaderNotice(unittest.TestCase):
    def test_json_notice(self):
        data = json.loads(load(SCAN_JSON))
        self.assertEqual(data["schema"], "linkaudit/1")
        self.assertEqual(data["notice"]["scope"], "wikilink only")
        self.assertEqual(data["notice"]["recall"], "unmeasured")
        self.assertTrue(data["notice"]["heading_check"])

    def test_text_notice(self):
        text = load(SCAN_TEXT)
        self.assertIn("위키링크 한정", text)
        self.assertIn("wikilink only", text)
        self.assertIn("재현율 미측정", text)
        self.assertIn("recall unmeasured", text)


class MarkdownLinksCounted(unittest.TestCase):
    def test_count_is_reported_but_not_judged(self):
        data = json.loads(load(SCAN_JSON))
        expected = helpers.expected()["counts"]["markdown_links"]
        self.assertEqual(data["counts"]["markdown_links"], expected)
        self.assertGreater(data["counts"]["markdown_links"], 0)
        for row in data["findings"]:
            self.assertNotIn("markdown", row["reason"])

    def test_text_shows_the_count(self):
        text = load(SCAN_TEXT)
        self.assertIn("표준 마크다운 링크(세기만 함)", text)


class ArtifactMatchesExpectation(unittest.TestCase):
    def test_counts_and_findings(self):
        data = json.loads(load(SCAN_JSON))
        expected = helpers.expected()
        self.assertEqual(data["counts"], expected["counts"])
        self.assertEqual(helpers.strip_ids(data["findings"]), expected["findings"])

    def test_ids_are_stable_hashes(self):
        data = json.loads(load(SCAN_JSON))
        for row in data["findings"]:
            self.assertEqual(row["id"], finding_id(row["file"], row["line"], row["raw"]))

    def test_stats_landed(self):
        data = json.loads(load(SCAN_JSON))
        self.assertEqual(data["vault"]["files"], 8)
        self.assertGreater(data["vault"]["bytes"], 0)
        self.assertGreaterEqual(data["timing"]["seconds"], 0.0)
        self.assertGreaterEqual(data["timing"]["files_per_second"], 0.0)
        self.assertEqual(len(data["vault"]["manifest_sha256"]), 64)


class PrecisionArtifact(unittest.TestCase):
    def test_fixture_denominator_is_declared_too_small(self):
        data = json.loads(load(PRECISION_JSON))
        self.assertEqual(data["verdict"], "denominator_too_small")
        self.assertIsNone(data["precision_lower"])
        self.assertIsNone(data["precision_upper"])
        self.assertIn("unlabeled_reported", data)
        self.assertEqual(data["reported"], len(helpers.expected()["findings"]))


if __name__ == "__main__":
    unittest.main()
