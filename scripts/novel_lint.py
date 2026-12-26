#!/usr/bin/env python3
"""日本語Web小説の原稿チェッカー（標準ライブラリのみ）。

文体指標を報告し、AIっぽい言い回しの候補を人の判断用に示す。
本文は書き換えない。字義どおりの用法（実際に走る等）は問題なく、
比喩的・抽象的な用法を確認するための手がかりである。
閾値は男性向け異世界連載プロファイルのプリセット例であり、
作品形式に合わせて変更できる。
"""
import argparse, collections, json, re, statistics, sys

# 小説で比喩的・抽象的に使われやすい表現に絞った要注意語リスト。
WATCH = [
    ("〜した瞬間", r"した瞬間"),
    ("静かに〜(比喩的)", r"静かに(壊|落|止|消|捨|失|漏|崩)"),
    ("〜ではなく〜(打ち消し構文)", r"ではなく"),
    ("〜わけではない", r"わけではな"),
    ("〜と言えるだろう", r"と言える(だろう|でしょう)"),
    ("〜することができる", r"することができ"),
    ("〜という形で", r"という形で"),
    ("〜において", r"において"),
    ("核心", r"核心"),
    ("帰結", r"帰結"),
    ("原初", r"原初"),
    ("正典/正本(比喩的)", r"正(典|本)"),
    ("線引き", r"線引き"),
    ("落とし穴(比喩的)", r"落とし穴"),
    ("破綻", r"破綻"),
    ("素通り(比喩的)", r"素通り"),
    ("切り分ける(抽象)", r"切り分け"),
    ("踏み込む(抽象)", r"踏み込"),
    ("溶かす(抽象)", r"溶か"),
    ("既定では", r"既定では"),
    ("定石/定番(説明調)", r"定(石|番)"),
    ("無言の〜", r"無言の"),
    ("背筋が凍る", r"背筋が凍"),
    ("息を呑む(多用注意)", r"息を呑"),
    ("思わず〜してしまう(多用注意)", r"思わず"),
    ("〜し始めた(多用注意)", r"し始め"),
    ("〜しようとしている", r"しようとしてい"),
    ("徹底的に/圧倒的に(誇張)", r"(徹底的|圧倒的)に"),
    ("劇的に", r"劇的に"),
]

def pct(vals, q):
    if not vals:
        return None
    s = sorted(vals)
    return s[min(len(s) - 1, max(0, int(round(q * (len(s) - 1)))))]

def stats(vals):
    if not vals:
        return {}
    return {
        "n": len(vals), "mean": round(statistics.mean(vals), 1),
        "median": statistics.median(vals), "p90": pct(vals, 0.9),
        "max": max(vals),
    }

