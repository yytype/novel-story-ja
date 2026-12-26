#!/usr/bin/env python3
"""リズムチェック: 段落のまとめ方と文長・文末を測る（女性向けざまぁ／恋愛プロファイル）。

使い方: python3 check_rhythm.py [--profile zamaa|josei-flow] <原稿.md> [...]
合格基準（references/core/prose-and-style.md プロファイル節、
references/profiles/predelivery-gate.md 点検1・3）:
  地の文段落は1〜3文・160字以下（4文以上または160字超が0件）
  台詞段落は1文（2文以上が0件）
  地の文の平均文長 28字以上 / 20字以下の地の文 15%以下
  文長標準偏差 9以上 / 最短の地の文 40字未満
  地の文の「た」止め 85%以下 / 段落列での「た」止め連続 3以下
  「〜ていた」止め 15%以下 / 「〜ながら」を含む文 15%以下
  前文との差8字以内の地の文の連続 3以下
段落は意味のまとまりで2文中心に束ね、反応・転機・決めは1文段落で立てる。
ぶつ切りは「1文段落の多さ」ではなく「文の短さ」で判定する。
単調さは文長だけでなく文末・文型・文頭の繰り返しでも判定する。
説明文だけの平均・連続は目視同定が必要なため、このスクリプトでは測らない。
--profile josei-flow は女性向け・流れる文プロファイルで測る。
段落3〜6文と複数文台詞を違反にせず、箇条書き風への漂流指標が
2つ以上重なった場合だけ不合格にする。単独の軽微な外れでは落とさない。
不合格ファイルがあれば exit 1。
"""
import argparse
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

SCENE_MARKERS = {"◇◆◇", "＊", "◇◇◇", "◆◇◆", "◆ ◆ ◆", "◆◆◆", "---", "……"}
TITLE_LINE_RE = re.compile(r"^#?\s*第[0-9０-９]+話([\s　]|「|『)")
CONNECTIVE_RE = re.compile(r"けれど|けれども|けど|ので|のに|ながら|まま|し、|て、|が、|から、|ため、")
OPENING_RE = re.compile(r"^[^、。！？「」]{1,6}は")


def is_dialogue(p):
    return p.startswith(("「", "（", "〈"))


def sentences(p):
    # 「〜？」のように疑問符の直後に閉じ括弧だけが残る断片は文として数えない
    return [s for s in re.split(r"[。！？]", p)
            if s.strip().strip("」』）)〉≫")]


def clean(s):
    return s.strip().strip("」』）)〉≫")


def paragraphs(path):
    text = Path(path).read_text(encoding="utf-8-sig")
    paras = [p.strip() for p in re.split(r"\r?\n[ \t]*\r?\n", text)
             if p.strip() and not p.strip().startswith("#")
             and p.strip() not in SCENE_MARKERS
             and not re.fullmatch(r"・{3,}", p.strip())
             and not TITLE_LINE_RE.match(p.strip())]
    return text, paras


def check(path):
    text, paras = paragraphs(path)

    violations = []
    for i, p in enumerate(paras):
        n = len(sentences(p))
        if is_dialogue(p):
            if n >= 2:
                violations.append((i + 1, f"台詞段落に{n}文", p))
        else:
            if n >= 4:
                violations.append((i + 1, f"地の文段落に{n}文", p))
            elif len(p) > 160:
                violations.append((i + 1, f"地の文段落が{len(p)}字", p))

    nar = [p for p in paras if not is_dialogue(p)]
    nar_sents = [s for p in nar for s in sentences(p)]
    if not nar_sents:
        print(f"== {path} ==\n地の文がありません")
        return False
    lengths = [len(s) for s in nar_sents]
    nar_counts = [len(sentences(p)) for p in nar]
    short = sum(1 for n in lengths if n <= 20)
    avg_sent = statistics.mean(lengths)
    std = statistics.pstdev(lengths) if len(lengths) > 1 else 0.0
    shortest = min(lengths)
    bands = [sum(1 for n in lengths if lo <= n <= hi) / len(lengths) * 100
             for lo, hi in ((25, 35), (36, 55), (56, 75))]
    avg_para = statistics.mean([len(p) for p in nar])
    avg_spp = statistics.mean(nar_counts)
    one_rate = nar_counts.count(1) / len(nar_counts) * 100
    max_para = max(len(p) for p in nar)
    r_short = short / len(nar_sents) * 100

    ta = sum(1 for s in nar_sents if clean(s).endswith("た"))
    teita = sum(1 for s in nar_sents if clean(s).endswith("ていた"))
    nagara = sum(1 for s in nar_sents if "ながら" in s)
    r_ta = ta / len(nar_sents) * 100
    r_teita = teita / len(nar_sents) * 100
    r_nagara = nagara / len(nar_sents) * 100
    max_run = run = 0
    for p in paras:
        if is_dialogue(p):
            run = 0
        else:
            for s in sentences(p):
                run = run + 1 if clean(s).endswith("た") else 0
                max_run = max(max_run, run)

    # 同程度の長さの連続（地の文の出現順、台詞段落で途切れる）
    similar_max = similar = 0
    prev_len = None
    for p in paras:
        if is_dialogue(p):
            similar, prev_len = 0, None
            continue
        for s in sentences(p):
            n = len(s)
            if prev_len is not None and abs(n - prev_len) <= 8:
                similar += 1
            else:
                similar = 1
            similar_max = max(similar_max, similar)
            prev_len = n

    openings = Counter(m.group(0) for s in nar_sents
                       if (m := OPENING_RE.match(s.strip())))
    top_openings = [(w, c) for w, c in openings.most_common(5) if c >= 3]

    print(f"== {path} ==")
    print(f"全段落 {len(paras)} / 段落違反 {len(violations)}件（基準0件）")
    for idx, why, p in violations[:10]:
        print(f"  違反 段落{idx}（{why}）: {p[:60]}…")
    print(f"地の文段落 {len(nar)} / 1段落あたり平均 {avg_spp:.2f}文 / "
          f"1文段落率 {one_rate:.0f}% / 段落平均 {avg_para:.0f}字 / "
          f"最大段落 {max_para}字（基準160以下）")
    print(f"地の文 {len(nar_sents)}文 / 平均文長 {avg_sent:.1f}字（基準28以上） / "
          f"標準偏差 {std:.2f}（基準9以上） / 最短 {shortest}字（基準40未満）")
    print(f"文長帯 25〜35字 {bands[0]:.0f}% / 36〜55字 {bands[1]:.0f}% / "
          f"56〜75字 {bands[2]:.0f}%（目安 約20/50/30%）")
    print(f"20字以下の地の文 {r_short:.0f}%（基準15以下） / "
          f"同程度の長さの連続最大 {similar_max}文（基準3以下）")
    print(f"文末: 「た」止め {r_ta:.0f}%（基準85以下） / 「た」連続最大 {max_run}"
          f"（基準3以下） / 「ていた」止め {r_teita:.0f}%（基準15以下） / "
          f"「ながら」 {r_nagara:.0f}%（基準15以下）")
    if top_openings:
        print(f"文頭の繰り返し（3回以上）: {top_openings}")

    ok = (not violations and avg_sent >= 28 and r_short <= 15
          and std >= 9 and shortest < 40
          and r_ta <= 85 and max_run <= 3
          and r_teita <= 15 and r_nagara <= 15 and similar_max <= 3)
    print("判定:", "合格" if ok else "不合格 ― 基準未達の項目を直す")
    return ok



