"""기준 3·7 — 확장자 무관 해결과 NFC/NFD·대소문자 갈림."""

from __future__ import annotations

import tempfile
import unicodedata
import unittest
from pathlib import Path

from linkaudit.index import VaultIndex

from . import helpers

# 소스에 결합 문자를 그대로 넣으면 편집기가 조용히 NFC로 모을 수 있다. escape로 박는다.
NFC_NAME = "Café.md"
FOUR_FORMS = (
    "Café",    # 조합형
    "Café",   # 분해형
    "café",    # 소문자 조합형
    "CAFÉ",    # 대문자 조합형
)


class ExtensionAgnostic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = VaultIndex(helpers.VAULT)

    def test_pdf_and_png_resolve_with_and_without_extension(self):
        cases = {
            "assets/report.pdf": "assets/report.pdf",
            "report.pdf": "assets/report.pdf",
            "report": "assets/report.pdf",
            "diagram.png": "assets/diagram.png",
            "diagram": "assets/diagram.png",
            "assets/diagram.png": "assets/diagram.png",
        }
        for target, expected in cases.items():
            self.assertEqual(self.index.lookup(target), [expected], target)

    def test_path_targets_beat_name_search(self):
        self.assertEqual(self.index.lookup("notes/dup"), ["notes/dup.md"])
        self.assertEqual(self.index.lookup("archive/dup"), ["archive/dup.md"])

    def test_index_reports_files_and_bytes(self):
        self.assertEqual(len(self.index.files), 8)
        self.assertGreater(self.index.total_bytes, 0)
        self.assertIn(NFC_NAME, self.index.files)


class UnicodeAndCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = VaultIndex(helpers.VAULT)

    def test_four_forms_land_on_the_same_file(self):
        landed = {form: self.index.lookup(form) for form in FOUR_FORMS}
        for form, hits in landed.items():
            self.assertEqual(hits, [NFC_NAME], repr(form))
        self.assertEqual(len({tuple(hits) for hits in landed.values()}), 1)

    def test_decomposed_query_is_really_decomposed(self):
        self.assertNotEqual(FOUR_FORMS[0], FOUR_FORMS[1])
        self.assertEqual(len(FOUR_FORMS[1]), 5)
        self.assertEqual(unicodedata.normalize("NFC", FOUR_FORMS[1]), FOUR_FORMS[0])


if __name__ == "__main__":
    unittest.main()


class RelativeLinkPath(unittest.TestCase):
    """실볼트에서 109건이 걸렸다 — ../ 를 이름으로 착각해 파일없음으로 보고했다."""

    @classmethod
    def setUpClass(cls):
        cls.index = VaultIndex(helpers.VAULT)

    def test_parent_relative_resolves_against_source(self):
        self.assertEqual(self.index.lookup("../index", "notes/target.md"), ["index.md"])

    def test_parent_relative_reaches_sibling_folder(self):
        self.assertEqual(
            self.index.lookup("../assets/report.pdf", "notes/target.md"),
            ["assets/report.pdf"],
        )

    def test_dot_slash_resolves_in_the_same_folder(self):
        self.assertEqual(self.index.lookup("./dup", "notes/target.md"), ["notes/dup.md"])

    def test_falls_back_to_basename_when_the_relative_path_misses(self):
        # ../dup 는 루트의 dup 을 가리키는데 그런 파일이 없다. 이름으로 내려간다.
        # 후보가 둘이지만 원본이 notes/ 안이라 근접 규칙이 notes/dup 을 고른다.
        self.assertEqual(self.index.lookup("../dup", "notes/target.md"), ["notes/dup.md"])

    def test_escaping_the_vault_root_does_not_crash(self):
        self.assertEqual(self.index.lookup("../../../etc/passwd", "notes/target.md"), [])

    def test_source_stays_optional(self):
        self.assertEqual(self.index.lookup("index"), ["index.md"])


class ImplicitFolderRelativePath(unittest.TestCase):
    """`../` 없이 폴더 기준으로 쓴 경로. 실볼트에서 5건이 여기 걸렸다."""

    def test_path_without_dot_prefix_resolves_against_source_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "proj" / "sub").mkdir(parents=True)
            (root / "proj" / "sub" / "note.md").write_text("x", encoding="utf-8")
            (root / "proj" / "CLAUDE.md").write_text("x", encoding="utf-8")
            index = VaultIndex(root)
            self.assertEqual(
                index.lookup("sub/note", "proj/CLAUDE.md"), ["proj/sub/note.md"]
            )

    def test_root_relative_still_wins_over_source_relative(self):
        """기존 동작을 바꾸지 않는다 — 루트 상대가 먼저다."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sub").mkdir()
            (root / "sub" / "note.md").write_text("root", encoding="utf-8")
            (root / "proj" / "sub").mkdir(parents=True)
            (root / "proj" / "sub" / "note.md").write_text("nested", encoding="utf-8")
            index = VaultIndex(root)
            self.assertEqual(index.lookup("sub/note", "proj/CLAUDE.md"), ["sub/note.md"])

    def test_bare_name_takes_the_name_branch_then_proximity(self):
        """슬래시 없는 대상은 이름 검색이고, 후보가 여럿이면 가까운 것을 고른다."""
        index = VaultIndex(helpers.VAULT)
        self.assertEqual(index.lookup("dup", "notes/target.md"), ["notes/dup.md"])
        # 루트에서 부르면 어느 후보와도 조상을 안 나누므로 동점으로 남는다
        self.assertEqual(
            index.lookup("dup", "index.md"), ["archive/dup.md", "notes/dup.md"]
        )
