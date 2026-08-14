"""코드 스팬과 표 안 이스케이프 — 실볼트가 둘 다 물고 왔다(2026-08-14)."""

from __future__ import annotations

import unittest

from linkaudit.parse import parse_links


class CodeSpansAreNotLinks(unittest.TestCase):
    """링크 문법을 설명하는 글은 링크가 아니다.

    볼트 CLAUDE.md 두 곳이 백틱 안에서 `[[위키링크]]` 를 예시로 들었는데
    도구가 그걸 깨진 링크로 보고했다. 문서가 자기 문법을 설명하지 못하게 된다.
    """

    def test_inline_code_span_is_skipped(self):
        text = "설명: `[[위키링크]]` 처럼 쓴다.\n"
        self.assertEqual(parse_links(text, "a.md"), [])

    def test_multi_backtick_span_is_skipped(self):
        text = "``[[안쪽에 ` 가 든 예시]]`` 이렇게도 쓴다.\n"
        self.assertEqual(parse_links(text, "a.md"), [])

    def test_fenced_block_is_skipped(self):
        text = "앞\n\n```markdown\n[[예시 링크]]\n```\n\n뒤\n"
        self.assertEqual(parse_links(text, "a.md"), [])

    def test_a_real_link_on_the_same_line_still_counts(self):
        text = "`[[예시]]` 는 예시고 [[진짜]] 는 링크다.\n"
        links = parse_links(text, "a.md")
        self.assertEqual([x.target for x in links], ["진짜"])

    def test_line_numbers_survive_masking(self):
        """코드를 지우되 줄 수는 그대로 둬야 뒤쪽 링크의 줄번호가 안 밀린다."""
        text = "머리\n```\n[[코드안]]\n여러\n줄\n```\n[[본문]]\n"
        links = parse_links(text, "a.md")
        self.assertEqual([(x.target, x.line) for x in links], [("본문", 7)])

    def test_unclosed_backtick_does_not_swallow_the_rest(self):
        """닫히지 않은 백틱은 코드 스팬이 아니다 — 뒤 링크까지 먹으면 안 된다."""
        text = "열기만 한 `백틱 뒤의 [[진짜 링크]]\n"
        self.assertEqual([x.target for x in parse_links(text, "a.md")], ["진짜 링크"])


class EscapedPipeInTables(unittest.TestCase):
    """표 안에서는 별칭 구분자를 `\\|` 로 escape 한다. 그 역슬래시가 대상에 붙었다."""

    def test_escaped_pipe_does_not_leak_into_the_target(self):
        text = "| 칸 | [[대상 노트\\|보이는 이름]] |\n"
        link = parse_links(text, "a.md")[0]
        self.assertEqual(link.target, "대상 노트")
        self.assertEqual(link.alias, "보이는 이름")

    def test_plain_pipe_still_works(self):
        link = parse_links("[[대상\\|별칭]]\n", "a.md")[0]
        self.assertEqual(link.target, "대상")

    def test_target_keeping_a_real_trailing_backslash_is_not_expected(self):
        """별칭이 없으면 역슬래시를 건드리지 않는다 — 파일명에 든 것일 수 있다."""
        link = parse_links("[[대상\\]]\n", "a.md")[0]
        self.assertEqual(link.target, "대상\\")


class BackticksInsideALink(unittest.TestCase):
    """코드를 덮는 수리가 링크 안쪽까지 먹은 회귀. 실볼트에서 한 건 나왔다."""

    def test_anchor_containing_code_spans_survives(self):
        text = "→ [[#`□`만 읽고 `※`를 흘리지 않는다|0-1절]]\n"
        link = parse_links(text, "a.md")[0]
        self.assertEqual(link.heading, "`□`만 읽고 `※`를 흘리지 않는다")
        self.assertEqual(link.alias, "0-1절")

    def test_a_link_wrapped_in_code_is_still_skipped(self):
        self.assertEqual(parse_links("`[[#`가 든 것]]`\n", "a.md"), [])
