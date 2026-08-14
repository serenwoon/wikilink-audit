"""패키지에서 파일을 쓰는 유일한 함수. 볼트를 지키는 자리도 여기 하나뿐이다."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional


def write_text(path: Path, data: str, vault_root: Optional[Path]) -> None:
    """볼트 밖 경로에만 쓴다. 부모 디렉터리는 여기서 만든다."""
    target = Path(path).expanduser().resolve()
    if vault_root is not None:
        root = Path(vault_root).expanduser().resolve()
        if target == root or root in target.parents:
            print(
                "거부: 볼트 안으로 쓰려 했다 — {}".format(target),
                file=sys.stderr,
            )
            raise SystemExit(1)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(data)
