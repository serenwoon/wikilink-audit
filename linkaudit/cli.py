"""명령줄 진입점. 서브커맨드는 scan · manifest · label-csv 셋이다."""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
import time
from pathlib import Path

from . import manifest as manifest_mod
from . import out, report
from .index import VaultIndex
from .parse import count_markdown_links, links_in_code, parse_links
from .resolve import load_placeholders, resolve

DEFAULT_PLACEHOLDERS = Path("labels") / "placeholders.txt"


def _stdout_utf8() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass


def _fail(message: str) -> int:
    print("오류: {}".format(message), file=sys.stderr)
    return 1


def _load_placeholders(args) -> set:
    if args.placeholders is not None:
        path = Path(args.placeholders)
        if not path.is_file():
            raise FileNotFoundError(str(path))
        return load_placeholders(path.read_text(encoding="utf-8"))
    if DEFAULT_PLACEHOLDERS.is_file():
        return load_placeholders(DEFAULT_PLACEHOLDERS.read_text(encoding="utf-8"))
    return set()


def cmd_scan(args) -> int:
    vault = Path(args.vault)
    if not vault.is_dir():
        return _fail("볼트 디렉터리가 아니다 — {}".format(vault))

    try:
        placeholders = _load_placeholders(args)
    except FileNotFoundError as exc:
        return _fail("자리표시자 목록을 못 읽었다 — {}".format(exc))

    started = time.perf_counter()
    index = VaultIndex(vault)
    current = manifest_mod.build(index)

    if args.manifest:
        expected_path = Path(args.manifest)
        if not expected_path.is_file():
            return _fail("매니페스트 파일이 없다 — {}".format(expected_path))
        problems = manifest_mod.compare(
            current, expected_path.read_text(encoding="utf-8")
        )
        if problems:
            print(
                "매니페스트 불일치 {}건. 도구 결함이 아니라 파일 집합 차이다.".format(
                    len(problems)
                ),
                file=sys.stderr,
            )
            for line in problems[:50]:
                print("  " + line, file=sys.stderr)
            return 2

    findings = []
    in_code = []
    markdown_links = 0
    total_links = 0
    check_anchors = not args.no_heading_check
    for rel in index.markdown_files():
        text = index.read_text(rel)
        markdown_links += count_markdown_links(text)
        for link in parse_links(text, rel):
            total_links += 1
            findings.append(resolve(link, index, placeholders, check_anchors))
        # 코드 안 링크는 해석하지 않는다 — 옵시디언이 링크로 만들지 않으니
        # 「깨졌다」고 말할 수 없다. 자리만 적어 사람이 보게 한다.
        in_code.extend(links_in_code(text, rel))
    seconds = time.perf_counter() - started

    data = report.build(
        vault_path=str(index.root),
        findings=findings,
        markdown_links=markdown_links,
        total_links=total_links,
        check_anchors=check_anchors,
        files=len(index.files) if args.stats else 0,
        total_bytes=index.total_bytes if args.stats else 0,
        manifest_sha256=manifest_mod.sha256(current),
        seconds=seconds if args.stats else 0.0,
        in_code=in_code,
    )

    if args.json:
        payload = report.to_json(data)
        if args.json == "-":
            sys.stdout.write(payload)
        else:
            out.write_text(Path(args.json), payload, index.root)

    text_payload = report.to_text(data)
    if args.text:
        out.write_text(Path(args.text), text_payload, index.root)
    else:
        sys.stdout.write(text_payload)
    return 0


def cmd_manifest(args) -> int:
    vault = Path(args.vault)
    if not vault.is_dir():
        return _fail("볼트 디렉터리가 아니다 — {}".format(vault))
    index = VaultIndex(vault)
    payload = manifest_mod.build(index)
    if args.out:
        out.write_text(Path(args.out), payload, index.root)
    else:
        sys.stdout.write(payload)
    return 0


def cmd_label_csv(args) -> int:
    report_path = Path(args.report)
    if not report_path.is_file():
        return _fail("리포트 파일이 없다 — {}".format(report_path))
    try:
        data = json.loads(report_path.read_text(encoding="utf-8"))
    except ValueError as exc:
        return _fail("리포트 JSON을 못 읽었다 — {}".format(exc))

    rows = sorted(data.get("findings", []), key=lambda row: row["id"])
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["id", "file", "line", "raw"])
    for row in rows:
        writer.writerow([row["id"], row["file"], row["line"], row["raw"]])

    vault_path = (data.get("vault") or {}).get("path") or None
    out.write_text(
        Path(args.out), buffer.getvalue(), Path(vault_path) if vault_path else None
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="linkaudit", description="옵시디언 볼트의 위키링크를 점검한다."
    )
    subs = parser.add_subparsers(dest="command")

    scan = subs.add_parser("scan", help="볼트를 훑어 리포트를 낸다")
    scan.add_argument("vault")
    scan.add_argument("--json", help="기계용 JSON. '-'면 stdout")
    scan.add_argument("--text", help="사람용 텍스트. 생략하면 stdout")
    scan.add_argument("--placeholders", help="자리표시자 목록")
    scan.add_argument("--manifest", help="스캔 전 매니페스트 대조")
    scan.add_argument("--no-heading-check", action="store_true")
    scan.add_argument("--stats", action="store_true")
    scan.set_defaults(func=cmd_scan)

    man = subs.add_parser("manifest", help="볼트 매니페스트를 찍는다")
    man.add_argument("vault")
    man.add_argument("--out")
    man.set_defaults(func=cmd_manifest)

    label = subs.add_parser("label-csv", help="라벨러에게 줄 블라인드 CSV")
    label.add_argument("--report", required=True)
    label.add_argument("--out", required=True)
    label.set_defaults(func=cmd_label_csv)

    return parser


def main(argv=None) -> int:
    _stdout_utf8()
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help(sys.stderr)
        return 1
    try:
        return args.func(args)
    except OSError as exc:
        return _fail(str(exc))
