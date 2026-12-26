#!/usr/bin/env python3
"""話タイトルの全件横断監査（標準ライブラリのみ）。

使い方:
    python3 check_titles.py [--expected-count N] [--json] [--list|--manuscripts]
        [--proposals 改題案ファイル] <入力...>

入力は次のいずれか（混在可）:
  - タイトル一覧ファイル: 1行1件。「作品名｜第N話｜タイトル｜公開日時」
    のように | または ｜ 区切りで、公開日時（YYYY-MM-DD HH:MM）を含められる。
    Markdown表の行（| ... |）も読む。見出し行と表の区切り行は除く。
  - 原稿ファイル: 先頭のタイトル行（第N話 ...／# 見出し）を1件として読む。
  - フォルダ: 配下の .md / .txt を再帰的に原稿として読む。

比較前に正規化する。話数プレフィックスを除去し、半角・全角空白を統一し、
連続空白を圧縮し、前後を切り取る。空白の違いだけのタイトルは重複として扱う。

--expected-count を付けると、収集件数が期待件数と一致しない場合に失敗する。
収集漏れがある状態で「重複0件」と言わないための確認である。

重複グループでは、公開日時がある場合は公開順で残す側（先に公開する話）を決め、
残りを修正側として期限（公開日時）順に並べる。公開日時が無い場合は
残す側を決めず、グループだけを報告する。
--proposals は改題案の一覧（1行1件）で、全タイトルと案同士に対して
重なりを照合する。短い行中心の原稿を一覧と誤認しないよう、入力形式が
分かっている場合は --list（全入力を一覧として読む）または
--manuscripts（全入力を原稿として読む）を明示する。

終了コード: 重複・改題案の衝突・収集件数不一致があれば 1、なければ 0。
"""
from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

TITLE_RE = re.compile(
    r"^#?\s*第[0-9０-９]+話(?:[\s　]+|(?=[「『]))?(?:「(.+)」|『(.+)』|(.+?))\s*$")
HEADING_RE = re.compile(r"^#\s+(.+?)\s*$")
DATETIME_RE = re.compile(r"\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2})?")
TABLE_SEP_RE = re.compile(r"^\|?[\s:|-]+\|?$")


def normalize_title(title: str) -> str:
    s = re.sub(r"^#?\s*第[0-9０-９]+話[\s　]*", "", title.strip())
    s = s.strip("「」『』")
    s = re.sub(r"[\s　]+", " ", s)
    return s.strip()


def title_from_manuscript(path: Path) -> str | None:
    for line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        m = TITLE_RE.match(stripped)
        if m:
            return next(g for g in m.groups() if g)
        hm = HEADING_RE.match(stripped)
        if hm:
            return hm.group(1)
        return None
    return None