def check_flow(path):
    text, paras = paragraphs(path)
    nar = [p for p in paras if not p.startswith(("「", "『"))]
    dialogue = [p for p in paras if p.startswith(("「", "『"))]
    nar_sents = [s for p in nar for s in sentences(re.sub(r"「[^」]*」", "", p))]
    if not nar_sents:
        print(f"== {path} ==\n地の文がありません")
        return False
    lengths = [len(s.strip()) for s in nar_sents]
    counts = [len(sentences(re.sub(r"「[^」]*」", "", p))) for p in nar]
    mean_len = statistics.mean(lengths)
    std = statistics.pstdev(lengths) if len(lengths) > 1 else 0.0
    spp = statistics.mean(counts) if counts else 0.0
    one_rate = counts.count(1) / len(counts) * 100 if counts else 0.0
    body_chars = sum(len(re.sub(r"\s", "", p)) for p in paras)
    dialogue_chars = sum(len(re.sub(r"\s", "", p)) for p in dialogue)
    dialogue_ratio = dialogue_chars / body_chars * 100 if body_chars else 0.0
    max_run = run = 0
    for p in paras:
        run = run + 1 if p.startswith(("「", "『")) else 0
        max_run = max(max_run, run)
    connective_density = (
        len(CONNECTIVE_RE.findall(text)) / body_chars * 1000 if body_chars else 0.0)
    embedded = sum(1 for p in nar if "「" in p)
    indicators = []
    if mean_len < 28 or std < 8:
        indicators.append(f"文長平均{mean_len:.1f}字・標準偏差{std:.1f}")
    if spp < 2.5:
        indicators.append(f"段落あたり平均{spp:.2f}文")
    if one_rate > 15:
        indicators.append(f"1文だけの地の文段落{one_rate:.0f}%")
    if connective_density < 15:
        indicators.append(f"接続助詞密度{connective_density:.1f}/1000字")
    if dialogue_ratio > 35 and max_run >= 4:
        indicators.append(f"会話文字率{dialogue_ratio:.0f}%・会話連続最大{max_run}")
    print(f"== {path}（josei-flow） ==")
    print(f"地の文段落 {len(nar)} / 1段落あたり平均 {spp:.2f}文 / "
          f"1文段落率 {one_rate:.0f}% / 平均文長 {mean_len:.1f}字 / "
          f"標準偏差 {std:.2f}")
    print(f"会話文字率 {dialogue_ratio:.0f}% / 会話連続最大 {max_run} / "
          f"台詞埋め込み {embedded}件 / …… {text.count('……')}件 / "
          f"接続助詞密度 {connective_density:.1f}/1000字")
    if indicators:
        print(f"漂流指標 {len(indicators)}つ: {indicators}")
    ok = len(indicators) < 2
    print("判定:", "合格（単独の外れは不合格にしない）" if ok
          else "不合格 ― 箇条書き風への漂流を直す")
    return ok


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=["zamaa", "josei-flow"],
                        default="zamaa",
                        help="作品プロファイル（既定 zamaa）")
    parser.add_argument("files", nargs="+")
    args = parser.parse_args()
    missing = [p for p in args.files if not Path(p).is_file()]
    if missing:
        print(f"ファイルがありません: {missing}", file=sys.stderr)
        return 2
    checker = check_flow if args.profile == "josei-flow" else check
    results = [checker(p) for p in args.files]
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
