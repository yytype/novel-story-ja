#!/usr/bin/env python3
"""話をまたぐ重複チェック（女性向けざまぁ／恋愛プロファイルのプリセット例）。

使い方: python3 check_duplicates.py [--min-sentence N] [--allow 語,語]
    [--recursive] [--near-cross] [--reveal-term 用語 --reveal-from ファイル名]
    <原稿フォルダ> [追加のフォルダやファイル...]

与えられた全話について次を報告する。
  - 空白を正規化した地の文段落の完全重複
  - 12字以上の地の文の完全重複
  - 同一話内の近似する地の文の組（類似度0.85以上、目視確認用）
  - ため息文（ため息／溜息／息を吐／息を漏）の全件と位置

台詞段落は除外するので、決め台詞や口癖は数えない。見出し行と
場面区切り行も除外する。文分割は check_rhythm.py と同じで、
疑問符の直後に閉じ括弧だけが残る断片は文として数えない。
--allow は意図的な反復（決め台詞、リプライズ）を部分文字列で除外する。
--near-cross は話をまたぐ近似文も確認する。
--reveal-term と --reveal-from を指定すると、開示ファイルより前に
並ぶファイルへその用語が地の文・台詞を問わず漏れていれば失敗する。

完全重複の段落・文・ため息文、または開示前用語の漏れがあれば
終了コード1、なければ0。入力エラーは2。近似文の組は目視確認用に
表示するだけで終了コードを変えない。
"""
import argparse
import difflib
import re
import sys
from collections import defaultdict
from pathlib import Path

SCENE_MARKERS = {"◇◆◇", "＊", "◇◇◇", "◆◇◆", "◆ ◆ ◆", "◆◆◆", "---", "……"}
TITLE_LINE_RE = re.compile(r"^#?\s*第[0-9０-９]+話([\s　]|「|『)")
SIGH_WORDS = ("ため息", "溜息", "息を吐", "息を漏")
NEAR_SUBSTRING = 12
NEAR_RATIO = 0.85
MIN_SENTENCE = 12


def is_dialogue(p):
    return p.startswith("「") or p.startswith("（") or p.startswith("〈")


def sentences(p):
    return [s for s in re.split(r"[。！？]", p) if s.strip().strip("」』）)〉≫")]


def normalize(s):
    return re.sub(r"\s+", "", s)


