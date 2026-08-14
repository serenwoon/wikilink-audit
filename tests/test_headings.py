"""기준 5 — 코드블록·프론트매터·인용문 안의 `#`은 헤딩이 아니다."""

from __future__ import annotations

import unittest

from linkaudit.headings import block_ids, headings

from . import helpers

SAMPLE = (helpers.VAULT / "headings-sample.md").read_text(encoding="utf-8")


class RealHeadings(unittest.TestCase):
    def test_body_headings_are_found(self):
        found = headings(SAMPLE)
        self.assertIn("진짜 헤딩", found)
        self.assertIn("또 다른 진짜 헤딩", found)
        self.assertEqual(len(found), 2)

    def test_block_id_in_body_is_found(self):
        self.assertIn("realblk", block_ids(SAMPLE))


class ExcludedRegions(unittest.TestCase):
    def test_fenced_frontmatter_and_quote_are_skipped(self):
        found = headings(SAMPLE)
        for absent in (
            "코드블록 안 헤딩",
            "프론트매터 안 헤딩",
            "인용문 안 헤딩",
            "물결 울타리 안 헤딩",
        ):
            self.assertNotIn(absent, found, absent)

    def test_block_id_inside_code_fence_is_skipped(self):
        self.assertNotIn("codeblk", block_ids(SAMPLE))

    def test_frontmatter_only_document(self):
        text = "---\n# 프론트매터\n---\n\n# 본문\n"
        self.assertEqual(headings(text), {"본문"})

    def test_unclosed_fence_swallows_the_rest(self):
        text = "# 앞\n\n```\n# 안\n"
        self.assertEqual(headings(text), {"앞"})


if __name__ == "__main__":
    unittest.main()
