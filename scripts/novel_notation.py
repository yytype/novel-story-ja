#!/usr/bin/env python3
"""原稿のルビ・傍点記法を投稿媒体の記法へ変換する（標準ライブラリのみ）。

使い方: python3 novel_notation.py --to kakuyomu|pixiv <入力ファイル>
        [--out <出力ファイル>] [--strict]

入力記法（原稿側）:
  ルビ: ｜漢字《るび》  または  漢字《るび》
        後者は《の直前に続く漢字の並び全体をルビ対象とする。
  傍点: 《《傍点》》

変換仕様（媒体の一般的な記法に基づく自前定義）:
  --to kakuyomu
      ルビ: |漢字《るび》   （全角パイプ｜を半角パイプ | にする）
      傍点: 《《傍点》》     （そのまま）
  --to pixiv
      ルビ: [[rb:漢字 > るび]]
      傍点: [[emphasismark:傍点>﹅]]

警告（標準エラーに出す。変換自体が成功していれば終了コードは0、
--strict のときは警告があれば1）:
  - ルビと傍点の併用（傍点の中にルビがある等）。
    kakuyomu では両方の記法を残す。pixiv では傍点を優先し、
    ルビは対象文字だけを残して読みを落とす。
  - ルビ対象が20字超、または読みが50字超。
  - 記法が改行をまたぐ。この場合は変換せず原文を保持する。
  - 閉じ忘れ等で変換できない記法。原文を保持する。

--out を付けた場合は変換結果をそのファイルに書く
（既存ファイルは上書きせず停止する）。

終了コード:
  0  正常（警告のみの場合も含む。--strict 時は警告なしの場合のみ）
  1  --strict で警告あり
  2  入力なし・入力ファイル不在・--out が既存ファイル等の使い方エラー
"""
import argparse
import re
import sys
from pathlib import Path

RUBY_BASE_MAX = 20
RUBY_READING_MAX = 50

# 漢字（々を含む）。暗黙ルビの対象はこの並び。
KANJI_RE = re.compile(r"[々㐀-䶿一-鿿]+$")
# 明示ルビ ｜対象《読み》
EXPLICIT_RUBY_RE = re.compile(r"｜([^《》｜\n]+)《([^《》\n]+)》")
# 暗黙ルビの読み部分 《読み》
READING_RE = re.compile(r"《([^《》\n]+)》")
# 傍点の中のルビ（併用判定と内側の変換用）
INNER_RUBY_RE = re.compile(r"｜([^《》｜\n]+)《([^《》\n]+)》|([々㐀-䶿一-鿿]+)《([^《》\n]+)》")


