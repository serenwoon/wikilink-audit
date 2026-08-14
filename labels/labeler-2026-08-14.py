"""실볼트 라벨 생성기 — 2026-08-14 윈도우.

도구(linkaudit)와 별개로 구현한 독립 판정기다. 질문은 하나 —
「이 링크를 옵시디언에서 클릭하면 존재하는 파일(과 헤딩)이 열리는가」.

규칙:
- 대상 해결은 ①이름 일치(확장자 무관) ②볼트루트 기준 경로 ③링크한 파일 기준
  상대경로(../ 포함) 세 갈래를 전부 시도한다. 대소문자 무시, NFC 정규화.
- missing_file: 세 갈래 중 하나라도 닿으면 ok(도구 오탐), 전부 실패면 broken.
- missing_heading: 대상 파일의 헤딩을 코드펜스 제외로 뽑아 특수문자 제거·
  casefold 대조. 있으면 ok, 없으면 broken, 대조가 애매하면 unknown.
- ambiguous: 후보가 2개 이상 실존하므로 클릭하면 어느 하나가 열린다 → ok.
  (의도한 파일인지는 링크만으로 판정 불가 — 그 문제는 라벨이 아니라
  리포트 해석의 몫이다. labels.meta.json 참조.)

한계: 알고리즘 계열이 도구와 유사하므로 완전한 독립은 아니다. 그래서
broken 전 건과 heading 전 건은 사람이 따로 확인했고, ok 표본도 무작위로
확인했다 — 결과는 REVIEW 파일에 남긴다.
"""
import json
import re
import sys
import unicodedata
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

VAULT = Path(sys.argv[1] if len(sys.argv) > 1 else "vault")
WS = Path(__file__).resolve().parents[1]
SCAN = WS / "out" / "real-scan.json"


def norm(s: str) -> str:
    return unicodedata.normalize("NFC", s).casefold()


# ── 볼트 인덱스 (점 폴더 제외) ────────────────────────────────
files = [
    p for p in VAULT.rglob("*")
    if p.is_file() and not any(part.startswith(".") for part in p.relative_to(VAULT).parts)
]
by_name = {}
by_stem = {}
rel_map = {}          # 정규화한 상대경로(확장자 포함/제외) → 실제 존재
for p in files:
    rel = p.relative_to(VAULT)
    by_name.setdefault(norm(p.name), []).append(rel)
    by_stem.setdefault(norm(p.stem), []).append(rel)
    s = norm(str(rel).replace("\\", "/"))
    rel_map[s] = rel
    rel_map[norm(str(rel.with_suffix("")).replace("\\", "/"))] = rel


def resolve(target: str, src_file: str):
    """세 갈래 해결. 닿은 파일 상대경로 or None."""
    t = target.strip()
    if not t:
        return None
    tn = norm(t.replace("\\", "/"))
    # ① 이름/스템 일치
    if tn in by_name:
        return by_name[tn][0]
    if tn in by_stem:
        return by_stem[tn][0]
    # ② 볼트루트 기준 경로
    if tn.lstrip("/") in rel_map:
        return rel_map[tn.lstrip("/")]
    # ③ 링크한 파일 기준 상대경로 (../ 포함) — 문자열 정규화로 처리
    base = Path(src_file).parent
    parts = list(base.parts)
    for seg in t.replace("\\", "/").split("/"):
        if seg in ("", "."):
            continue
        if seg == "..":
            if parts:
                parts.pop()
        else:
            parts.append(seg)
    joined = norm("/".join(parts))
    if joined in rel_map:
        return rel_map[joined]
    return None


_HEAD = re.compile(r"^#{1,6}\s+(.+?)\s*$")


def headings_of(rel: Path) -> set[str]:
    out, fence = set(), False
    try:
        text = (VAULT / rel).read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return out
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fence = not fence
            continue
        if fence:
            continue
        m = _HEAD.match(line)
        if m:
            out.add(re.sub(r"[^\w가-힣 ]", "", m.group(1)).strip().casefold())
    return out


scan = json.loads(SCAN.read_text(encoding="utf-8"))
rows = scan["findings"]
labels = []
review = []           # 사람 확인 대상: broken 전건 + heading 전건
for row in rows:
    reason = row["reason"]
    if reason == "ambiguous":
        label, why = "ok", "후보 실존 - 클릭하면 열린다"
    elif reason == "missing_file":
        hit = resolve(row["target"], row["file"])
        if hit is not None:
            label, why = "ok", f"해결됨 → {hit}"
        else:
            label, why = "broken", "세 갈래 전부 실패"
            review.append((row, why))
    elif reason in ("missing_heading", "missing_block"):
        hit = resolve(row["target"], row["file"])
        if hit is None:
            label, why = "broken", "대상 파일 자체가 없음"
        elif reason == "missing_block":
            label, why = "unknown", "블록 앵커는 독립 대조 수단이 없다"
        else:
            want = re.sub(r"[^\w가-힣 ]", "", row.get("heading") or "").strip().casefold()
            hs = headings_of(hit)
            label = "ok" if want in hs else "broken"
            why = f"heading {'있음' if label == 'ok' else '없음'} in {hit}"
        review.append((row, why))
    else:
        label, why = "unknown", f"모르는 사유 {reason}"
        review.append((row, why))
    labels.append((row["id"], label, reason, why))

# 산출 1: 라벨 파일 (봉인 대상 - id,label 두 칸만)
with open(WS / "labels" / "labels.csv", "w", encoding="utf-8", newline="\n") as f:
    f.write("id,label\n")
    for lid, label, _, _ in sorted(labels):
        f.write(f"{lid},{label}\n")

# 산출 2: 사람 검토용 (근거 포함 - 커밋하지 않아도 됨)
with open(WS / "out" / "label-review.txt", "w", encoding="utf-8", newline="\n") as f:
    import collections
    agg = collections.Counter((r, l) for _, l, r, _ in labels)
    f.write("사유별 라벨 분포:\n")
    for (r, l), n in sorted(agg.items()):
        f.write(f"  {r:>16} -> {l:<8} {n}\n")
    f.write("\n== 사람 확인 대상 (broken 전건 + heading/block 전건) ==\n")
    for row, why in review:
        f.write(f"[{row['reason']}] {row['file']}:{row['line']}  {row['raw']}\n    {why}\n")

print("라벨", len(labels), "건 생성")
import collections
c = collections.Counter(l for _, l, _, _ in labels)
print("분포:", dict(c))
