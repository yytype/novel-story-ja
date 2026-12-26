#!/usr/bin/env python3
"""1話の執筆に必要な設定行だけを抽出する（読み直しを抑えるため）。

設定ファイルを全部読み直す代わりに、次だけを取り出す。
  - --ep を含む話数範囲のプロット行
  - --ep に触れる伏線行（仕込み／匂わせ／回収）
  - --chars の人物節（口調カードを含む）
  - 前話の末尾（連続性確認用）
出力には上限がある。足りない場合だけ該当ファイルを追加で読む。

使い方:
  novel_context.py <作品フォルダ> --ep 2 --chars 主人公,相手役
"""
import argparse, glob, os, re, sys

CAP = 6000

def read(path):
    try:
        return open(path, encoding="utf-8-sig").read()
    except OSError:
        return ""

def find_file(workdir, patterns):
    for pattern in patterns:
        path = os.path.join(workdir, pattern)
        if "*" not in pattern and os.path.isfile(path):
            return path
    for pattern in patterns:
        matches = sorted(glob.glob(os.path.join(workdir, pattern)))
        matches = [m for m in matches if os.path.isfile(m)]
        if matches:
            return matches[0]
    return None

def range_covers(cell, ep):
    for a, b in re.findall(r"(\d+)\s*[〜~\-]\s*(\d+)", cell):
        if int(a) <= ep <= int(b):
            return True
    return bool(re.search(rf"(?<!\d){ep}話", cell))

def table_rows(text, ep, limit):
    rows = [l for l in text.splitlines()
            if l.startswith("|") and range_covers(l, ep)]
    return rows[:limit]

def open_foreshadow_ids(text):
    ids = []
    for line in text.splitlines():
        if line.startswith("| F") and ("仕込み済" in line or "匂わせ中" in line):
            ids.append(line.split("|")[1].strip())
    return ids

def char_sections(text, names, per_char=700):
    out = []
    sections = re.split(r"(?m)^## ", text)
    for name in names:
        for sec in sections:
            first = sec.splitlines()[0].strip() if sec.splitlines() else ""
            if (first == name or first.startswith(name + " ")
                    or first.startswith(name + "　")
                    or first.startswith(name + "（")
                    or first.startswith(name + "(")
                    or first.startswith(name + "：")
                    or first.startswith(name + ":")):
                out.append("## " + sec.strip()[:per_char])
                break
    return out

def prev_tail(workdir, ep, tail):
    files = sorted(glob.glob(os.path.join(workdir, "episodes", "*.md")))
    prev = None
    for f in files:
        m = re.search(r"第0*(\d+)話", os.path.basename(f))
        if m and int(m.group(1)) < ep:
            prev = f
    if not prev:
        return ""
    body = read(prev).strip()
    return f"[{os.path.basename(prev)} 末尾]\n" + body[-tail:]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("workdir")
    ap.add_argument("--ep", type=int, required=True)
    ap.add_argument("--chars", default="", help="comma-separated names")
    ap.add_argument("--tail", type=int, default=600)
    args = ap.parse_args()
    if args.ep < 1:
        print("--ep は1以上で指定してください", file=sys.stderr)
        return 2
    if args.tail < 0:
        print("--tail は0以上で指定してください", file=sys.stderr)
        return 2
    w = args.workdir
    if not os.path.isdir(w):
        print(f"作品フォルダがありません: {w}", file=sys.stderr)
        return 2
    parts = []
    missing = []
    plot_path = find_file(w, ["03_プロット全体.md", "03_*.md", "plot.md"])
    if plot_path:
        plot = table_rows(read(plot_path), args.ep, 4)
        if plot:
            parts.append("[プロット]\n" + "\n".join(plot))
    else:
        missing.append("プロット資料（03_*.md / plot.md）")
    fore_path = find_file(
        w, ["04_伏線管理表.md", "04_*.md", "foreshadowing.md"])
    if fore_path:
        fore_text = read(fore_path)
    else:
        fore_text = ""
        missing.append("伏線管理表（04_*.md / foreshadowing.md）")
    fore = table_rows(fore_text, args.ep, 20)
    if fore:
        parts.append("[伏線]\n" + "\n".join(fore))
    open_ids = open_foreshadow_ids(fore_text)
    if open_ids:
        parts.append("[未回収伏線ID] " + " ".join(open_ids))
    names = [n.strip() for n in args.chars.split(",") if n.strip()]
    if names:
        char_path = find_file(
            w, ["02_キャラクター管理.md", "02_*.md", "characters.md"])
        if char_path:
            secs = char_sections(read(char_path), names)
            if secs:
                parts.append("[キャラ]\n" + "\n\n".join(secs))
            if len(secs) < len(names):
                missing.append("一部の登場人物の節")
        else:
            missing.append("キャラクター管理（02_*.md / characters.md）")
    tail = prev_tail(w, args.ep, args.tail) if args.tail else ""
    if missing:
        parts.append("[不足] " + "、".join(missing))
    out = "\n\n".join(parts)
    if tail:
        # 前話末尾は連続性に直結するため、切り詰めでも優先して残す。
        if len(out) + len(tail) + 2 > CAP:
            keep = max(0, CAP - len(tail) - 20)
            out = out[:keep] + "\n…（抽出を切り詰め）\n\n" + tail
        else:
            out = (out + "\n\n" + tail) if out else tail
    print(out[:CAP] if out else "(該当なし)")
    return 0

if __name__ == "__main__":
    sys.exit(main() or 0)