def collect(paths, recursive=False):
    files = []
    missing = []
    for raw in paths:
        path = Path(raw)
        if path.is_dir():
            pattern = "**/*.md" if recursive else "*.md"
            files.extend(sorted(path.glob(pattern)))
        elif path.is_file():
            files.append(path)
        else:
            missing.append(raw)
    return files, missing


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+")
    parser.add_argument("--min-sentence", type=int, default=MIN_SENTENCE,
                        help="完全重複文の最小文字数（既定12。流れる文型では25等）")
    parser.add_argument("--allow", default="",
                        help="意図的な反復として除く語（カンマ区切り、部分一致）")
    parser.add_argument("--recursive", action="store_true",
                        help="フォルダ配下を再帰的に読む")
    parser.add_argument("--near-cross", action="store_true",
                        help="話をまたぐ近似文も確認する")
    parser.add_argument("--reveal-term", default=None,
                        help="開示話より前に出てはいけない用語")
    parser.add_argument("--reveal-from", default=None,
                        help="開示話のファイル名（このファイル以降で出てよい）")
    args = parser.parse_args()
    if args.min_sentence <= 0:
        print("--min-sentence は正の整数で指定してください", file=sys.stderr)
        return 2
    if bool(args.reveal_term) != bool(args.reveal_from):
        print("--reveal-term と --reveal-from は両方指定してください",
              file=sys.stderr)
        return 2
    allowlist = [w.strip() for w in args.allow.split(",") if w.strip()]
    files, missing = collect(args.paths, recursive=args.recursive)
    if missing:
        print(f"入力がありません: {missing}", file=sys.stderr)
        return 2
    if not files:
        print("no manuscript files found", file=sys.stderr)
        return 2
    if args.reveal_from:
        reveal_matches = [p for p in files if p.name == args.reveal_from]
        if len(reveal_matches) != 1:
            print(f"--reveal-from のファイルが対象内に"
                  f"{len(reveal_matches)}件あります: {args.reveal_from}",
                  file=sys.stderr)
            return 2

    para_locations = defaultdict(list)
    sent_locations = defaultdict(list)
    sigh_sentences = []
    all_sentences = []  # (file name, paragraph index, normalized sentence)

    for path in files:
        text = path.read_text(encoding="utf-8-sig")
        paras = [
            p.strip()
            for p in re.split(r"\r?\n[ \t]*\r?\n", text)
            if p.strip() and not p.strip().startswith("#")
            and p.strip() not in SCENE_MARKERS
            and not re.fullmatch(r"・{3,}", p.strip())
            and not TITLE_LINE_RE.match(p.strip())
            and not any(a in p for a in allowlist)
        ]
        for i, p in enumerate(paras, 1):
            if is_dialogue(p):
                continue
            para_locations[normalize(p)].append(f"{path.name}:段落{i}")
            for s in sentences(p):
                ns = normalize(s)
                if len(ns) >= args.min_sentence:
                    sent_locations[ns].append(f"{path.name}:段落{i}")
                if len(ns) >= NEAR_SUBSTRING:
                    all_sentences.append((path.name, i, ns))
                if any(w in s for w in SIGH_WORDS):
                    sigh_sentences.append((f"{path.name}:段落{i}", s.strip()))

    para_dups = {k: v for k, v in para_locations.items() if len(v) >= 2}
    sent_dups = {k: v for k, v in sent_locations.items() if len(v) >= 2}

    # Near duplicates: sentence pairs sharing a 12+ character substring.
    substring_index = defaultdict(set)
    for idx, (_, _, ns) in enumerate(all_sentences):
        seen = set()
        for j in range(len(ns) - NEAR_SUBSTRING + 1):
            sub = ns[j : j + NEAR_SUBSTRING]
            if sub not in seen:
                substring_index[sub].add(idx)
                seen.add(sub)
    near_pairs = set()
    for idxs in substring_index.values():
        if len(idxs) < 2:
            continue
        idxs = sorted(idxs)
        for a in range(len(idxs)):
            for b in range(a + 1, len(idxs)):
                ia, ib = idxs[a], idxs[b]
                if all_sentences[ia][2] == all_sentences[ib][2]:
                    continue  # exact duplicate, reported above
                if all_sentences[ia][:2] == all_sentences[ib][:2]:
                    continue  # same paragraph
                if not args.near_cross and all_sentences[ia][0] != all_sentences[ib][0]:
                    continue  # near duplicates are reviewed within one episode
                ratio = difflib.SequenceMatcher(
                    None, all_sentences[ia][2], all_sentences[ib][2]
                ).ratio()
                if ratio >= NEAR_RATIO:
                    near_pairs.add((ia, ib))

    print(f"対象 {len(files)}話 / 地の文段落 {sum(len(v) for v in para_locations.values())}件")
    print(f"地の文段落の完全重複 {len(para_dups)}種（基準0種）")
    for text_key, locs in sorted(para_dups.items(), key=lambda kv: -len(kv[1]))[:20]:
        print(f"  {locs}: {text_key[:60]}…")
    print(f"地の文の完全重複（{args.min_sentence}字以上） {len(sent_dups)}種（基準0種）")
    for text_key, locs in sorted(sent_dups.items(), key=lambda kv: -len(kv[1]))[:20]:
        print(f"  {locs}: {text_key[:60]}…")
    near_label = "話をまたぐ近似文" if args.near_cross else "同一話内の近似文"
    print(f"{near_label}の組（類似度{NEAR_RATIO}以上） {len(near_pairs)}組（要確認、書き分けが基準）")
    for ia, ib in sorted(near_pairs)[:30]:
        fa, pa, sa = all_sentences[ia]
        fb, pb, sb = all_sentences[ib]
        print(f"  {fa}:段落{pa} × {fb}:段落{pb}")
        print(f"    {sa[:60]}…")
        print(f"    {sb[:60]}…")
    sigh_exact = len(sigh_sentences) - len({normalize(s) for _, s in sigh_sentences})
    print(f"ため息文 {len(sigh_sentences)}件 / 完全一致の重複 {sigh_exact}件（基準0件）")
    for loc, s in sigh_sentences[:30]:
        print(f"  {loc}: {s[:60]}")

    reveal_hits = []
    if args.reveal_term and args.reveal_from:
        for path in files:
            if path.name == args.reveal_from:
                break
            if args.reveal_term in path.read_text(encoding="utf-8-sig"):
                reveal_hits.append(path.name)
        print(f"開示前用語「{args.reveal_term}」の漏れ {len(reveal_hits)}件"
              f"（{args.reveal_from} より前）: {reveal_hits}")
    failed = bool(para_dups or sent_dups or reveal_hits or sigh_exact)
    print("判定:", "不合格 ― 重複を書き分ける" if failed else "合格（近似文とため息文は目視で書き分けを確認）")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
