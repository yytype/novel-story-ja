#!/usr/bin/env python3
"""原稿を読み手向けの素の本文に整える（標準ライブラリのみ）。

使い方: python3 clean_read.py <入力ファイル> [--out <出力ファイル>]

行うこと:
  - HTMLコメント <!-- ... --> を除去する（行全体がコメントなら行ごと除去）
  - 内部リンク [[...]] を表示テキストにする
      [[表示テキスト]] / [[リンク先|表示テキスト]] / [[リンク先#見出し]]
  - Markdownリンク [表示テキスト](パス) を表示テキストにする
      画像 ![代替テキスト](パス) は代替テキストにする
  - 整えた本文に伏線ID（F01等）や管理用語が残っていないか検査する

標準出力には本文だけを出す。文字数の差分と警告は標準エラーに出す。
--out を付けた場合は本文をそのファイルに書く（既存ファイルは上書きしない）。

終了コード:
  0  正常（残存なし）
  1  伏線ID・管理用語・閉じていないコメントの残存あり（本文は出力する）
  2  入力なし・入力ファイル不在・--out が既存ファイル等の使い方エラー
"""
import argparse
import re
import sys
from pathlib import Path

# 伏線ID: F01, F12, f3 など。前後に英数字が続くものは単語の一部とみなす。
FORESHADOW_ID_RE = re.compile(r"(?<![A-Za-z0-9])[Ff][0-9０-９]{1,3}(?![0-9０-９])")

# 本文に残してはいけない管理用語。英字は大文字小文字を区別しない。
MANAGEMENT_TERMS = [
    "伏線",
    "細綱",
    "本話",
    "前話",
    "次話",
    "未回収",
    "回収予定",
    "continuity",
    "checks",
    "foreshadowing",
]
MANAGEMENT_RE = re.compile(
    "|".join(re.escape(term) for term in MANAGEMENT_TERMS), re.IGNORECASE
)

# 行全体がHTMLコメント（前後の空白のみ）の行。
COMMENT_LINE_RE = re.compile(r"^[ \t]*<!--.*?-->[ \t]*\r?\n", re.MULTILINE | re.DOTALL)
COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
WIKI_LINK_RE = re.compile(r"\[\[([^\[\]\n]+)\]\]")
MD_LINK_RE = re.compile(r"!?\[([^\[\]\n]*)\]\([^()\n]*\)")


def strip_comments(text):
    """HTMLコメントを除去し、(整えた本文, 閉じていないコメントの有無) を返す。"""
    text = COMMENT_LINE_RE.sub("", text)
    text = COMMENT_RE.sub("", text)
    return text, "<!--" in text


def wiki_link_text(match):
    """[[...]] の表示テキストを取り出す。"""
    inner = match.group(1)
    if "|" in inner:
        return inner.split("|", 1)[1].strip()
    return inner.split("#", 1)[0].strip()


def clean(text):
    """コメント除去とリンクのテキスト化を行い、(本文, 未閉鎖コメント有無) を返す。"""
    text, unclosed = strip_comments(text)
    text = WIKI_LINK_RE.sub(wiki_link_text, text)
    text = MD_LINK_RE.sub(lambda m: m.group(1), text)
    return text, unclosed


def find_residuals(text):
    """伏線IDと管理用語の残存を (行番号, 種別, 該当文字列) の一覧で返す。"""
    found = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        for m in FORESHADOW_ID_RE.finditer(line):
            found.append((lineno, "伏線ID", m.group(0)))
        for m in MANAGEMENT_RE.finditer(line):
            found.append((lineno, "管理用語", m.group(0)))
    found.sort(key=lambda item: item[0])
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="原稿からHTMLコメントと内部リンクを取り除き、"
        "伏線ID・管理用語の残存を検査する。本文だけを標準出力（または --out）に出す。"
    )
    parser.add_argument("input", nargs="?", help="入力ファイル")
    parser.add_argument(
        "--out",
        metavar="FILE",
        help="本文の出力先ファイル（既存ファイルは上書きせず停止する）",
    )
    args = parser.parse_args(argv)

    if not args.input:
        print("エラー: 入力ファイルを指定してください。", file=sys.stderr)
        return 2
    src = Path(args.input)
    if not src.is_file():
        print(f"エラー: 入力ファイルが見つかりません: {args.input}", file=sys.stderr)
        return 2
    if args.out and Path(args.out).exists():
        print(
            f"エラー: 出力先が既に存在します（上書きしません）: {args.out}",
            file=sys.stderr,
        )
        return 2

    original = src.read_text(encoding="utf-8")
    cleaned, unclosed = clean(original)
    residuals = find_residuals(cleaned)

    print(
        f"文字数: 入力 {len(original)} 字 → 出力 {len(cleaned)} 字"
        f"（差分 {len(cleaned) - len(original):+d} 字）",
        file=sys.stderr,
    )
    for lineno, kind, word in residuals:
        print(f"警告: {lineno}行目に{kind}「{word}」が残っています。", file=sys.stderr)
    if unclosed:
        print("警告: 閉じていないHTMLコメント（<!--）が残っています。", file=sys.stderr)

    if args.out:
        try:
            with open(args.out, "x", encoding="utf-8") as fh:
                fh.write(cleaned)
        except FileExistsError:
            print(
                f"エラー: 出力先が既に存在します（上書きしません）: {args.out}",
                file=sys.stderr,
            )
            return 2
    else:
        sys.stdout.write(cleaned)

    return 1 if (residuals or unclosed) else 0


if __name__ == "__main__":
    sys.exit(main())