class Converter:
    def __init__(self, text, target):
        self.text = text
        self.target = target
        self.warnings = []

    def warn(self, pos, message):
        lineno = self.text.count("\n", 0, pos) + 1
        self.warnings.append(f"警告: {lineno}行目: {message}")

    def check_ruby_length(self, pos, base, reading):
        if len(base) > RUBY_BASE_MAX:
            self.warn(pos, f"ルビ対象が{len(base)}字あります（目安{RUBY_BASE_MAX}字以下）: {base}")
        if len(reading) > RUBY_READING_MAX:
            self.warn(
                pos,
                f"ルビの読みが{len(reading)}字あります（目安{RUBY_READING_MAX}字以下）: {reading}",
            )

    def render_ruby(self, base, reading):
        if self.target == "kakuyomu":
            return f"|{base}《{reading}》"
        return f"[[rb:{base} > {reading}]]"

    def render_bouten(self, pos, inner):
        """傍点の中身を変換して傍点記法で包む。"""
        if "《" in inner and not INNER_RUBY_RE.search(inner):
            self.warn(pos, "傍点の中に変換できないルビ記法があります。原文を保持します。")
        if INNER_RUBY_RE.search(inner):
            self.warn(pos, "ルビと傍点が併用されています。媒体側で表示されない場合があります。")
            if self.target == "kakuyomu":
                inner = INNER_RUBY_RE.sub(
                    lambda m: self.render_ruby(m.group(1) or m.group(3), m.group(2) or m.group(4)),
                    inner,
                )
            else:
                # pixiv は傍点を優先し、ルビは対象文字だけ残す。
                inner = INNER_RUBY_RE.sub(lambda m: m.group(1) or m.group(3), inner)
        if self.target == "kakuyomu":
            return f"《《{inner}》》"
        return f"[[emphasismark:{inner}>﹅]]"

    def find_bouten_end(self, start):
        """傍点の閉じ》》の位置を返す。内側のルビ《読み》の》は読み飛ばす。"""
        text = self.text
        j = start
        while j < len(text):
            if text.startswith("》》", j):
                return j
            if text[j] == "《" and not text.startswith("《《", j):
                close = text.find("》", j + 1)
                if close == -1:
                    return -1
                j = close + 1
                continue
            j += 1
        return -1

    def convert(self):
        text = self.text
        out = []  # 変換済みの出力断片
        plain = []  # まだ出力していない平文。暗黙ルビはこの末尾の漢字を対象にする。

        def flush_plain():
            if plain:
                out.append("".join(plain))
                plain.clear()

        def emit(fragment):
            flush_plain()
            out.append(fragment)

        i = 0
        n = len(text)
        while i < n:
            ch = text[i]

            # 傍点 《《...》》
            if text.startswith("《《", i):
                end = self.find_bouten_end(i + 2)
                if end == -1:
                    self.warn(i, "傍点の閉じ（》》）がありません。原文を保持します。")
                    emit(text[i:])
                    i = n
                    break
                inner = text[i + 2 : end]
                if not inner:
                    self.warn(i, "傍点の中身が空です。原文を保持します。")
                    emit(text[i : end + 2])
                elif "\n" in inner:
                    self.warn(i, "傍点が改行をまたいでいます。原文を保持します。")
                    emit(text[i : end + 2])
                else:
                    emit(self.render_bouten(i, inner))
                i = end + 2
                continue

            # 明示ルビ ｜対象《読み》
            if ch == "｜":
                m = EXPLICIT_RUBY_RE.match(text, i)
                if m:
                    base, reading = m.group(1), m.group(2)
                    self.check_ruby_length(i, base, reading)
                    emit(self.render_ruby(base, reading))
                    i = m.end()
                    continue
                # 変換できない ｜: 行末まで原文保持（内側を誤変換しない）。
                line_end = text.find("\n", i)
                if line_end == -1:
                    line_end = n
                segment = text[i:line_end]
                if "《" in segment:
                    self.warn(i, "ルビの閉じ（》）がありません。原文を保持します。")
                else:
                    self.warn(i, "ルビ対象の開始（｜）に対応する《読み》がありません。原文を保持します。")
                emit(segment)
                i = line_end
                continue

            # 暗黙ルビ 漢字《読み》
            if ch == "《":
                m = READING_RE.match(text, i)
                if not m:
                    line_end = text.find("\n", i)
                    if line_end == -1:
                        line_end = n
                    self.warn(i, "ルビの閉じ（》）がありません。原文を保持します。")
                    emit(text[i:line_end])
                    i = line_end
                    continue
                reading = m.group(1)
                prev = "".join(plain)
                km = KANJI_RE.search(prev)
                if not km:
                    self.warn(
                        i,
                        "《読み》の直前にルビ対象の漢字がありません。原文を保持します。",
                    )
                    emit(m.group(0))
                    i = m.end()
                    continue
                base = km.group(0)
                plain[:] = [prev[: km.start()]] if km.start() else []
                self.check_ruby_length(i, base, reading)
                emit(self.render_ruby(base, reading))
                i = m.end()
                continue

            # 対応する開きのない閉じ
            if ch == "》":
                self.warn(i, "対応する開きのない》があります。原文を保持します。")
                plain.append(ch)
                i += 1
                continue

            plain.append(ch)
            i += 1

        flush_plain()
        return "".join(out)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="原稿のルビ記法（｜漢字《るび》／漢字《るび》）と"
        "傍点記法（《《傍点》》）を投稿媒体の記法へ変換する。"
    )
    parser.add_argument("input", nargs="?", help="入力ファイル")
    parser.add_argument(
        "--to",
        required=True,
        choices=["kakuyomu", "pixiv"],
        help="変換先の媒体",
    )
    parser.add_argument(
        "--out",
        metavar="FILE",
        help="変換結果の出力先ファイル（既存ファイルは上書きせず停止する）",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="警告がある場合に終了コード1にする",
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

    converter = Converter(src.read_text(encoding="utf-8"), args.to)
    converted = converter.convert()
    for warning in converter.warnings:
        print(warning, file=sys.stderr)

    if args.out:
        try:
            with open(args.out, "x", encoding="utf-8") as fh:
                fh.write(converted)
        except FileExistsError:
            print(
                f"エラー: 出力先が既に存在します（上書きしません）: {args.out}",
                file=sys.stderr,
            )
            return 2
    else:
        sys.stdout.write(converted)

    if args.strict and converter.warnings:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
