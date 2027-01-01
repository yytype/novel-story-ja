#!/usr/bin/env python3
"""日本語Web小説の文体統計・AI味・重複チェッカー（標準ライブラリのみ、依存なし）。

使い方:
    python3 ja_prose_check.py <原稿ファイル> [...] [--json]
        [--fail-on-sentence-rule] [--divider ---] [--exclude 語,語]
        [--subject 俺,私] [--min-chars 4000] [--max-chars 5000]
        [--dup-min 20] [--allow 決め台詞] [--fail-on-range]
        [--require '決め台詞の正確な文面=1'] [--fail-on-require]
        [--profile zamaa|josei-flow|male-isekai] [--fail-on-zamaa-gate]
        [--fail-on-josei-flow-drift] [--brief] [--fail-on-male-isekai-gate]

既定では統計と「要検討」箇所を表示するだけで exit 0。
--fail-on-sentence-rule を付けると、文ルール
（地の文で短文<=25字が半分未満、文長中央値30字以上、短文3連続なし、
60字超5%以下、80字超0）を満たさないファイルがある場合に exit 1 になる。
複数ファイルを渡すと、話をまたぐ重複文・タイトル重複と、会話段落率が
3話連続で25%未満の場合の警告も出す。先頭のタイトル行「第N話「題名」」は
本文統計から除く。メタ表記（第N話・第N章・F番号の本文混入）も拾う。
--require は決め台詞・定型句の正確な文面が全ファイル合計で
指定回数だけ出るかを照合する（必須台詞台帳用）。
【】メッセージ行と「……」だけの場面区切り行の件数も表示する。
追加チェックとして、地の文中心に空本文・見出しのみ、段落頭の全角空白、
「これにより」、段落頭接続詞とその最大連続、意義づけ表現、コロン多用、
Markdown残骸、漢語密度の近似、婉曲表現、重要性の過剰強調、美辞麗句の頻度、
「だけでなく」系と「に至るまで」、ヘッジングの重ねも表示する
（--json では prose_hints に入る。既存ゲート・終了コードには影響しない）。
--profile zamaa は女性向けざまぁ／恋愛プロファイルのリズムゲート数値
（段落文数と160字上限、平均文長、短文率、文長標準偏差と最短文、
「た」止め率と連続、「ていた」「ながら」率、同程度の長さの連続、
文頭の繰り返し、小説AI頻出表現の回数）を出し、
--fail-on-zamaa-gate で不合格時に exit 1 になる。
--profile josei-flow は女性向け・流れる文プロファイルの指標
（段落文数・段落字数、文長分布、会話文字比率と会話連続、台詞埋め込み、
会話文末の句点、「……」件数、接続助詞密度、場面記号件数）を出し、
箇条書き風への漂流指標が2つ以上重なった場合だけ
--fail-on-josei-flow-drift で exit 1 になる。単独の軽微な外れでは落とさない。
--profile male-isekai は男性向け異世界連載プロファイル
（1話5,000〜6,500字、全文平均18〜22字・中央値17字前後、会話文字比率、
◆◆◆の前後空行、短い1文段落の連続、70字超の文、台詞末の句点、重複段落、
AIっぽい候補）を判定する。--brief は1行判定だけを出し、不合格で exit 1。
--fail-on-male-isekai-gate は詳細表示のまま不合格で exit 1 にする。
一般形式の文ルール（地の文中央値30字以上など）はこのプロファイルへ適用しない。
説明文だけの平均・連続と同一話者の台詞連続は目視同定が必要なため
このスクリプトでは判定しない（references/profiles/predelivery-gate.md、
references/profiles/josei-quality-gates.md）。
保存後に件数が減っていないかの確認に使う。
文ルールは作品形式によっては当てはまらないため、既定は参考表示に徹し、
ゲートに使うのは作品の continuity で文ルールを採用した場合だけにする。

出力は手がかりであり合否判定ではない。数値に寄せるための水増し・削減は
しないこと。文分割は単純方式のため、引用内の句点・省略・小数などで
誤分割しうる。最終判断は音読・目視で行う。
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

# --- AI味の定型パターン（手がかり） ---
PATTERNS = [
    ("定型の予告", r"(物語は|本当の戦いは|すべては).{0,12}(始まったばかり|これからだ|始まる)"),
    ("定型の予告", r"誰も(まだ)?知らなかった|知る由もなかった"),
    ("対句の定型", r"ではない[。、].{0,20}のだ|ではなく、.{0,20}だった"),
    ("抽象的な判定", r"(まさに|正に).{0,15}(象徴|証|証明)"),
    ("抽象的な判定", r"言葉では言い表せない|形容しがたい"),
    ("感情の名前の連呼", r"(悲しみ|喜び|怒り|不安|絶望|希望)が(胸|心)に(押し寄せ|満ち|広が)"),
    ("比喩の定型", r"まるで.{0,15}のよう(に|な|だ|だった)"),
    ("小動作の水増し候補", r"(深呼吸をし|息を呑み|唇を噛み|拳を握りしめ|目を細め)"),
    ("説明調の接続", r"^(つまり|要するに|言い換えれば|結局のところ)"),
    ("文末の定型", r"(のであった|のである)[。．]"),
    ("大綱用語の混入", r"(伏線|細綱|本話|前話|次話)"),
    ("メタ表記の混入", r"第[0-9０-９一二三四五六七八九十百]+[話章]"),
    ("メタ表記の混入", r"(?<![A-Za-z0-9])F-?[0-9]{2,4}(?![0-9])"),
    ("同義の重ね候補", r"静かに、?そして静かに|ゆっくりと、?ゆっくりと"),
    ("静かに＋比喩動詞", r"静かに(壊れ|落ち|止ま|消え|捨て|失|漏れ)"),
    ("〜に落ちる", r"[にへ]落ち(る|た|て|ていく)"),
    ("〜から引く", r"から引(く|い|け)"),
]

# AI語彙の小説版3分類（詳細は references/core/deslop-and-editing.md）
AI_WORDS_WARN = [  # A: 要検討（抽象語・比喩用法が中心）
    "核心", "構図", "線引き", "帰結", "原初", "破綻", "定石", "既定では",
    "正本", "正典", "死活", "実測", "照合", "突き合わせ", "切り分け",
    "配線する", "値を動かす", "土台", "落とし穴", "ゲート", "無差別",
    "断定", "見落とす", "素通り", "定番",
]
AI_WORDS_INFO = [  # B: 字義なら正常（頻出と比喩だけ確認）
    "効く", "効い", "壊れ", "崩す", "崩し", "潰す", "潰し", "溶かす", "溶かし",
    "踏み込", "混ざる", "混ざっ", "穴", "漏れ", "経路", "部品", "原料",
    "検査", "入口", "道具", "事故", "見張る", "見張っ", "疑う", "疑っ",
    "太る", "太っ", "焼く", "焼い", "した瞬間",
]
# C: 小説では除外（走る、黙って、静かに、無言、門）は数えない

# 小説用AI頻出表現（references/core/deslop-and-editing.md）。
# 全面禁止ではなく、1話に同表現2回までを目安に warning として数える。
NOVEL_AI_PHRASES = [
    "瞳を揺ら", "唇を噛みしめ", "拳を握りしめ", "背筋が凍",
    "心臓が跳ね上が", "空気が凍", "静寂が支配", "言葉を失",
    "息を呑", "目を見開", "胸が締め付けられ", "涙が溢れ出",
    "運命の歯車", "新たな一歩を踏み出", "心機一転", "かけがえのない",
    "何かが音を立てて崩れ",
]

SENTENCE_RE = re.compile(r"[^。！？\n]+[。！？]?")
SHORT_TOPIC_COMMA_RE = re.compile(r"^[^、。！？「」]{1,4}は、")
SHORT_TOPIC_EXCLUDE_RE = re.compile(r"(では|には|以外は)、")
QUOTE_RE = re.compile(r"「[^」]*」|『[^』]*』")
SEPARATOR_RE = re.compile(
    r"^(---+|◇◆◇|◇+|◆+|◆◇◆|◆\s+◆\s+◆|・{3,}|\*\*\*+|―――+|＊＊＊+|＊)$")
TITLE_RE = re.compile(
    r"^#?\s*第[0-9０-９]+話(?:[\s　]+|(?=[「『]))?(?:「(.+)」|『(.+)』|(.+?))\s*$")
HEADING_RE = re.compile(r"^#\s+(.+?)\s*$")
CONNECTIVE_RE = re.compile(
    r"けれど|けれども|けど|ので|のに|ながら|まま|し、|て、|が、|から、|ため、")

# --- 追加チェック（地の文中心。台詞・内心段落と引用内は原則除く） ---
# 段落頭に来やすい接続詞・接続表現。長いものから照合する。
PARAGRAPH_HEAD_CONNECTIVES = [
    "このように", "したがって", "言い換えれば", "結局のところ", "要するに",
    "そのため", "その結果", "一方で", "加えて", "さらに", "しかし",
    "そして", "つまり", "ただし", "そもそも", "たとえば", "例えば",
    "一方", "なお", "まず", "次に", "最後に", "実際", "特に", "また",
]
# 意義づけ表現（出来事へ後付けで意味を付ける言い回し）
SIGNIFICANCE_RE = re.compile(
    r"(浮き彫りにして|示唆して|物語って|裏付けて|象徴して|明らかにして"
    r"|証明して|示して|意味して)(?:おり|いる)")
# 婉曲・迂言表現
EUPHEMISM_RE = re.compile(
    r"することができ(?:ます|ました|る|ない|た|、)"
    r"|することが可能(?:です|である|だ)"
    r"|ということが挙げられます|ことが挙げられます|挙げられます"
    r"|において重要(?:です|である|だ)"
    r"|であると考えられています|と考えられています|と考えられている"
    r"|という側面があります|という側面もある|という側面も"
    r"|であると言えます|と言えるでしょう|と言える"
    r"|ではないでしょうか|という形になります|という形です")
# 重要性の過剰強調
IMPORTANCE_RE = re.compile(
    r"重要な役割を果た(?:して|している|す|した)"
    r"|中心的な役割を果た(?:して|している|す|した)"
    r"|決定的な役割を果た(?:して|している|す|した)"
    r"|不可欠な存在|欠かせない存在|不可欠"
    r"|礎を築(?:く|いた|き|いている)"
    r"|大きく貢献(?:して|している|した|する)"
    r"|大きな貢献|重要な意味を持(?:つ|っている|った)"
    r"|画期的な|画期的|革命的な|革新的な")
# 美辞麗句（頻度を見る。長い語から照合して二重計数を避ける）
ORNATE_PHRASES = [
    "息を呑むような", "活気に満ちた", "唯一無二の", "彩り豊かな",
    "眩いばかりの", "魅力的な", "神秘的な", "幻想的な", "華やかな",
    "輝かしい", "心躍る", "圧巻の", "壮大な", "雄大な", "豊かな",
]
ORNATE_RE = re.compile("|".join(
    re.escape(p) for p in sorted(ORNATE_PHRASES, key=len, reverse=True)))
# ヘッジング（断定回避）。同一文・隣接文での重なりを見る。
HEDGE_RE = re.compile(
    r"かもしれません|かもしれない|可能性があります|可能性もあります"
    r"|可能性もある|考えられています|考えられている|考えられる"
    r"|と思われます|と思われる|ではないでしょうか"
    r"|恐れがあります|場合があります|場合もある|でしょう")
KANJI_RE = re.compile(r"[一-龯々〆ヶ]")
KANJI_RUN_RE = re.compile(r"[一-龯々〆ヶ]{4,}")
# 日本語の単語間に残った半角スペース（英単語間の空白は数えない）
JP_HALFWIDTH_SPACE_RE = re.compile(
    r"[ぁ-んァ-ヶ一-龯々] [ぁ-んァ-ヶ一-龯々]")
COLON_LEADIN_RE = re.compile(
    r"(?:以下の通り|次の通り|以下のとおり|次のとおり|以下に示す"
    r"|次のよう|以下のよう)(?:です|である|だ)?[：:]")
NOT_ONLY_RE = re.compile(r"だけでなく|だけではなく")


def _hits_in_narration(narration_clean: list[tuple[int, str]],
                       pattern: re.Pattern) -> list[dict]:
    """地の文（引用除去済み）から pattern の一致を拾う。"""
    return [{"line": n, "match": m.group(0)}
            for n, p in narration_clean for m in pattern.finditer(p)]


def _breakdown(hits: list[dict]) -> dict:
    return dict(Counter(h["match"] for h in hits).most_common())


def normalize_title(title: str) -> str:
    """タイトル比較用の正規化。話数プレフィックスと空白の違いを吸収する。"""
    s = re.sub(r"^#?\s*第[0-9０-９]+話[\s　]*", "", title.strip())
    s = s.strip("「」『』")
    s = re.sub(r"[\s　]+", " ", s)
    return s.strip()
WHITESPACE_RE = re.compile(r"[\s　]+")
EMPHASIS_QUOTE_RE = re.compile(r"「[^」]{1,20}」(?=という|と呼|とは|という名)")


def load_paragraphs(text: str) -> tuple[list[tuple[int, str]], list[tuple[int, str]]]:
    """(段落リスト, 区切り行リスト)。段落は (開始行番号, テキスト)。見出し行は除く。"""
    lines = text.splitlines()
    non_empty = [ln for ln in lines if ln.strip()]
    blank = len(lines) - len(non_empty)
    separators = [(i, ln.strip()) for i, ln in enumerate(lines, 1)
                  if SEPARATOR_RE.match(ln.strip())]
    # 空行がほとんど無い原稿（1行=1段落形式）は行ごとに段落として扱う
    if non_empty and blank < len(non_empty) * 0.2:
        paras = [(i, ln.strip()) for i, ln in enumerate(lines, 1)
                 if ln.strip() and not ln.strip().startswith("#")
                 and not SEPARATOR_RE.match(ln.strip())]
        return paras, separators
    paragraphs: list[tuple[int, str]] = []
    buf: list[str] = []
    start = 1
    for i, line in enumerate(lines, 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or SEPARATOR_RE.match(stripped):
            if buf:
                paragraphs.append((start, "".join(buf)))
                buf = []
            continue
        if stripped.startswith(("「", "『", "（", "(")):
            if buf:
                paragraphs.append((start, "".join(buf)))
                buf = []
            paragraphs.append((i, stripped))
            continue
        if not buf:
            start = i
        buf.append(stripped)
    if buf:
        paragraphs.append((start, "".join(buf)))
    return paragraphs, separators


def is_dialogue(paragraph: str) -> bool:
    return paragraph.startswith(("「", "『"))


def is_inner(paragraph: str) -> bool:
    return paragraph.startswith(("（", "("))


def sentences_of(paragraph: str) -> list[str]:
    # 「〜？」のように疑問符の直後に閉じ括弧だけが残る断片は文として数えない
    return [s.strip() for s in SENTENCE_RE.findall(paragraph)
            if s.strip(" 。！？").strip("」』）)〉≫")]


def analyse(path: Path, divider: str | None, exclude: set[str],
            subjects: list[str], dup_min: int = 20,
            allowlist: set[str] | None = None,
            min_chars: int | None = None,
            max_chars: int | None = None,
            required_phrases: list[str] | None = None) -> dict:
    allowlist = allowlist or set()
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    lines = text.splitlines()
    # 先頭のタイトル行「第N話「題名」」は本文統計から除き、題名を抽出する
    title = None
    title_line = None
    for i, ln in enumerate(lines, 1):
        if not ln.strip():
            continue
        m = TITLE_RE.match(ln.strip())
        if m:
            title = next(g for g in m.groups() if g)
            title_line = i
            lines[i - 1] = ""
            text = "\n".join(lines)
        else:
            hm = HEADING_RE.match(ln.strip())
            if hm:
                title, title_line = hm.group(1), i
        break
    paragraphs, separators = load_paragraphs(text)
    body_chars = sum(len(p) for _, p in paragraphs)
    body_chars_excl_whitespace = sum(
        len(WHITESPACE_RE.sub("", p)) for _, p in paragraphs)
    blank_lines = sum(1 for line in lines if not line.strip())
    total_lines = len(lines) or 1

    # 定型パターン（行番号つき）
    pattern_hits = []
    for i, line in enumerate(lines, 1):
        for label, pat in PATTERNS:
            for m in re.finditer(pat, line):
                pattern_hits.append({"line": i, "label": label, "match": m.group(0)})

    dialogue_paras = [p for _, p in paragraphs if is_dialogue(p)]
    inner_paras = [p for _, p in paragraphs if is_inner(p)]
    def is_bracket_message(paragraph: str) -> bool:
        return paragraph.startswith("【") and paragraph.endswith("】")

    narration_paras = [(n, p) for n, p in paragraphs
                       if not is_dialogue(p) and not is_inner(p)
                       and not is_bracket_message(p) and p != "……"]

    # 地の文の文（文ルールの対象。会話・喘ぎ・心の声の短さは効果なので除く）
    narration_sentences: list[tuple[int, str]] = []
    for line_no, para in narration_paras:
        for s in sentences_of(QUOTE_RE.sub("", para)):
            narration_sentences.append((line_no, s))
    all_sentences = [s for _, p in paragraphs for s in sentences_of(p)]

    def stats(sentences: list[str]) -> dict:
        if not sentences:
            return {"count": 0}
        lengths = [len(s) for s in sentences]
        short = sum(1 for n in lengths if n <= 25)
        over60 = sum(1 for n in lengths if n > 60)
        over80 = sum(1 for n in lengths if n > 80)
        return {
            "count": len(lengths),
            "median": statistics.median(lengths),
            "mean": round(statistics.mean(lengths), 1),
            "short_le25": short,
            "short_ratio": round(short / len(lengths), 3),
            "over60": over60,
            "over60_ratio": round(over60 / len(lengths), 3),
            "over80": over80,
        }

    # 地の文で短文が3つ以上続く箇所（段落・台詞を跨いだらリセット）
    short_runs: list[dict] = []
    run: list[tuple[int, str]] = []

    def flush_run() -> None:
        if len(run) >= 3:
            short_runs.append({"line": run[0][0],
                               "sentences": [s for _, s in run]})
        run.clear()

    for line_no, para in paragraphs:
        if is_dialogue(para) or is_inner(para):
            flush_run()
            continue
        for s in sentences_of(QUOTE_RE.sub("", para)):
            if len(s) <= 25:
                run.append((line_no, s))
            else:
                flush_run()
        flush_run()

    touten = text.count("、")
    many_touten = [
        {"line": n, "sentence": s, "touten": s.count("、")}
        for n, s in narration_sentences if s.count("、") >= 4
    ]
    short_topic = [
        {"line": n, "sentence": s}
        for n, s in narration_sentences
        if SHORT_TOPIC_COMMA_RE.match(s) and not SHORT_TOPIC_EXCLUDE_RE.search(s[:8])
    ]

    def word_hits(words: list[str]) -> list[dict]:
        hits = []
        for w in words:
            if w in exclude:
                continue
            hit_lines = [n for n, p in paragraphs if w in p]
            count = sum(p.count(w) for _, p in paragraphs)
            if count:
                hits.append({"word": w, "count": count, "lines": hit_lines[:5]})
        return sorted(hits, key=lambda h: -h["count"])

    # 同一文の重複（既定20字以上、行番号つき、allowlist除外）
    sentence_lines: dict[str, list[int]] = defaultdict(list)
    for line_no, para in paragraphs:
        for s in sentences_of(para):
            if len(s) >= dup_min and not any(a in s for a in allowlist):
                sentence_lines[s].append(line_no)
    duplicates = [{"sentence": s, "count": len(ls), "lines": ls}
                  for s, ls in sentence_lines.items() if len(ls) > 1]

    # 会話段落の連続最大（同一話者の分割・話者不明の点検用）
    max_dialogue_run = 0
    current = 0
    for _, p in paragraphs:
        current = current + 1 if is_dialogue(p) else 0
        max_dialogue_run = max(max_dialogue_run, current)

    # 4文以上の地の文段落（原則2〜3文）
    long_paragraphs = [
        {"line": n, "sentences": len(sentences_of(QUOTE_RE.sub("", p)))}
        for n, p in narration_paras
        if len(sentences_of(QUOTE_RE.sub("", p))) >= 4
    ]

    # 地の文段落への台詞埋め込み（1発話1行ルール）
    embedded_dialogue = [
        {"line": n, "paragraph": p[:60]}
        for n, p in narration_paras
        if "「" in EMPHASIS_QUOTE_RE.sub("", p)
        or "『" in EMPHASIS_QUOTE_RE.sub("", p)
    ]

    # 区切りの位置と混在
    divider_issues = []
    if separators:
        kinds = sorted({s for _, s in separators})
        families = sorted({s[0] for s in kinds})
        if len(families) > 1:
            divider_issues.append(f"区切り記号が混在しています: {kinds}")
        if divider and families != [divider.strip()[:1]]:
            divider_issues.append(f"指定の区切り {divider!r} と異なります: {kinds}")
        first_content = next((i for i, ln in enumerate(lines, 1) if ln.strip()), None)
        last_content = next((i for i in range(len(lines), 0, -1)
                             if lines[i - 1].strip()), None)
        for line_no, _ in separators:
            if line_no == first_content:
                divider_issues.append(f"{line_no}行目: 区切りが原稿の冒頭にあります")
            if line_no == last_content:
                divider_issues.append(f"{line_no}行目: 区切りが原稿の末尾にあります")
        sep_lines = [n for n, _ in separators]
        for a, b in zip(sep_lines, sep_lines[1:]):
            if all(not lines[i - 1].strip() for i in range(a + 1, b)):
                divider_issues.append(f"{a}行目と{b}行目: 区切りが連続しています")

    # 最初の台詞までの文字数
    first_dialogue_at = None
    pos = 0
    for _, p in paragraphs:
        if is_dialogue(p):
            first_dialogue_at = pos
            break
        pos += len(p)

    narration_stats = stats([s for _, s in narration_sentences])
    sentence_rule_ok = (
        narration_stats.get("count", 0) > 0
        and narration_stats["short_ratio"] < 0.5
        and narration_stats["median"] >= 30
        and not short_runs
        and narration_stats["over60_ratio"] <= 0.05
        and narration_stats["over80"] == 0
    )

    # 女性向けざまぁ／恋愛プロファイルのリズムゲート
    # 文長は句読点を除いた長さで測る（check_rhythm.py と同じ定義）
    def _clean(s: str) -> str:
        return s.strip().strip("」』）)〉≫")

    zamaa_sentences = [
        s.rstrip("。！？") for _, para in narration_paras
        for s in sentences_of(QUOTE_RE.sub("", para))
    ]
    z_lengths = [len(s) for s in zamaa_sentences]
    z_violations = []
    for line_no, para in paragraphs:
        n = len(sentences_of(para))
        if is_dialogue(para) or is_inner(para):
            if n >= 2:
                z_violations.append({"line": line_no, "issue": f"台詞段落に{n}文"})
        elif not is_bracket_message(para) and para != "……":
            if n >= 4:
                z_violations.append({"line": line_no, "issue": f"地の文段落に{n}文"})
            elif len(para) > 160:
                z_violations.append(
                    {"line": line_no, "issue": f"地の文段落が{len(para)}字"})
    if z_lengths:
        z_mean = statistics.mean(z_lengths)
        z_std = statistics.pstdev(z_lengths) if len(z_lengths) > 1 else 0.0
        z_shortest = min(z_lengths)
        z_short_ratio = sum(1 for n in z_lengths if n <= 20) / len(z_lengths)
        z_bands = {
            "25-35": round(sum(1 for n in z_lengths if 25 <= n <= 35)
                           / len(z_lengths), 3),
            "36-55": round(sum(1 for n in z_lengths if 36 <= n <= 55)
                           / len(z_lengths), 3),
            "56-75": round(sum(1 for n in z_lengths if 56 <= n <= 75)
                           / len(z_lengths), 3),
        }
        z_ta_ratio = (sum(1 for s in zamaa_sentences
                          if _clean(s).endswith("た")) / len(zamaa_sentences))
        z_teita_ratio = (sum(1 for s in zamaa_sentences
                             if _clean(s).endswith("ていた"))
                         / len(zamaa_sentences))
        z_nagara_ratio = (sum(1 for s in zamaa_sentences if "ながら" in s)
                          / len(zamaa_sentences))
    else:
        z_mean = z_std = z_short_ratio = 0.0
        z_shortest = 0
        z_bands = {}
        z_ta_ratio = z_teita_ratio = z_nagara_ratio = 0.0
    z_ta_run_max = z_run = 0
    z_similar_max = z_similar = 0
    z_prev_len = None
    for _, para in paragraphs:
        if is_dialogue(para) or is_inner(para):
            z_run = 0
            z_similar, z_prev_len = 0, None
            continue
        if is_bracket_message(para) or para == "……":
            continue
        for s in sentences_of(QUOTE_RE.sub("", para)):
            body = s.rstrip("。！？")
            z_run = z_run + 1 if _clean(body).endswith("た") else 0
            z_ta_run_max = max(z_ta_run_max, z_run)
            if z_prev_len is not None and abs(len(body) - z_prev_len) <= 8:
                z_similar += 1
            else:
                z_similar = 1
            z_similar_max = max(z_similar_max, z_similar)
            z_prev_len = len(body)
    opening_counter = Counter(
        m.group(0) for s in zamaa_sentences
        if (m := re.match(r"^[^、。！？「」]{1,6}は", s.strip())))
    zamaa_gate = {
        "paragraph_violations": z_violations,
        "mean_sentence_length": round(z_mean, 1),
        "sentence_length_std": round(z_std, 2),
        "shortest_sentence": z_shortest,
        "short_le20_ratio": round(z_short_ratio, 3),
        "length_bands": z_bands,
        "ta_ratio": round(z_ta_ratio, 3),
        "ta_run_max": z_ta_run_max,
        "teita_ratio": round(z_teita_ratio, 3),
        "nagara_ratio": round(z_nagara_ratio, 3),
        "similar_length_run_max": z_similar_max,
        "repeated_openings": [
            {"opening": w, "count": c}
            for w, c in opening_counter.most_common(5) if c >= 3],
        "novel_ai_phrases": [
            {"phrase": ph, "count": text.count(ph)}
            for ph in NOVEL_AI_PHRASES if text.count(ph)],
    }
    zamaa_gate["ok"] = bool(
        z_lengths and not z_violations and z_mean >= 28
        and z_short_ratio <= 0.15 and z_std >= 9 and z_shortest < 40
        and z_ta_ratio <= 0.85 and z_ta_run_max <= 3
        and z_teita_ratio <= 0.15 and z_nagara_ratio <= 0.15
        and z_similar_max <= 3)


    # 女性向け・流れる文プロファイルの指標（数値は目安。漂流は複合で判定）
    flow_sentences = [
        s.rstrip("。！？") for _, para in narration_paras
        for s in sentences_of(QUOTE_RE.sub("", para))
    ]
    flow_lengths = [len(s) for s in flow_sentences]
    flow_para_counts = [
        len(sentences_of(QUOTE_RE.sub("", para))) for _, para in narration_paras
    ]
    flow_para_chars = [
        len(WHITESPACE_RE.sub("", para)) for _, para in narration_paras
    ]
    dialogue_chars_flow = sum(
        len(WHITESPACE_RE.sub("", para)) for para in dialogue_paras)
    dialogue_ratio_flow = (
        dialogue_chars_flow / body_chars_excl_whitespace
        if body_chars_excl_whitespace else 0.0)
    connective_count = len(CONNECTIVE_RE.findall(text))
    connective_density = (
        connective_count / body_chars_excl_whitespace * 1000
        if body_chars_excl_whitespace else 0.0)
    flow_mean = statistics.mean(flow_lengths) if flow_lengths else 0.0
    flow_std = (statistics.pstdev(flow_lengths)
                if len(flow_lengths) > 1 else 0.0)
    flow_spp = statistics.mean(flow_para_counts) if flow_para_counts else 0.0
    flow_one_ratio = (
        flow_para_counts.count(1) / len(flow_para_counts)
        if flow_para_counts else 0.0)
    drift_indicators = []
    if flow_lengths and (flow_mean < 28 or flow_std < 8):
        drift_indicators.append(
            f"文長平均{flow_mean:.1f}字・標準偏差{flow_std:.1f}（短い／均一）")
    if flow_para_counts and flow_spp < 2.5:
        drift_indicators.append(f"地の文段落あたり平均{flow_spp:.2f}文")
    if flow_para_counts and flow_one_ratio > 0.15:
        drift_indicators.append(f"1文だけの地の文段落{flow_one_ratio:.0%}")
    if body_chars_excl_whitespace and connective_density < 15:
        drift_indicators.append(
            f"接続助詞密度{connective_density:.1f}/1000字")
    if dialogue_ratio_flow > 0.35 and max_dialogue_run >= 4:
        drift_indicators.append(
            f"会話文字率{dialogue_ratio_flow:.0%}・会話連続最大{max_dialogue_run}")
    josei_flow = {
        "mean_sentence_length": round(flow_mean, 1),
        "median_sentence_length": (
            statistics.median(flow_lengths) if flow_lengths else 0),
        "sentence_length_std": round(flow_std, 2),
        "length_bands": {
            "le20": round(sum(1 for n in flow_lengths if n <= 20)
                          / len(flow_lengths), 3) if flow_lengths else 0,
            "21-40": round(sum(1 for n in flow_lengths if 21 <= n <= 40)
                           / len(flow_lengths), 3) if flow_lengths else 0,
            "41-60": round(sum(1 for n in flow_lengths if 41 <= n <= 60)
                           / len(flow_lengths), 3) if flow_lengths else 0,
            "ge61": round(sum(1 for n in flow_lengths if n >= 61)
                          / len(flow_lengths), 3) if flow_lengths else 0,
        },
        "narration_paragraphs": len(narration_paras),
        "sentences_per_narration_paragraph": round(flow_spp, 2),
        "one_sentence_narration_paragraph_ratio": round(flow_one_ratio, 3),
        "mean_narration_paragraph_chars": round(
            statistics.mean(flow_para_chars), 1) if flow_para_chars else 0,
        "paragraph_chars_120_220_ratio": round(
            sum(1 for n in flow_para_chars if 120 <= n <= 220)
            / len(flow_para_chars), 3) if flow_para_chars else 0,
        "dialogue_char_ratio": round(dialogue_ratio_flow, 3),
        "max_consecutive_dialogue_paragraphs": max_dialogue_run,
        "embedded_dialogue_count": len(embedded_dialogue),
        "multi_sentence_dialogue_paragraphs": sum(
            1 for para in dialogue_paras if len(sentences_of(para)) >= 2),
        "dialogue_final_period_count": sum(
            1 for para in dialogue_paras if para.rstrip().endswith("。」")),
        "ellipsis_units": text.count("……"),
        "connective_count": connective_count,
        "connective_density_per_1000": round(connective_density, 1),
        "scene_marker_count": len(separators),
        "scene_markers": sorted({s for _, s in separators}),
        "drift_indicators": drift_indicators,
        "drift": len(drift_indicators) >= 2,
    }

    bracket_message_lines = [
        {"line": i, "text": ln.strip()}
        for i, ln in enumerate(lines, 1)
        if ln.strip().startswith("【") and ln.strip().endswith("】")
    ]
    scene_divider_lines = [
        i for i, ln in enumerate(lines, 1) if ln.strip() == "……"
    ]
    required_phrase_counts = {
        phrase: sum(p.count(phrase) for _, p in paragraphs)
        for phrase in (required_phrases or [])
    }
    dialogue_chars = sum(len(WHITESPACE_RE.sub("", p)) for p in dialogue_paras)
    range_ok = ((min_chars is None or body_chars_excl_whitespace >= min_chars)
                and (max_chars is None or body_chars_excl_whitespace <= max_chars))
    ai_words_warn = word_hits(AI_WORDS_WARN)

    # 男性向け異世界連載プロファイル（novel_lint.py --brief と同じ考え方）
    male_lengths = [len(s) for s in all_sentences]
    male_mean = statistics.mean(male_lengths) if male_lengths else 0.0
    male_median = statistics.median(male_lengths) if male_lengths else 0
    male_dialogue_ratio = (dialogue_chars / body_chars_excl_whitespace
                           if body_chars_excl_whitespace else 0.0)
    male_issues: list[str] = []
    if not (5000 <= body_chars_excl_whitespace <= 6500):
        male_issues.append(
            f"字数{body_chars_excl_whitespace}が5000-6500の範囲外")
    if male_lengths and (male_mean < 16 or male_mean > 23):
        male_issues.append(f"1文平均{male_mean:.1f}字(目安18-22)")
    if male_lengths and (male_median < 14 or male_median > 21):
        male_issues.append(f"1文中央値{male_median:.0f}字(目安17前後)")
    if male_dialogue_ratio < 0.12 or male_dialogue_ratio > 0.45:
        male_issues.append(
            f"会話比率{male_dialogue_ratio:.2f}(目安0.20-0.35、作品型で調整)")
    male_seps = [(line_no, s) for line_no, s in separators if s == "◆◆◆"]
    other_seps = [(line_no, s) for line_no, s in separators if s != "◆◆◆"]
    if other_seps:
        male_issues.append(
            f"場面区切りが◆◆◆以外 行{[x[0] for x in other_seps[:5]]}")
    bad_sep = [line_no for line_no, _ in male_seps
               if line_no <= 1 or line_no > len(lines)
               or lines[line_no - 2].strip()
               or (line_no < len(lines) and lines[line_no].strip())]
    if bad_sep:
        male_issues.append(f"◆◆◆前後の空行なし 行{bad_sep[:5]}")
    streak = worst_streak = 0
    for _, para in paragraphs:
        if is_dialogue(para) or is_inner(para) or is_bracket_message(para):
            streak = 0
        elif len(sentences_of(para)) <= 1 and len(para) < 30:
            streak += 1
            worst_streak = max(worst_streak, streak)
        else:
            streak = 0
    if worst_streak >= 4:
        male_issues.append(f"短い1文段落が{worst_streak}連続")
    long_sentence_lines = sorted({
        line_no for line_no, para in paragraphs
        for s in sentences_of(para) if len(s) > 70})
    if long_sentence_lines:
        male_issues.append(f"70字超の文 行{long_sentence_lines[:5]}")
    if text.count("「") != text.count("」") or text.count("『") != text.count("』"):
        male_issues.append("かぎかっこの数が合わない")
    quote_period_lines = [i for i, line in enumerate(lines, 1) if "。」" in line]
    if quote_period_lines:
        male_issues.append(f"台詞末の句点 行{quote_period_lines[:5]}")
    seen_paras: set[str] = set()
    duplicate_paras = 0
    for _, para in paragraphs:
        if para in seen_paras and len(para) > 20:
            duplicate_paras += 1
        seen_paras.add(para)
    if duplicate_paras:
        male_issues.append(f"重複段落{duplicate_paras}件")
    ai_candidate_total = sum(x["count"] for x in ai_words_warn)
    if ai_candidate_total > 5:
        top = ",".join(f"{x['word']}x{x['count']}" for x in ai_words_warn[:3])
        male_issues.append(f"AIっぽい候補{ai_candidate_total}件({top})")
    male_isekai = {
        "ok": not male_issues,
        "issues": male_issues,
        "body_chars_excl_whitespace": body_chars_excl_whitespace,
        "mean_sentence_length": round(male_mean, 1),
        "median_sentence_length": male_median,
        "dialogue_char_ratio": round(male_dialogue_ratio, 3),
        "scene_count": len(male_seps) + 1,
        "scene_separator_count": len(male_seps),
        "short_one_sentence_paragraph_streak_max": worst_streak,
        "duplicate_paragraphs": duplicate_paras,
        "ai_candidate_total": ai_candidate_total,
    }

    # --- 追加チェック（表示・JSONのみ。既存ゲート・終了コードには影響しない） ---
    # 地の文から引用内を除いたもの。台詞・内心段落は narration_paras に含まれない。
    narration_clean = [(n, QUOTE_RE.sub("", p)) for n, p in narration_paras]
    narration_text = "".join(p for _, p in narration_clean)
    narration_chars = len(WHITESPACE_RE.sub("", narration_text))

    def per_1000(count: int) -> float:
        return round(count / narration_chars * 1000, 2) if narration_chars else 0

    # 空本文・見出しのみ・極端に短い本文
    heading_lines = [i for i, ln in enumerate(lines, 1)
                     if ln.strip().startswith("#")]
    empty_warning = None
    if not paragraphs or body_chars_excl_whitespace == 0:
        if heading_lines or title:
            empty_warning = "タイトル・見出しだけで本文段落がありません"
        else:
            empty_warning = "本文が空です"
    elif body_chars_excl_whitespace < 200:
        empty_warning = (f"本文が{body_chars_excl_whitespace}字と極端に短いです"
                         "（200字未満）")

    # 段落頭の全角空白（地の文の行のみ。台詞・内心の行は除く）
    fullwidth_indent_lines = [
        i for i, ln in enumerate(lines, 1)
        if ln.startswith("　") and ln.strip()
        and not ln.strip().startswith(("「", "『", "（", "("))]

    kore_ni_yori_hits = _hits_in_narration(
        narration_clean, re.compile(r"これにより"))

    # 段落頭接続詞の回数と最大連続（台詞・内心段落で連続は切れる）
    head_connective_counts: Counter = Counter()
    head_run = head_run_max = 0
    for _, para in paragraphs:
        word = None
        if not is_dialogue(para) and not is_inner(para) \
                and not is_bracket_message(para) and para != "……":
            stripped = para.lstrip("　 ")
            for cand in PARAGRAPH_HEAD_CONNECTIVES:
                if stripped.startswith(cand):
                    rest = stripped[len(cand):]
                    # 「また」は読点・空白が続く場合だけ接続詞として数える
                    if cand == "また" and not rest.startswith(("、", " ", "　")):
                        continue
                    word = cand
                    break
        if word:
            head_connective_counts[word] += 1
            head_run += 1
            head_run_max = max(head_run_max, head_run)
        else:
            head_run = 0

    significance_hits = _hits_in_narration(narration_clean, SIGNIFICANCE_RE)
    euphemism_hits = _hits_in_narration(narration_clean, EUPHEMISM_RE)
    importance_hits = _hits_in_narration(narration_clean, IMPORTANCE_RE)
    ornate_hits = _hits_in_narration(narration_clean, ORNATE_RE)
    not_only_hits = _hits_in_narration(narration_clean, NOT_ONLY_RE)
    itaru_made_hits = _hits_in_narration(
        narration_clean, re.compile(r"に至るまで"))

    # コロン多用（行末コロンと「以下の通りです：」型）
    colon_line_end_lines = [
        i for i, ln in enumerate(lines, 1)
        if ln.strip().endswith(("：", ":"))
        and not ln.strip().startswith(("「", "『", "（", "(", "#"))]
    colon_leadin_hits = _hits_in_narration(narration_clean, COLON_LEADIN_RE)
    colon_total = narration_text.count("：") + narration_text.count(":")

    # Markdown残骸（行頭#は先頭タイトル見出しを除いた残りを数える）
    markdown_bold_hits = _hits_in_narration(
        narration_clean, re.compile(r"\*\*"))
    halfwidth_space_hits = _hits_in_narration(
        narration_clean, JP_HALFWIDTH_SPACE_RE)
    slash_hits = _hits_in_narration(narration_clean, re.compile(r"／"))
    heading_residual_lines = [
        i for i in heading_lines if i != title_line]

    # 漢語密度の近似（地の文の漢字比率と漢字4字以上の連続）
    kanji_count = len(KANJI_RE.findall(narration_text))
    kanji_runs = KANJI_RUN_RE.findall(narration_text)
    kanji_run_examples = list(dict.fromkeys(kanji_runs))[:10]

    # ヘッジングの重ね（同一文に2つ以上、または同一段落の隣接文に各1つ以上）
    hedge_stacks: list[dict] = []
    for line_no, para in narration_clean:
        para_sentences = sentences_of(para)
        hedge_lists = [HEDGE_RE.findall(s) for s in para_sentences]
        for s, hedges in zip(para_sentences, hedge_lists):
            if len(hedges) >= 2:
                hedge_stacks.append({"line": line_no, "kind": "同一文",
                                     "hedges": hedges, "text": s[:80]})
        for idx in range(len(para_sentences) - 1):
            if hedge_lists[idx] and hedge_lists[idx + 1] \
                    and len(hedge_lists[idx]) < 2 \
                    and len(hedge_lists[idx + 1]) < 2:
                hedge_stacks.append({
                    "line": line_no, "kind": "隣接文",
                    "hedges": hedge_lists[idx] + hedge_lists[idx + 1],
                    "text": (para_sentences[idx]
                             + para_sentences[idx + 1])[:80]})

    prose_hints = {
        "empty_body_warning": empty_warning,
        "heading_lines": heading_lines,
        "body_paragraph_count": len(paragraphs),
        "fullwidth_indent": {
            "count": len(fullwidth_indent_lines),
            "lines": fullwidth_indent_lines,
        },
        "kore_ni_yori": {
            "count": len(kore_ni_yori_hits),
            "lines": [h["line"] for h in kore_ni_yori_hits],
        },
        "paragraph_head_connectives": {
            "total": sum(head_connective_counts.values()),
            "counts": dict(head_connective_counts.most_common()),
            "max_consecutive": head_run_max,
        },
        "significance_expressions": {
            "count": len(significance_hits),
            "breakdown": _breakdown(significance_hits),
            "hits": significance_hits[:20],
        },
        "colons": {
            "line_end_count": len(colon_line_end_lines),
            "line_end_lines": colon_line_end_lines,
            "leadin_count": len(colon_leadin_hits),
            "leadin_hits": colon_leadin_hits[:20],
            "total_in_narration": colon_total,
            "per_1000_narration_chars": per_1000(colon_total),
        },
        "markdown_residue": {
            "bold_markers": {
                "count": len(markdown_bold_hits),
                "lines": [h["line"] for h in markdown_bold_hits]},
            "halfwidth_space_between_japanese": {
                "count": len(halfwidth_space_hits),
                "lines": [h["line"] for h in halfwidth_space_hits],
                "examples": [h["match"] for h in halfwidth_space_hits[:10]]},
            "fullwidth_slash": {
                "count": len(slash_hits),
                "lines": [h["line"] for h in slash_hits]},
            "heading_residual": {
                "count": len(heading_residual_lines),
                "lines": heading_residual_lines},
        },
        "kanji_density": {
            "narration_chars_excl_whitespace": narration_chars,
            "kanji_count": kanji_count,
            "kanji_ratio": round(kanji_count / narration_chars, 3)
            if narration_chars else 0,
            "kanji_run_4plus_count": len(kanji_runs),
            "kanji_run_4plus_examples": kanji_run_examples,
        },
        "euphemisms": {
            "count": len(euphemism_hits),
            "breakdown": _breakdown(euphemism_hits),
            "hits": euphemism_hits[:20],
        },
        "importance_emphasis": {
            "count": len(importance_hits),
            "breakdown": _breakdown(importance_hits),
            "hits": importance_hits[:20],
        },
        "ornate_phrases": {
            "count": len(ornate_hits),
            "per_1000_narration_chars": per_1000(len(ornate_hits)),
            "breakdown": _breakdown(ornate_hits),
        },
        "not_only": {
            "count": len(not_only_hits),
            "per_1000_narration_chars": per_1000(len(not_only_hits)),
            "breakdown": _breakdown(not_only_hits),
            "lines": [h["line"] for h in not_only_hits],
        },
        "itaru_made": {
            "count": len(itaru_made_hits),
            "lines": [h["line"] for h in itaru_made_hits],
        },
        "hedge_stacks": hedge_stacks,
    }
    return {
        "file": str(path),
        "title": title,
        "body_chars": body_chars,
        "body_chars_excl_whitespace": body_chars_excl_whitespace,
        "char_range_ok": range_ok,
        "period_count": text.count("。"),
        "dialogue_char_ratio": round(dialogue_chars / body_chars_excl_whitespace, 3)
        if body_chars_excl_whitespace else 0,
        "inner_paragraph_ratio": round(len(inner_paras) / len(paragraphs), 3)
        if paragraphs else 0,
        "paragraphs": len(paragraphs),
        "blank_line_ratio": round(blank_lines / total_lines, 3),
        "dialogue_paragraph_ratio": round(len(dialogue_paras) / len(paragraphs), 3)
        if paragraphs else 0,
        "max_consecutive_dialogue_paragraphs": max_dialogue_run,
        "first_dialogue_at_chars": first_dialogue_at,
        "heart_count": text.count("♡"),
        "bracket_open_count": text.count("【"),
        "bracket_message_lines": bracket_message_lines,
        "scene_divider_dot_lines": scene_divider_lines,
        "required_phrase_counts": required_phrase_counts,
        "subject_counts": {s: text.count(s) for s in subjects},
        "narration_sentences": narration_stats,
        "all_sentences": stats(all_sentences),
        "touten_per_1000": round(touten / body_chars * 1000, 1) if body_chars else 0,
        "pattern_hits": pattern_hits,
        "short_sentence_runs_3plus": short_runs,
        "sentences_with_4plus_touten": many_touten,
        "short_topic_comma": short_topic,
        "long_paragraphs_4plus_sentences": long_paragraphs,
        "embedded_dialogue_in_narration": embedded_dialogue,
        "divider_issues": divider_issues,
        "ai_words_warn": ai_words_warn,
        "ai_words_info": word_hits(AI_WORDS_INFO),
        "duplicate_sentences_20plus": duplicates,
        "ellipsis_odd": text.count("…") % 2 == 1,
        "dash_odd": text.count("―") % 2 == 1,
        "exclamation_runs": len(re.findall(r"[！？]{2,}", text)),
        "sentence_rule_ok": sentence_rule_ok,
        "zamaa_gate": zamaa_gate,
        "josei_flow": josei_flow,
        "male_isekai": male_isekai,
        "prose_hints": prose_hints,
        "normalized_title": normalize_title(title) if title else None,
        "_sentences_dup": {s: ls for s, ls in sentence_lines.items()},
    }


def print_prose_hints(r: dict) -> None:
    """追加チェックの表示（地の文中心。合否には使わない手がかり）。"""
    ph = r.get("prose_hints")
    if not ph:
        return
    print("-- 追加チェック（地の文中心、台詞・内心は原則除外）")
    if ph["empty_body_warning"]:
        print(f"-- 空本文・見出しのみ警告: {ph['empty_body_warning']}"
              f"（見出し行 {ph['heading_lines']} / 本文段落"
              f" {ph['body_paragraph_count']}）")
    fi = ph["fullwidth_indent"]
    print(f"  段落頭の全角空白: {fi['count']}件 行{fi['lines'][:10]}")
    kn = ph["kore_ni_yori"]
    print(f"  「これにより」: {kn['count']}件 行{kn['lines'][:10]}")
    hc = ph["paragraph_head_connectives"]
    print(f"  段落頭接続詞: 合計{hc['total']}回 {hc['counts']}"
          f" / 最大連続{hc['max_consecutive']}段落")
    se = ph["significance_expressions"]
    print(f"  意義づけ表現: {se['count']}件 {se['breakdown']}")
    co = ph["colons"]
    print(f"  コロン: 行末{co['line_end_count']}件 行{co['line_end_lines'][:10]}"
          f" / 「以下の通りです：」型{co['leadin_count']}件"
          f" / 地の文内合計{co['total_in_narration']}件"
          f"（{co['per_1000_narration_chars']}/1000字）")
    md = ph["markdown_residue"]
    print(f"  Markdown残骸: ** {md['bold_markers']['count']}件"
          f" 行{md['bold_markers']['lines'][:10]}"
          f" / 単語間の半角スペース"
          f" {md['halfwidth_space_between_japanese']['count']}件"
          f" 行{md['halfwidth_space_between_japanese']['lines'][:10]}"
          f" / ／並列 {md['fullwidth_slash']['count']}件"
          f" 行{md['fullwidth_slash']['lines'][:10]}"
          f" / 行頭#見出し残り {md['heading_residual']['count']}件"
          f" 行{md['heading_residual']['lines'][:10]}")
    kd = ph["kanji_density"]
    print(f"  漢語密度（近似）: 地の文の漢字比率 {kd['kanji_ratio']:.0%}"
          f"（漢字{kd['kanji_count']}字/地の文"
          f"{kd['narration_chars_excl_whitespace']}字）"
          f" / 漢字4字以上の連続 {kd['kanji_run_4plus_count']}件"
          f" 例{kd['kanji_run_4plus_examples']}")
    eu = ph["euphemisms"]
    print(f"  婉曲表現: {eu['count']}件 {eu['breakdown']}")
    im = ph["importance_emphasis"]
    print(f"  重要性の過剰強調: {im['count']}件 {im['breakdown']}")
    orn = ph["ornate_phrases"]
    print(f"  美辞麗句: {orn['count']}件"
          f"（{orn['per_1000_narration_chars']}/1000字）{orn['breakdown']}")
    no = ph["not_only"]
    it = ph["itaru_made"]
    print(f"  「だけでなく」系: {no['count']}件"
          f"（{no['per_1000_narration_chars']}/1000字）{no['breakdown']}"
          f" / 「に至るまで」: {it['count']}件 行{it['lines'][:10]}")
    hs = ph["hedge_stacks"]
    print(f"  ヘッジングの重ね: {len(hs)}か所")
    for item in hs[:10]:
        print(f"   {item}")


def print_report(r: dict, profile: str | None = None) -> None:
    ns = r["narration_sentences"]
    print(f"== {r['file']} ==")
    if r.get("title"):
        print(f"タイトル: {r['title']}")
    print(f"本文 {r['body_chars_excl_whitespace']}字（空白除く） / 段落 {r['paragraphs']} / 空行率 {r['blank_line_ratio']:.0%}"
          f" / 会話段落率 {r['dialogue_paragraph_ratio']:.0%} / 会話文字率 {r['dialogue_char_ratio']:.0%}"
          f" / 内心段落率 {r['inner_paragraph_ratio']:.0%} / 句点 {r['period_count']}個"
          f" / 会話連続最大 {r['max_consecutive_dialogue_paragraphs']}"
          f" / ♡ {r['heart_count']}個")
    if r["first_dialogue_at_chars"] is not None:
        print(f"最初の台詞まで {r['first_dialogue_at_chars']}字（目安300字以内）")
    if r["subject_counts"]:
        print(f"主語カウント: {r['subject_counts']}")
    print(f"【】メッセージ行 {len(r['bracket_message_lines'])}件"
          f"（【出現 {r['bracket_open_count']}件）"
          f" / ……区切り行 {len(r['scene_divider_dot_lines'])}件")
    for phrase, count in r["required_phrase_counts"].items():
        print(f"必須文面 {count}回: {phrase}")
    if ns.get("count"):
        print(f"地の文 {ns['count']}文: 中央値 {ns['median']}字 / 平均 {ns['mean']}字"
              f" / 短文(<=25字) {ns['short_le25']}文 ({ns['short_ratio']:.0%})"
              f" / 60字超 {ns['over60']}文 ({ns['over60_ratio']:.0%}) / 80字超 {ns['over80']}文")
    print(f"読点 {r['touten_per_1000']}/1000字（参考分布であり合否にしない）")
    if profile == "male-isekai":
        mi = r["male_isekai"]
        print(f"男性向け異世界連載: {'OK' if mi['ok'] else 'WARN'}"
              f" / 字数 {mi['body_chars_excl_whitespace']}"
              f" / 1文平均 {mi['mean_sentence_length']}字・中央値 {mi['median_sentence_length']}字"
              f" / 会話文字率 {mi['dialogue_char_ratio']:.0%}"
              f" / 場面 {mi['scene_count']} / 警告 {len(mi['issues'])}件")
        for issue in mi["issues"][:8]:
            print(f"  - {issue}")
    else:
        print(f"文ルール: {'OK' if r['sentence_rule_ok'] else '未達 — 短文をまとめる余地がないか読む'}")
    zg = r["zamaa_gate"]
    if profile in (None, "zamaa"):
        print(f"ざまぁゲート: {'合格' if zg['ok'] else '不合格'} / 平均文長 {zg['mean_sentence_length']}字"
              f" / 標準偏差 {zg['sentence_length_std']} / 最短 {zg['shortest_sentence']}字"
              f" / 20字以下 {zg['short_le20_ratio']:.0%} / 帯 {zg['length_bands']}")
        print(f"  「た」止め {zg['ta_ratio']:.0%}（連続最大 {zg['ta_run_max']}）"
              f" / 「ていた」 {zg['teita_ratio']:.0%} / 「ながら」 {zg['nagara_ratio']:.0%}"
              f" / 同程度の長さの連続最大 {zg['similar_length_run_max']}文"
              f" / 段落違反 {len(zg['paragraph_violations'])}件")
        if zg["paragraph_violations"]:
            print(f"   {zg['paragraph_violations'][:10]}")
        if zg["repeated_openings"]:
            print(f"  文頭の繰り返し: {zg['repeated_openings']}")
        over_phrases = [x for x in zg["novel_ai_phrases"] if x["count"] > 2]
        if over_phrases:
            print(f"  小説AI頻出表現が1話2回超: {over_phrases}")
    if profile == "josei-flow":
        jf = r["josei_flow"]
        print(f"流れる文: 平均文長 {jf['mean_sentence_length']}字"
              f" / 標準偏差 {jf['sentence_length_std']}"
              f" / 文長帯 {jf['length_bands']}"
              f" / 地の文段落あたり {jf['sentences_per_narration_paragraph']}文"
              f" / 1文段落率 {jf['one_sentence_narration_paragraph_ratio']:.0%}"
              f" / 段落平均 {jf['mean_narration_paragraph_chars']}字")
        print(f"  会話文字率 {jf['dialogue_char_ratio']:.0%}"
              f" / 会話連続最大 {jf['max_consecutive_dialogue_paragraphs']}"
              f" / 台詞埋め込み {jf['embedded_dialogue_count']}件"
              f" / 複数文台詞 {jf['multi_sentence_dialogue_paragraphs']}件"
              f" / 会話文末の句点 {jf['dialogue_final_period_count']}件"
              f" / …… {jf['ellipsis_units']}件"
              f" / 接続助詞密度 {jf['connective_density_per_1000']}/1000字"
              f" / 場面記号 {jf['scene_marker_count']}件 {jf['scene_markers']}")
        if jf["drift"]:
            print(f"  箇条書き風への漂流候補（{len(jf['drift_indicators'])}指標）:"
                  f" {jf['drift_indicators']}")
        elif jf["drift_indicators"]:
            print(f"  漂流指標は1つだけ（単独では不合格にしない）:"
                  f" {jf['drift_indicators']}")
    if not r["char_range_ok"]:
        print("-- 文字数が指定範囲外です（本文・空白除く）")
    if r["dialogue_char_ratio"] > 0.5:
        print("-- 会話文字率が50%超（説明・情景・心理が押し出されていないか確認）")
    for label, key in [
        ("定型パターン", "pattern_hits"),
        ("短文3連続以上（地の文）", "short_sentence_runs_3plus"),
        ("読点4個以上の文", "sentences_with_4plus_touten"),
        ("主題を短く示しただけの読点候補", "short_topic_comma"),
        ("4文以上の地の文段落", "long_paragraphs_4plus_sentences")
        if profile != "josei-flow" else ("", ""),
        ("地の文への台詞埋め込み", "embedded_dialogue_in_narration"),
        ("AI語彙・要検討", "ai_words_warn"),
        ("AI語彙・字義なら正常（頻出だけ確認）", "ai_words_info"),
        ("同一文の重複", "duplicate_sentences_20plus"),
    ]:
        if not key:
            continue
        items = r[key]
        if items:
            print(f"-- {label}: {len(items)}件")
            for item in items[:10]:
                print(f"   {item}")
    for issue in r["divider_issues"]:
        print(f"-- 区切り: {issue}")
    if r["ellipsis_odd"]:
        print("-- 三点リーダーが奇数個（……の偶数使いを確認）")
    if r["dash_odd"]:
        print("-- ダッシュが奇数個（――の偶数使いを確認）")
    if r["exclamation_runs"]:
        print(f"-- ！？の連打 {r['exclamation_runs']}か所（要所だけか確認）")
    print_prose_hints(r)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="+")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--fail-on-sentence-rule",
                        action="store_true", dest="fail_on_sentence_rule",
                        help="文ルール未達で exit 1（投稿前ゲート用）")
    parser.add_argument("--divider", default=None,
                        help="作品で決めた区切り記号（例: ---）")
    parser.add_argument("--exclude", default="",
                        help="AI語彙検査の除外語（カンマ区切り）")
    parser.add_argument("--subject", default="",
                        help="出現回数を数える主語（カンマ区切り、例: 俺,私）")
    parser.add_argument("--min-chars", type=int, default=None,
                        help="本文文字数（空白除く）の下限")
    parser.add_argument("--max-chars", type=int, default=None,
                        help="本文文字数（空白除く）の上限")
    parser.add_argument("--dup-min", type=int, default=20,
                        help="重複文検出の最小文字数（既定20）")
    parser.add_argument("--allow", default="",
                        help="重複検出から除く決め台詞など（カンマ区切り、部分一致）")
    parser.add_argument("--fail-on-range", action="store_true",
                        help="文字数範囲外で exit 1")
    parser.add_argument("--require", action="append", default=[],
                        metavar="文面=回数",
                        help="決め台詞・定型句の正確な文面と全ファイル合計の期待回数（複数指定可）")
    parser.add_argument("--fail-on-require", action="store_true",
                        help="必須文面の回数が期待と違う場合に exit 1")
    parser.add_argument("--profile",
                        choices=["zamaa", "josei-flow", "male-isekai"],
                        default=None,
                        help="作品プロファイル（zamaa=女性向けざまぁ／恋愛、"
                             "josei-flow=女性向け・流れる文、"
                             "male-isekai=男性向け異世界連載）")
    parser.add_argument("--brief", action="store_true",
                        help="男性向け異世界連載の1行判定だけを出す"
                             "（不合格で exit 1）")
    parser.add_argument("--fail-on-male-isekai-gate", action="store_true",
                        dest="fail_on_male_isekai_gate",
                        help="男性向け異世界連載ゲート不合格で exit 1")
    parser.add_argument("--fail-on-zamaa-gate", action="store_true",
                        dest="fail_on_zamaa_gate",
                        help="ざまぁリズムゲート不合格で exit 1")
    parser.add_argument("--fail-on-josei-flow-drift", action="store_true",
                        dest="fail_on_josei_flow_drift",
                        help="流れる文の漂流指標が2つ以上で exit 1")
    args = parser.parse_args()
    if args.brief and args.json:
        print("--brief と --json は同時指定できません", file=sys.stderr)
        return 2
    if args.brief and args.profile not in (None, "male-isekai"):
        print("--brief は male-isekai プロファイル専用です", file=sys.stderr)
        return 2
    if args.brief:
        args.profile = "male-isekai"
    if args.dup_min <= 0:
        print("--dup-min は正の整数で指定してください", file=sys.stderr)
        return 2
    if args.min_chars is not None and args.min_chars < 0:
        print("--min-chars は0以上で指定してください", file=sys.stderr)
        return 2
    if args.max_chars is not None and args.max_chars < 0:
        print("--max-chars は0以上で指定してください", file=sys.stderr)
        return 2
    if (args.min_chars is not None and args.max_chars is not None
            and args.min_chars > args.max_chars):
        print("--min-chars が --max-chars より大きいです", file=sys.stderr)
        return 2
    gate_profiles = [
        (args.fail_on_zamaa_gate, "zamaa", "--fail-on-zamaa-gate"),
        (args.fail_on_josei_flow_drift, "josei-flow",
         "--fail-on-josei-flow-drift"),
        (args.fail_on_male_isekai_gate, "male-isekai",
         "--fail-on-male-isekai-gate"),
    ]
    for enabled, profile_name, flag in gate_profiles:
        if enabled and args.profile not in (None, profile_name):
            print(f"{flag} と --profile {args.profile} は競合します",
                  file=sys.stderr)
            return 2
        if enabled and args.profile is None:
            args.profile = profile_name
    if args.fail_on_sentence_rule and args.profile == "male-isekai":
        print("一般形式の文ルールは male-isekai へ適用しません",
              file=sys.stderr)
        return 2

    exclude = {w.strip() for w in args.exclude.split(",") if w.strip()}
    subjects = [w.strip() for w in args.subject.split(",") if w.strip()]
    allowlist = {w.strip() for w in args.allow.split(",") if w.strip()}
    required: list[tuple[str, int]] = []
    for item in args.require:
        if "=" not in item:
            print(f"--require は '文面=回数' 形式で指定してください: {item}",
                  file=sys.stderr)
            return 2
        phrase, _, count_text = item.rpartition("=")
        try:
            expected = int(count_text)
        except ValueError:
            print(f"--require の回数が数値ではありません: {item}",
                  file=sys.stderr)
            return 2
        if not phrase or expected < 0:
            print(f"--require の文面または回数が不正です: {item}",
                  file=sys.stderr)
            return 2
        required.append((phrase, expected))

    results = []
    for path in args.files:
        if not path.is_file():
            print(f"ファイルがありません: {path}", file=sys.stderr)
            return 2
        results.append(analyse(path, args.divider, exclude, subjects,
                               dup_min=args.dup_min, allowlist=allowlist,
                               min_chars=args.min_chars,
                               max_chars=args.max_chars,
                               required_phrases=[p for p, _ in required]))

    # 話をまたぐ重複文と会話比率の話跨ぎ警告
    cross_duplicates = []
    if len(results) > 1:
        where: dict[str, list[dict]] = defaultdict(list)
        for r in results:
            for s, ls in r["_sentences_dup"].items():
                where[s].append({"file": r["file"], "lines": ls})
        cross_duplicates = [{"sentence": s, "locations": locs}
                            for s, locs in where.items() if len(locs) > 1]
    title_where: dict[str, list[str]] = defaultdict(list)
    for r in results:
        if r.get("normalized_title"):
            title_where[r["normalized_title"]].append(r["file"])
    duplicate_titles = [{"title": t, "files": fs}
                        for t, fs in title_where.items() if len(fs) > 1]
    low_dialogue_runs = []
    run_start = None
    if args.profile == "male-isekai":
        results_for_low_dialogue: list = []
    else:
        results_for_low_dialogue = results
    for i, r in enumerate(results_for_low_dialogue + [None]):
        low = r is not None and r["dialogue_paragraph_ratio"] < 0.25
        if low and run_start is None:
            run_start = i
        if not low and run_start is not None:
            if i - run_start >= 3:
                low_dialogue_runs.append(
                    [results[j]["file"] for j in range(run_start, i)])
            run_start = None

    required_totals = [
        {"phrase": phrase, "expected": expected,
         "actual": sum(r["required_phrase_counts"].get(phrase, 0)
                       for r in results),
         "ok": sum(r["required_phrase_counts"].get(phrase, 0)
                   for r in results) == expected}
        for phrase, expected in required
    ]

    if args.brief:
        for r in results:
            mi = r["male_isekai"]
            verdict = "OK" if mi["ok"] else "WARN"
            print(f"{verdict} 字数{mi['body_chars_excl_whitespace']}"
                  f" 1文平均{mi['mean_sentence_length']:.1f}/中央値{mi['median_sentence_length']:.0f}"
                  f" 会話{mi['dialogue_char_ratio']:.2f}"
                  f" 場面{mi['scene_count']} 警告{len(mi['issues'])}")
            for issue in mi["issues"][:8]:
                print(f"  - {issue}")
    elif args.json:
        out = [{k: v for k, v in r.items() if not k.startswith("_")}
               for r in results]
        print(json.dumps({"files": out,
                          "cross_file_duplicate_sentences": cross_duplicates,
                          "duplicate_titles": duplicate_titles,
                          "low_dialogue_3plus_consecutive": low_dialogue_runs,
                          "required_phrase_totals": required_totals,
                          "block_aggregate": {
                              "files": len(results),
                              "body_chars_excl_whitespace": sum(
                                  r["body_chars_excl_whitespace"]
                                  for r in results),
                              "mean_chars_per_file": round(
                                  sum(r["body_chars_excl_whitespace"]
                                      for r in results) / len(results), 1)
                              if results else 0,
                          }},
                         ensure_ascii=False, indent=2))
    else:
        for r in results:
            print_report(r, args.profile or ("zamaa" if args.fail_on_zamaa_gate else "josei-flow" if args.fail_on_josei_flow_drift else None))
        if cross_duplicates:
            print(f"== 話をまたぐ重複文: {len(cross_duplicates)}件 ==")
            for item in cross_duplicates[:20]:
                print(f"   {item}")
        if duplicate_titles:
            print(f"== タイトル重複: {len(duplicate_titles)}件（意図的リプライズか確認） ==")
            for item in duplicate_titles:
                print(f"   {item}")
        for files in low_dialogue_runs:
            print(f"== 会話段落率25%未満が{len(files)}話連続: {files} ==")
        for item in required_totals:
            mark = "OK" if item["ok"] else "不一致"
            print(f"== 必須文面 {mark}: 期待{item['expected']}回 / "
                  f"実際{item['actual']}回: {item['phrase']} ==")

    if args.fail_on_sentence_rule and not all(r["sentence_rule_ok"] for r in results):
        return 1
    if args.fail_on_range and not all(r["char_range_ok"] for r in results):
        return 1
    if args.fail_on_require and not all(i["ok"] for i in required_totals):
        return 1
    if args.fail_on_zamaa_gate and not all(
            r["zamaa_gate"]["ok"] for r in results):
        return 1
    if args.fail_on_josei_flow_drift and any(
            r["josei_flow"]["drift"] for r in results):
        return 1
    if (args.brief or args.fail_on_male_isekai_gate) and not all(
            r["male_isekai"]["ok"] for r in results):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