def entries_from_list(path: Path) -> list[dict]:
    entries = []
    for line_no, line in enumerate(
            path.read_text(encoding="utf-8-sig", errors="replace").splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or TABLE_SEP_RE.match(stripped):
            continue
        if stripped.startswith("- "):
            stripped = stripped[2:].strip()
        fields = [f.strip() for f in re.split(r"[|｜\t]", stripped.strip("|"))]
        fields = [f for f in fields if f]
        if not fields:
            continue
        # 見出し行らしいもの（タイトル／話数などの列名だけ）は除く
        if fields[0] in ("タイトル", "話数", "作品名", "title") and len(fields) > 1 \
                and not DATETIME_RE.search(stripped):
            continue
        when_match = DATETIME_RE.search(stripped)
        when = when_match.group(0) if when_match else None
        if when:
            fmt = "%Y-%m-%d %H:%M" if len(when) > 10 else "%Y-%m-%d"
            try:
                datetime.datetime.strptime(when.replace("T", " "), fmt)
            except ValueError:
                print(f"公開日時が不正です: {path}:{line_no}: {when}",
                      file=sys.stderr)
                raise SystemExit(2)
        # タイトル候補は、日時でも話数だけでもない最後のフィールドを優先する
        candidates = [f for f in fields
                      if not DATETIME_RE.fullmatch(f)
                      and not re.fullmatch(r"第[0-9０-９]+話", f)
                      and not re.fullmatch(r"[0-9０-９]+", f)]
        if not candidates:
            continue
        title = candidates[-1]
        m = TITLE_RE.match(title)
        if m:
            title = next(g for g in m.groups() if g)
        entries.append({
            "title": title,
            "normalized": normalize_title(title),
            "source": f"{path}:{line_no}",
            "label": stripped,
            "published_at": when,
        })
    return entries


def collect(inputs: list[Path], mode: str = "auto") -> list[dict]:
    entries: list[dict] = []
    for raw in inputs:
        if raw.is_dir():
            for path in sorted(raw.rglob("*")):
                if path.is_file() and path.suffix.lower() in (".md", ".txt"):
                    title = title_from_manuscript(path)
                    if title:
                        entries.append({
                            "title": title,
                            "normalized": normalize_title(title),
                            "source": str(path),
                            "label": title,
                            "published_at": None,
                        })
        elif raw.is_file() and mode == "list":
            entries.extend(entries_from_list(raw))
        elif raw.is_file() and mode == "manuscripts":
            manuscript_title = title_from_manuscript(raw)
            if manuscript_title:
                entries.append({
                    "title": manuscript_title,
                    "normalized": normalize_title(manuscript_title),
                    "source": str(raw),
                    "label": manuscript_title,
                    "published_at": None,
                })
        elif raw.is_file():
            # 先頭がタイトル行の原稿か、一覧ファイルかを見分ける。
            # 一覧は複数行にわたって区切りや日時を含むことが多いため、
            # 2件以上読めて、かつ原稿の本文らしい長い行が無ければ一覧として扱う。
            listed = entries_from_list(raw)
            manuscript_title = title_from_manuscript(raw)
            lines = [ln for ln in raw.read_text(
                encoding="utf-8-sig", errors="replace").splitlines() if ln.strip()]
            long_lines = sum(1 for ln in lines if len(ln) > 120)
            if len(listed) >= 2 and long_lines == 0:
                entries.extend(listed)
            elif manuscript_title:
                entries.append({
                    "title": manuscript_title,
                    "normalized": normalize_title(manuscript_title),
                    "source": str(raw),
                    "label": manuscript_title,
                    "published_at": None,
                })
            else:
                entries.extend(listed)
        else:
            print(f"入力がありません: {raw}", file=sys.stderr)
            raise SystemExit(2)
    return entries


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path, nargs="+")
    parser.add_argument("--expected-count", type=int, default=None,
                        help="収集すべき総件数。不一致なら失敗する")
    parser.add_argument("--proposals", type=Path, default=None,
                        help="改題案の一覧ファイル（1行1件）")
    parser.add_argument("--json", action="store_true")
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument("--list", action="store_true",
                            help="全入力をタイトル一覧として読む")
    mode_group.add_argument("--manuscripts", action="store_true",
                            help="全入力を原稿として読む")
    args = parser.parse_args()
    if args.expected_count is not None and args.expected_count < 0:
        print("--expected-count は0以上で指定してください", file=sys.stderr)
        return 2
    if args.proposals and not args.proposals.is_file():
        print(f"改題案ファイルがありません: {args.proposals}", file=sys.stderr)
        return 2

    mode = "list" if args.list else "manuscripts" if args.manuscripts else "auto"
    entries = collect(args.inputs, mode=mode)
    groups: dict[str, list[dict]] = defaultdict(list)
    for entry in entries:
        if entry["normalized"]:
            groups[entry["normalized"]].append(entry)
    duplicates = []
    for normalized, items in sorted(groups.items()):
        if len(items) < 2:
            continue
        dated = [i for i in items if i["published_at"]]
        keep = None
        fix = items
        if len(dated) == len(items):
            ordered = sorted(items, key=lambda i: i["published_at"])
            keep, fix = ordered[0], ordered[1:]
        duplicates.append({
            "normalized_title": normalized,
            "keep": keep,
            "fix": fix,
            "items": items,
        })
    duplicates.sort(key=lambda d: min(
        (i["published_at"] or "9999") for i in d["fix"]))

    proposal_conflicts = []
    if args.proposals:
        proposals = entries_from_list(args.proposals)
        existing = {e["normalized"] for e in entries}
        seen: dict[str, str] = {}
        for proposal in proposals:
            normalized = proposal["normalized"]
            if not normalized:
                proposal_conflicts.append({
                    "proposal": proposal["title"],
                    "reason": "正規化後に空になる",
                    "source": proposal["source"],
                })
            elif normalized in existing:
                proposal_conflicts.append({
                    "proposal": proposal["title"],
                    "reason": "既存タイトルと重なる",
                    "source": proposal["source"],
                })
            elif normalized in seen:
                proposal_conflicts.append({
                    "proposal": proposal["title"],
                    "reason": f"改題案同士で重なる（{seen[normalized]}）",
                    "source": proposal["source"],
                })
            else:
                seen[normalized] = proposal["source"]

    count_ok = (args.expected_count is None
                or len(entries) == args.expected_count)
    failed = bool(duplicates or proposal_conflicts or not count_ok)

    if args.json:
        print(json.dumps({
            "collected": len(entries),
            "expected_count": args.expected_count,
            "count_ok": count_ok,
            "duplicate_groups": duplicates,
            "proposal_conflicts": proposal_conflicts,
        }, ensure_ascii=False, indent=2))
    else:
        print(f"収集 {len(entries)}件"
              + (f" / 期待 {args.expected_count}件"
                 f"（{'一致' if count_ok else '不一致：収集漏れを疑い、重複0件を信用しない'}）"
                 if args.expected_count is not None else ""))
        print(f"正規化重複 {len(duplicates)}組")
        for dup in duplicates:
            print(f"  「{dup['normalized_title']}」 {len(dup['items'])}件")
            if dup["keep"]:
                print(f"    保持（先に公開）: {dup['keep']['label']}"
                      f" [{dup['keep']['source']}]")
                for item in dup["fix"]:
                    print(f"    修正側（期限 {item['published_at']}）:"
                          f" {item['label']} [{item['source']}]")
            else:
                for item in dup["items"]:
                    print(f"    {item['label']} [{item['source']}]")
                print("    公開日時が無いため保持側は未判定")
        if proposal_conflicts:
            print(f"改題案の衝突 {len(proposal_conflicts)}件")
            for conflict in proposal_conflicts:
                print(f"  「{conflict['proposal']}」 {conflict['reason']}"
                      f" [{conflict['source']}]")
        print("判定:", "不合格" if failed else "合格（重複なし）")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
