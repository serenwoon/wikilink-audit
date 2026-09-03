"""코드 스팬과 표 안 이스케이프 — 실볼트가 둘 다 물고 왔다(2026-08-14)."""

from __future__ import annotations

import unittest

from linkaudit import parse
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


class 블록인용_안의_펜스(unittest.TestCase):
    """콜아웃 안에 펜스를 열면 그 안의 링크가 샜다 (2026-09-03).

    CommonMark 에서 블록인용은 컨테이너라 그 안의 내용이 따로 파싱된다.
    인용 안에서 연 펜스는 인용 안에서 닫힌다. 마스커가 그걸 몰라서
    `> ```bash` 안의 `[[...]]` 을 링크로 세고 있었다.

    이 결함 때문에 볼트 CLAUDE.md 에 「코드 블록을 콜아웃 안에 넣지 말 것」
    이라는 회피 규칙이 적혀 있었다. 도구가 못 읽어서 문서가 휜 자국이다.
    """

    CALLOUT = "\n".join([
        "문단의 [[살아있는링크]]",
        "",
        "> [!note] 콜아웃",
        "> ```bash",
        "> grep '[[펜스안]]' x",
        "> ```",
        "> 콜아웃 산문의 [[콜아웃산문]]",
    ])

    def test_콜아웃_안_펜스의_링크는_안_센다(self):
        targets = [link.target for link in parse.parse_links(self.CALLOUT, "t.md")]
        self.assertNotIn("펜스안", targets)

    def test_콜아웃_산문의_링크는_센다(self):
        # 인용 표시를 뗐다고 인용 안 산문까지 지우면 안 된다
        targets = [link.target for link in parse.parse_links(self.CALLOUT, "t.md")]
        self.assertIn("콜아웃산문", targets)
        self.assertIn("살아있는링크", targets)

    def test_덮은_사본은_원문과_길이가_같다(self):
        # parse_links 가 원문의 자리로 코드 여부를 판정한다. 길이가 어긋나면
        # 판정이 통째로 밀린다.
        self.assertEqual(len(parse.mask_code(self.CALLOUT)), len(self.CALLOUT))

    def test_인용_밖_펜스는_그대로_막는다(self):
        text = "```bash\ngrep '[[밖]]' x\n```\n밖의 [[살아있음]]"
        targets = [link.target for link in parse.parse_links(text, "t.md")]
        self.assertEqual(targets, ["살아있음"])

    def test_인용_안에서_연_펜스는_인용_밖에서_안_닫힌다(self):
        # 인용 안 펜스가 인용 밖 내용까지 먹으면 밖의 링크가 사라진다
        text = "\n".join(["> ```", "> 안", "밖의 [[안먹혀야함]]"])
        targets = [link.target for link in parse.parse_links(text, "t.md")]
        self.assertIn("안먹혀야함", targets)


class 코드_안에_쓴_링크(unittest.TestCase):
    """옵시디언이 링크로 만들지 않는 자리. 버리지 않고 따로 센다."""

    def test_코드_안_링크를_따로_낸다(self):
        text = "\n".join([
            "밖의 [[진짜]]",
            "> ```",
            "> 줄맞춤 목록  → [[코드안]]",
            "> ```",
        ])
        live = [l.target for l in parse.parse_links(text, "t.md")]
        dead = [l.target for l in parse.links_in_code(text, "t.md")]
        self.assertEqual(live, ["진짜"])
        self.assertEqual(dead, ["코드안"])

    def test_두_목록은_겹치지_않는다(self):
        text = "밖 [[a]] `[[b]]`\n```\n[[c]]\n```"
        live = {l.raw + str(l.line) + str(l.col) for l in parse.parse_links(text, "t.md")}
        dead = {l.raw + str(l.line) + str(l.col) for l in parse.links_in_code(text, "t.md")}
        self.assertFalse(live & dead)

    def test_둘을_합치면_원문의_모든_링크다(self):
        text = "밖 [[a]] `[[b]]`\n```\n[[c]]\n```"
        total = len(parse.WIKILINK.findall(text))
        self.assertEqual(
            len(parse.parse_links(text, "t.md")) + len(parse.links_in_code(text, "t.md")),
            total,
        )

    def test_줄번호가_맞다(self):
        text = "\n".join(["a", "> ```", "> [[코드안]]", "> ```"])
        dead = parse.links_in_code(text, "t.md")
        self.assertEqual([l.line for l in dead], [3])
