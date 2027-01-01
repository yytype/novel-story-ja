# novel_story_ja — Web小説執筆スキル

日本語Web小説の企画から投稿検証までを扱うスキル。入口は `SKILL.md`。

## 構成

```text
novel_story_ja/
  SKILL.md                          入口。優先順位・振り分け・停点・原則
  skill.yaml                        スキル定義
  references/
    core/
      long-form.md                  長編の立ち上げ・第1話・全工程パイプライン
      short-form.md                 短編の設計と仕上げ
      genres.md                     ジャンル別の約束事
      prose-and-style.md            文の仕上げ・段落・会話・書式・葛藤・表現回転
      continuity-and-audit.md       知識管理・状態台帳・10話監査・失敗パターン
      deslop-and-editing.md         AI味除去・推敲・AI語彙の4分類
      reader-simulation.md          初見読者シミュレーション・読者記憶
    profiles/
      adult-romance.md              成人向け（R18）場面の厚みと読者層の使い分け
      author-voice.md               作者文体の抽出・検証
      josei-flowing-prose.md        女性向け・流れる文プロファイル（本人の気持ち）
      josei-quality-gates.md        初回ブロック比較・説明の橋・タイトル監査・全話検証
      predelivery-gate.md           提示前チェック（プロファイル別）
      serial-formula-and-phrase-ledger.md  後悔／ざまぁ・職人自立型・必須台詞台帳
      style-metrics-example.md      男性向け異世界連載の文体指標（参考分布）
    publishing/
      publishing-and-operations.md  投稿・予約・完結・収益化・他媒体展開
      kakuyomu.md                   カクヨムの登録・AI表示・投稿頻度・予約
      alphapolis.md                 アルファポリスの市場調査・登録・予約・完結
      research-and-analysis.md      ランキング調査・ヒット作分析・資料の規則化
    operations/
      author-collaboration.md       作者への提示・承認範囲・報告の作法
      efficient-operations.md       必要行抽出・1行判定・10話監査・差分更新
      templates.md                  作品フォルダと台帳のテンプレート一式
      source-handling.md            資料の扱い・未検証数値の扱い
  scripts/
    ja_prose_check.py               文体統計・重複・AI味の手がかり検査（依存なし）
    novel_lint.py                   男性向け異世界連載の1行判定（--brief）
    novel_context.py                執筆前に必要行だけ抽出
    novel_consistency.py            欠番・ログ・伏線ID・プロット範囲の集約判定
    check_rhythm.py                 リズムゲート単体チェッカー
    check_duplicates.py             話をまたぐ重複段落・重複文・近似文の検査
    check_titles.py                 タイトル全件横断監査（正規化・収集件数・公開順）
    clean_read.py                   注釈除去・内部リンクのテキスト化・残存検査
    novel_notation.py               ルビ・傍点の媒体記法への変換
    novel_init.py                   管理MD一式の雛形生成
    test_checks.py                  合成フィクスチャによる回帰テスト
```

## 使い方

1. `SKILL.md` の振り分けに従い、必要な reference だけを読む。
2. 長編は `references/operations/templates.md` で管理MD一式を作り、文体プロファイルを1つ選んでから、第1話または第1〜5話を試作として確認して量産する。
雛形は `python3 scripts/novel_init.py <作品フォルダ> [--title <作品名>]` でも生成できる。
生成対象が1つでも既にあれば何も書かずに止まる。
3. 原稿の点検は `python3 scripts/ja_prose_check.py <原稿> [...]`。
`--json` で機械可読、`--min-chars 4000 --max-chars 5000` で文字数範囲、
`--allow 決め台詞` で重複検出の例外、`--fail-on-range` で範囲外時に exit 1。
`--require '正確な文面=回数' --fail-on-require` で決め台詞・定型句の
全ファイル合計回数を照合する。タイトル行の除外、メタ表記・タイトル重複・
会話文字率、【】メッセージ行と「……」区切り行の件数も検出する。
女性向けざまぁ／恋愛プロファイルでは `--profile zamaa --fail-on-zamaa-gate`、女性向け・流れる文プロファイルでは
`--profile josei-flow --fail-on-josei-flow-drift`、男性向け異世界連載では
`--profile male-isekai --brief`（不合格で落とす場合は
`--fail-on-male-isekai-gate`）を使う。プロファイルの数値ゲートを同時に課さない。
番号付き日本語ファイル構成では、執筆前に
`python3 scripts/novel_context.py <作品フォルダ> --ep <話数> --chars <人物>`、
視点人物の知識範囲で絞る場合は `--pov <視点人物>` を足す。
執筆後に `python3 scripts/novel_lint.py --brief <原稿>`、
10話ごとに `python3 scripts/novel_consistency.py <作品フォルダ> --from <開始> --to <終了>`
を使う。簡易判定に合格した通常話は通読しない。
投稿用本文の注釈除去と残存確認は
`python3 scripts/clean_read.py <原稿> [--out <出力>]`（残存があれば exit 1、
既存の `--out` は上書きせず exit 2）、ルビ・傍点の変換は
`python3 scripts/novel_notation.py --to kakuyomu|pixiv <原稿> [--out <出力>] [--strict]`
（`--strict` では警告があると exit 1、既存の `--out` は上書きせず exit 2）。
`scripts/check_rhythm.py \[--profile zamaa|josei-flow] <原稿> [...]`、
`scripts/check_duplicates.py \[--min-sentence 25] <原稿フォルダ>`、
タイトル監査は `scripts/check_titles.py --expected-count <総件数> <一覧や原稿...>`。
回帰テストは `python3 scripts/test_checks.py`。

## 設計方針

* 作品ごとの決定事項が常にこのスキルより優先する。数値の多くは
「合否に使うもの」と「参考分布」に分けてあり、数値合わせの水増しは禁止。
* 特定の作者・作品・アカウントに依存する情報は含めない。
投稿先の仕様は変動するため、数値は変動しうるものとして扱い、
投稿前に公式画面で再確認する手順にしている。
* 成人向けの内容は `references/profiles/adult-romance.md` に分離してある。
対象は明確な成人だけであり、未成年が関わる性的設定は扱わない。
* 文体プロファイル（一般／男性向け異世界連載／ざまぁ／流れる文）は作品ごとに1つだけ選ぶ。
段落文数・台詞の文数・区切り記号・会話比率の基準はプロファイル間で衝突するため、
衝突表（`references/core/prose-and-style.md`）で分離し、既存作品へ遡及適用しない。

## 更新履歴

* 2026-12-26：初版
* 2026-12-31：初見読者・作者文体・承認状態・記法変換等を追加
* 2027-01-02：物語の背骨・場面接続・情報格差・タイトル点検・報告の組み立て等を追加