def brief(text, lines, ne, total, sentences, dialogue_ratio, flags,
          min_chars=5000, max_chars=6500,
          min_dialogue=0.12, max_dialogue=0.45):
    """読み直しを抑えるための1行判定。

    Prints a single OK line when nothing needs attention, otherwise the
    summary line plus at most 8 issue lines (line numbers only, no quotes).
    Returns exit code 0 (pass) or 1 (warnings found).
    """
    issues = []
    if not (min_chars <= total <= max_chars):
        issues.append(f"字数{total}が{min_chars}-{max_chars}の範囲外")
    if sentences:
        mean = statistics.mean(sentences)
        median = statistics.median(sentences)
        if mean < 16 or mean > 23:
            issues.append(f"1文平均{mean:.1f}字(目安18-22)")
        if median < 14 or median > 20:
            issues.append(f"1文中央値{median:.0f}字(目安17前後)")
    else:
        mean = median = 0
    if dialogue_ratio < min_dialogue or dialogue_ratio > max_dialogue:
        issues.append(f"会話比率{dialogue_ratio:.2f}(目安0.20-0.35)")
    # Scene separator format: blank line before and after ◆◆◆.
    seps = [i for i, l in enumerate(lines) if l == "◆◆◆"]
    bad_sep = [i + 1 for i in seps
               if i == 0 or i == len(lines) - 1
               or lines[i - 1] or lines[i + 1]]
    if bad_sep:
        issues.append(f"◆◆◆前後の空行なし 行{bad_sep[:5]}")
    # Streaks of short one-sentence narration paragraphs (choppy rhythm).
    streak = worst = 0
    for l in ne:
        if l == "◆◆◆" or l.startswith(("「", "『", "#")):
            streak = 0
        elif len(re.findall(r"[。！？]", l)) <= 1 and len(l) < 30:
            streak += 1
            worst = max(worst, streak)
        else:
            streak = 0
    if worst >= 4:
        issues.append(f"短い1文段落が{worst}連続")
    long_sents = [i + 1 for i, l in enumerate(lines)
                  for p in re.split(r"(?<=[。！？])", l) if len(p.strip()) > 70]
    if long_sents:
        issues.append(f"70字超の文 行{sorted(set(long_sents))[:5]}")
    if text.count("「") != text.count("」") or text.count("『") != text.count("』"):
        issues.append("かぎかっこの数が合わない")
    quote_period = [i + 1 for i, l in enumerate(lines) if "。」" in l]
    if quote_period:
        issues.append(f"台詞末の句点 行{quote_period[:5]}")
    seen, dup = set(), 0
    for l in ne:
        if l in seen and len(l) > 20:
            dup += 1
        seen.add(l)
    if dup:
        issues.append(f"重複段落{dup}件")
    watch_total = sum(f["count"] for f in flags)
    if watch_total > 5:
        top = ",".join(f"{f['pattern']}x{f['count']}" for f in flags[:3])
        issues.append(f"AIっぽい候補{watch_total}件({top})")
    verdict = "OK" if not issues else "WARN"
    print(f"{verdict} 字数{total} 1文平均{mean:.1f}/中央値{median:.0f} "
          f"会話{dialogue_ratio:.2f} 場面{len(seps) + 1} 警告{len(issues)}")
    for issue in issues[:8]:
        print(f"  - {issue}")
    return 0 if not issues else 1

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--brief", action="store_true",
                    help="one-line verdict; details only for warnings")
    ap.add_argument("--min-chars", type=int, default=5000)
    ap.add_argument("--max-chars", type=int, default=6500)
    ap.add_argument("--min-dialogue", type=float, default=0.12)
    ap.add_argument("--max-dialogue", type=float, default=0.45)
    args = ap.parse_args()
    if args.json and args.brief:
        print("--json と --brief は同時指定できません", file=sys.stderr)
        return 2
    if args.min_chars < 0 or args.max_chars < args.min_chars:
        print("文字数範囲が不正です", file=sys.stderr)
        return 2
    if not (0 <= args.min_dialogue <= args.max_dialogue <= 1):
        print("会話比率範囲が不正です", file=sys.stderr)
        return 2
    try:
        text = open(args.file, encoding="utf-8-sig").read()
    except OSError as exc:
        print(f"原稿を読めません: {args.file}: {exc.strerror or exc}",
              file=sys.stderr)
        return 2
    lines = [l.strip() for l in text.splitlines()]
    ne = [l for l in lines if l]
    total = sum(len(l) for l in ne)
    dialogue = [l for l in ne if l.startswith(("「", "『"))]
    narration = [l for l in ne if not l.startswith(("「", "『"))]
    sentences = []
    endings = collections.Counter()
    for l in ne:
        if l.startswith("#") or l == "◆◆◆":
            continue
        for p in re.split(r"(?<=[。！？])", l):
            p = p.strip()
            if p:
                sentences.append(len(p))
                e = re.sub(r"[」』）\s]+$", "", p)
                endings[e[-2:] if len(e) >= 2 else e] += 1
    blank_runs, run = [], 0
    for l in lines:
        if not l:
            run += 1
        else:
            if run:
                blank_runs.append(run)
            run = 0
    punct = {c: text.count(c) for c in "、。！？…―"}
    flags = []
    for label, pat in WATCH:
        hits = [i + 1 for i, l in enumerate(lines) if re.search(pat, l)]
        if hits:
            flags.append({"pattern": label, "count": len(hits), "lines": hits[:20]})
    if args.brief:
        body = total - sum(len(l) for l in ne
                           if l.startswith("#") or l == "◆◆◆")
        ratio = round(sum(len(l) for l in dialogue) / max(1, body), 3)
        return brief(text, lines, ne, body, sentences, ratio, flags,
                     min_chars=args.min_chars, max_chars=args.max_chars,
                     min_dialogue=args.min_dialogue,
                     max_dialogue=args.max_dialogue)
    long_lines = [(i + 1, len(l)) for i, l in enumerate(lines) if len(l) > 80]
    comma_heavy = [(i + 1, l.count("、")) for i, l in enumerate(lines) if l.count("、") >= 4]
    report = {
        "chars": total,
        "nonempty_lines": len(ne),
        "line_len": stats([len(l) for l in ne]),
        "dialogue_line_len": stats([len(l) for l in dialogue]),
        "narration_line_len": stats([len(l) for l in narration]),
        "sentence_len": stats(sentences),
        "dialogue_char_ratio": round(sum(len(l) for l in dialogue) / max(1, total), 3),
        "blank_line_ratio": round(sum(1 for l in lines if not l) / max(1, len(lines)), 3),
        "blank_runs": collections.Counter(blank_runs).most_common(5),
        "punct_per_1000": {k: round(v * 1000 / max(1, total), 2) for k, v in punct.items()},
        "comma_per_sentence": round(punct["、"] / max(1, len(sentences)), 2),
        "top_sentence_endings": endings.most_common(10),
        "long_lines_over_80": long_lines[:20],
        "comma_heavy_lines": comma_heavy[:20],
        "watch_flags": flags,
    }
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return
    print(f"文字数 {total} / 行数 {len(ne)} / 会話文字比率 {report['dialogue_char_ratio']}")
    print(f"1行の長さ 平均{report['line_len'].get('mean')} 中央値{report['line_len'].get('median')} 90%点{report['line_len'].get('p90')}")
    print(f"1文の長さ 平均{report['sentence_len'].get('mean')} 中央値{report['sentence_len'].get('median')} 90%点{report['sentence_len'].get('p90')}")
    print(f"空行率 {report['blank_line_ratio']} / 読点/文 {report['comma_per_sentence']} / 句読点1000字あたり {report['punct_per_1000']}")
    print(f"文末トップ {report['top_sentence_endings']}")
    if long_lines:
        print(f"80字超の行: {long_lines[:10]}")
    if comma_heavy:
        print(f"読点4つ以上の行: {comma_heavy[:10]}")
    for f in flags:
        print(f"[確認] {f['pattern']} x{f['count']} 行{f['lines']}")

if __name__ == "__main__":
    sys.exit(main() or 0)
