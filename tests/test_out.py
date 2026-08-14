"""기준 11·12 — 볼트 안으로는 못 쓰고, 없는 출력 디렉터리는 도구가 만든다."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from linkaudit.out import write_text


class RefusesToWriteIntoVault(unittest.TestCase):
    def test_nested_path_under_vault_exits_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp) / "vault"
            vault.mkdir()
            target = vault / "sub" / "scan.json"
            with self.assertRaises(SystemExit) as caught:
                write_text(target, "x", vault)
            self.assertEqual(caught.exception.code, 1)
            self.assertFalse(target.exists())
            self.assertFalse(target.parent.exists())

    def test_vault_root_itself_exits_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp) / "vault"
            vault.mkdir()
            with self.assertRaises(SystemExit) as caught:
                write_text(vault, "x", vault)
            self.assertEqual(caught.exception.code, 1)

    def test_sibling_of_vault_is_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp) / "vault"
            vault.mkdir()
            target = Path(tmp) / "vault-out" / "scan.json"
            write_text(target, "ok", vault)
            self.assertEqual(target.read_text(encoding="utf-8"), "ok")


class MakesOutputDirectory(unittest.TestCase):
    def test_two_missing_levels_are_created(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp) / "vault"
            vault.mkdir()
            target = Path(tmp) / "out" / "deep" / "scan.json"
            self.assertFalse(target.parent.exists())
            write_text(target, "첫 줄\n", vault)
            self.assertTrue(target.is_file())
            self.assertEqual(target.read_text(encoding="utf-8"), "첫 줄\n")

    def test_second_write_does_not_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp) / "vault"
            vault.mkdir()
            target = Path(tmp) / "out" / "deep" / "scan.json"
            write_text(target, "하나", vault)
            write_text(target, "둘", vault)
            self.assertEqual(target.read_text(encoding="utf-8"), "둘")

    def test_vault_root_none_skips_the_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "a" / "b.csv"
            write_text(target, "id,label\n", None)
            self.assertTrue(target.is_file())


if __name__ == "__main__":
    unittest.main()
