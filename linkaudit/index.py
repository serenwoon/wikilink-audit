"""볼트 파일 인덱스. 확장자 무관·NFC·대소문자 무시로 키를 만든다."""

from __future__ import annotations

import os
import unicodedata
from pathlib import Path
from typing import Dict, List

TEXT_SUFFIXES = {".md", ".markdown", ".txt", ""}
MARKDOWN_SUFFIXES = {".md", ".markdown"}


def norm(value: str) -> str:
    """NFC로 모은 뒤 대소문자를 지운다."""
    return unicodedata.normalize("NFC", value).casefold()


def _add(bucket: Dict[str, List[str]], key: str, rel: str) -> None:
    bucket.setdefault(key, []).append(rel)


class VaultIndex:
    def __init__(self, root: Path):
        self.root = Path(root).expanduser().resolve()
        self.files: List[str] = []
        self.total_bytes = 0
        self._path_ext: Dict[str, List[str]] = {}
        self._path_noext: Dict[str, List[str]] = {}
        self._name_ext: Dict[str, List[str]] = {}
        self._name_noext: Dict[str, List[str]] = {}
        self._text_cache: Dict[str, str] = {}
        self._paths: Dict[str, Path] = {}
        self._scan()

    def _scan(self) -> None:
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = sorted(
                d for d in dirnames if not d.startswith(".") and d != "__pycache__"
            )
            for name in filenames:
                if name.startswith("."):
                    continue
                full = Path(dirpath) / name
                rel = unicodedata.normalize(
                    "NFC", full.relative_to(self.root).as_posix()
                )
                self.files.append(rel)
                # 디스크 이름이 NFD인 기기가 있어 실제 경로를 따로 붙들어 둔다.
                self._paths[rel] = full
                try:
                    self.total_bytes += full.stat().st_size
                except OSError:
                    pass
        self.files.sort()
        for rel in self.files:
            stem_path = rel.rsplit(".", 1)[0] if "." in rel.rsplit("/", 1)[-1] else rel
            base = rel.rsplit("/", 1)[-1]
            stem_base = stem_path.rsplit("/", 1)[-1]
            _add(self._path_ext, norm(rel), rel)
            _add(self._path_noext, norm(stem_path), rel)
            _add(self._name_ext, norm(base), rel)
            _add(self._name_noext, norm(stem_base), rel)

    def abs_path(self, rel: str) -> Path:
        known = self._paths.get(rel)
        if known is not None:
            return known
        return self.root.joinpath(*rel.split("/"))

    @staticmethod
    def _relative_to(target: str, source: str) -> str:
        """`../` 를 원본 파일 기준으로 편다. 루트를 벗어나면 거기서 멈춘다."""
        parts = source.replace("\\", "/").split("/")[:-1]
        for segment in target.replace("\\", "/").split("/"):
            if segment in ("", "."):
                continue
            if segment == "..":
                if parts:
                    parts.pop()
                continue
            parts.append(segment)
        return "/".join(parts)

    def lookup(self, target: str, source: str | None = None) -> List[str]:
        """후보 상대경로. 경로가 든 대상은 루트 상대로 먼저 풀고 실패할 때만 이름으로 내려간다.

        `../` 로 시작하면 원본 파일 기준으로 먼저 편다. 실볼트에서 이 갈래가 없어
        109건이 파일없음으로 잘못 보고됐다(2026-08-14). 상대 해석이 빗나가면
        이름으로 내려가는 기존 갈래가 그대로 남는다 — 실측에서 두 갈래의 답이
        107건 모두 같았다.
        """
        cleaned = target.strip().replace("\\", "/")
        if source and (cleaned.startswith("../") or cleaned.startswith("./")):
            expanded = norm(self._relative_to(cleaned, source))
            for bucket in (self._path_ext, self._path_noext):
                hit = bucket.get(expanded)
                if hit:
                    return sorted(set(hit))
        while cleaned.startswith("./"):
            cleaned = cleaned[2:]
        while cleaned.startswith("../"):
            cleaned = cleaned[3:]
        cleaned = cleaned.strip("/")
        if not cleaned:
            return []
        key = norm(cleaned)
        for bucket in (self._path_ext, self._path_noext):
            hit = bucket.get(key)
            if hit:
                return sorted(set(hit))
        # 루트 상대로 못 찾은 경로형 대상은 원본 폴더 기준으로 한 번 더 본다.
        # `../` 없이 폴더 기준으로 쓴 링크가 실볼트에 5건 있었다(2026-08-14).
        if source and "/" in cleaned:
            nested = norm(self._relative_to(cleaned, source))
            for bucket in (self._path_ext, self._path_noext):
                hit = bucket.get(nested)
                if hit:
                    return sorted(set(hit))
        for bucket in (self._name_ext, self._name_noext):
            hit = bucket.get(key)
            if hit:
                return self._nearest(sorted(set(hit)), source)
        return []

    @staticmethod
    def _nearest(candidates: List[str], source: str | None) -> List[str]:
        """동명 후보 중 원본에서 가장 가까운 하나. 동점이면 전부 돌려준다.

        옵시디언은 같은 이름이 여럿일 때 원본에 가까운 것을 연다. 그걸 재현하지
        않으면 프로젝트마다 DECISIONS·OPEN_ISSUES 를 두는 볼트에서 멀쩡한 링크
        286건이 「모르겠다」로 잡힌다(2026-08-14 실측). 판정을 포기하는 것과
        동점이라 못 정하는 것은 다르다 — 후자만 남긴다.
        """
        if source is None or len(candidates) < 2:
            return candidates
        src = source.replace("\\", "/").split("/")[:-1]

        def shared(path: str) -> int:
            parts = path.split("/")[:-1]
            n = 0
            for a, b in zip(src, parts):
                if norm(a) != norm(b):
                    break
                n += 1
            return n

        best = max(shared(c) for c in candidates)
        if best == 0:                       # 조상을 하나도 공유하지 않는다
            return candidates
        winners = [c for c in candidates if shared(c) == best]
        return winners if len(winners) == 1 else candidates

    def read_text(self, rel: str) -> str:
        cached = self._text_cache.get(rel)
        if cached is not None:
            return cached
        path = self.abs_path(rel)
        try:
            data = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            data = ""
        self._text_cache[rel] = data
        return data

    def read_bytes(self, rel: str) -> bytes:
        try:
            return self.abs_path(rel).read_bytes()
        except OSError:
            return b""

    def size(self, rel: str) -> int:
        try:
            return self.abs_path(rel).stat().st_size
        except OSError:
            return 0

    def markdown_files(self) -> List[str]:
        return [
            rel
            for rel in self.files
            if ("." + rel.rsplit(".", 1)[-1]).lower() in MARKDOWN_SUFFIXES
            and "." in rel.rsplit("/", 1)[-1]
        ]

    @staticmethod
    def is_text(rel: str) -> bool:
        base = rel.rsplit("/", 1)[-1]
        suffix = ("." + base.rsplit(".", 1)[-1]).lower() if "." in base else ""
        return suffix in TEXT_SUFFIXES
