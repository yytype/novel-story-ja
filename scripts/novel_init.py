#!/usr/bin/env python3
"""作品フォルダに管理MD一式の雛形を生成する（標準ライブラリのみ）。

使い方: python3 novel_init.py <作品フォルダ> [--title <作品名>]

生成するファイル:
  README.md / settings.md / characters.md / plot.md / foreshadowing.md /
  continuity.md / publication.md / production.md / titles.md /
  schedule.md / checks.md

フォルダが無ければ作る（親フォルダも含む）。
生成対象のファイルが1つでも既に存在する場合は、何も書かずに停止する。

終了コード:
  0  正常
  2  フォルダ指定なし・既存ファイルあり・フォルダを作れない等の使い方エラー
"""
import argparse
import sys
from pathlib import Path


def templates(title):
    """ファイル名 → 雛形本文。内容は最小限の見出しと記入欄のみ。"""
    name = title if title else "（未定）"
    return {
        "README.md": f"""# {name}

## 概要

- 作品名: {name}
- ジャンル:
- 想定話数:
- あらすじ:

## 管理ファイル

- settings.md: 前提・世界観・用語・文体
- characters.md: 登場人物
- plot.md: 構成と話ごとの概要
- foreshadowing.md: 伏線の仕込みと回収
- continuity.md: 整合性の約束事（禁止語・人物が知らない語）
- publication.md: 投稿まわりの情報
- production.md: 制作の進め方と承認状態
- titles.md: 話タイトル一覧
- schedule.md: 投稿スケジュール
- checks.md: 点検結果（重大・軽微・未決）
""",
        "settings.md": f"""# 設定

## 前提

- 作品名: {name}
- 舞台:
- 主人公の立場:
- 物語の駆動力:

## 世界観

-

## 用語

| 用語 | 読み | 意味 | 初出話 |
| --- | --- | --- | --- |
|  |  |  |  |

## 文体・表記

- 一人称:
- 場面転換の記号:
- 表記の約束:
""",
        "characters.md": """# 登場人物

| 名前 | 読み | 年齢 | 立場 | 性格・口調 | 備考 |
| --- | --- | --- | --- | --- | --- |
|  |  |  |  |  |  |

## 人物ごとの詳細

### （名前）

- 目的:
- 弱点・秘密:
- 他人物との関係:
""",
        "plot.md": """# プロット

## 全体構成

- 序盤:
- 中盤:
- 終盤:
- 結末:

## 話ごとの概要

| 話 | 概要 | 目的・変化 | 備考 |
| --- | --- | --- | --- |
| 1 |  |  |  |
""",
        "foreshadowing.md": """# 伏線

状態は「未仕込み / 仕込み済み / 回収済み / 破棄」から書く。

| ID | 内容 | 仕込み話 | 回収予定話 | 回収話 | 状態 |
| --- | --- | --- | --- | --- | --- |
| F01 |  |  |  |  | 未仕込み |
""",
        "continuity.md": """# 整合性

## 禁止語

本文に使わない語・表記を書く。

| 禁止語 | 代わりに使う表現 | 理由 |
| --- | --- | --- |
|  |  |  |

## 人物別に知らない語

その人物がまだ知らないはずの語・事実。本文で先に使わせないための欄。

| 人物 | 知らない語・事実 | 知る話 | 備考 |
| --- | --- | --- | --- |
|  |  |  |  |

## その他の約束事

-
""",
        "publication.md": """# 投稿情報

- 投稿先:
- 作品ページ:
- あらすじ（投稿用）:
- キーワード:
- AI利用状況の申告:
- 完結設定:

## 備考

-
""",
        "production.md": """# 制作

## 承認状態

状態は「未承認 / 提案 / 承認済み」から書く。

| 項目 | 状態 | 備考 |
| --- | --- | --- |
| 企画 | 未承認 |  |
| 世界観 | 未承認 |  |
| 人物 | 未承認 |  |
| プロット | 未承認 |  |
| 本文生成 | 未承認 |  |

## 進め方

- 生成の単位:
- 点検の単位:
- 決まったこと:
""",
        "titles.md": """# 話タイトル

| 話 | タイトル | 備考 |
| --- | --- | --- |
| 1 |  |  |
""",
        "schedule.md": """# 投稿スケジュール

| 話 | 投稿日時 | 状態 | 備考 |
| --- | --- | --- | --- |
| 1 |  | 未予約 |  |
""",
        "checks.md": """# 点検結果

## 重大

-

## 軽微

-

## 未決

-
""",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="作品フォルダに管理MD一式（README/settings/characters/plot/"
        "foreshadowing/continuity/publication/production/titles/schedule/checks）の"
        "雛形を生成する。既存ファイルがあれば何も書かず停止する。"
    )
    parser.add_argument("folder", nargs="?", help="作品フォルダ")
    parser.add_argument("--title", metavar="TITLE", help="作品名（任意）")
    args = parser.parse_args(argv)

    if not args.folder:
        print("エラー: 作品フォルダを指定してください。", file=sys.stderr)
        return 2
    folder = Path(args.folder)
    if folder.exists() and not folder.is_dir():
        print(f"エラー: フォルダではないパスです: {args.folder}", file=sys.stderr)
        return 2

    files = templates(args.title)
    existing = [name for name in files if (folder / name).exists()]
    if existing:
        print(
            "エラー: 既存ファイルがあるため何も書きません: " + ", ".join(existing),
            file=sys.stderr,
        )
        return 2

    try:
        folder.mkdir(parents=True, exist_ok=True)
        for name, body in files.items():
            with open(folder / name, "x", encoding="utf-8") as fh:
                fh.write(body)
    except OSError as exc:
        print(f"エラー: 生成に失敗しました: {exc}", file=sys.stderr)
        return 2

    for name in files:
        print(folder / name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
