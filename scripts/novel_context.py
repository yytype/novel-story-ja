#!/usr/bin/env python3
"""1話の執筆に必要な設定行だけを抽出する（読み直しを抑えるため）。

設定ファイルを全部読み直す代わりに、次だけを取り出す。
  - --ep を含む話数範囲のプロット行
  - --ep に触れる伏線行（仕込み／匂わせ／回収）
  - --chars の人物節（口調カードを含む）
  - 前話の末尾（連続性確認用）
出力には上限がある。足りない場合だけ該当ファイルを追加で読む。

--pov を付けると、その人物が知らない情報・将来の回収・他者の秘密を
含むとみられる行を抽出結果から除外し、除外件数だけを表示する。
未確定の行には印を付け、資料が前話本文より古ければ鮮度警告を出す。
予算超過時は人物節の後半、伏線行、プロット行の順に削り、
前話末尾は最後まで残す。

使い方:
  novel_context.py <作品フォルダ> --ep 2 --chars 主人公,相手役
  novel_context.py <作品フォルダ> --ep 2 --chars 主人公 --pov 主人公
"""
import argparse, glob, os, re, sys

CAP = 6000
UNDECIDED = ("提案", "未確定", "proposed", "検討中", "未承認", "仮案")
POV_CUES = ("知らない", "知らされていない", "知る由もない", "秘密",
            "正体", "内緒", "隠して", "隠し事", "本当は", "実は",
            "裏の顔", "裏切り", "本心を隠")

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

def char_headings(text):
    names = []
    for m in re.finditer(r"(?m)^##\s+(.+?)\s*$", text):
        name = re.split(r"[（(：:　 ]", m.group(1).strip())[0].strip()
        if name:
            names.append(name)
    return names

def episode_files(workdir):
    found = []
    for f in sorted(glob.glob(os.path.join(workdir, "episodes", "*.md"))):
        m = re.search(r"第0*(\d+)話", os.path.basename(f))
        if m:
            found.append((int(m.group(1)), f))
    return found

def prev_episode(workdir, ep):
    prev = None
    for no, f in episode_files(workdir):
        if no < ep and (prev is None or no >= prev[0]):
            prev = (no, f)
    return prev[1] if prev else None

def prev_tail(workdir, ep, tail, prev=None):
    prev = prev or prev_episode(workdir, ep)
    if not prev:
        return ""
    body = read(prev).strip()
    return f"[{os.path.basename(prev)} 末尾]\n" + body[-tail:]

def future_episode(line, ep):
    for n in re.findall(r"(?:第\s*)?(\d+)\s*話", line):
        if int(n) > ep:
            return True
    return False

def pov_unsafe(line, pov, ep, other_names, owner="", strict_future=False):
    """視点人物が知らない情報らしい行かどうかを手がかりで近似する。"""
    if any(cue in line for cue in ("知らない", "知らされていない",
                                   "知る由もない")):
        return True
    # 本人の節にある本人の秘密・正体は、本人が知る情報として残す。
    own = owner == pov
    if not own and any(cue in line for cue in POV_CUES):
        return True
    if strict_future and future_episode(line, ep):
        return True
    if "回収" in line and (future_episode(line, ep) or "回収予定" in line):
        return True
    if future_episode(line, ep) and any(
            cue in line for cue in ("回収", "判明", "明か", "正体",
                                    "秘密", "知る", "気づ")):
        return True
    for name in other_names:
        if name and name != pov and name in line and any(
                cue in line for cue in ("秘密", "正体", "隠", "内緒",
                                        "本心", "裏")):
            return True
    return False

def filter_pov_lines(lines, pov, ep, other_names, owner="",
                     strict_future=False):
    kept, dropped = [], 0
    for line in lines:
        if line.strip() and pov_unsafe(line, pov, ep, other_names,
                                       owner, strict_future):
            dropped += 1
        else:
            kept.append(line)
    return kept, dropped

def mark_undecided(lines):
    out, count = [], 0
    for line in lines:
        low = line.lower()
        if line.strip() and any(w in low for w in UNDECIDED):
            count += 1
            if "【未確定】" not in line:
                line = line.rstrip() + " 【未確定】"
        out.append(line)
    return out, count

def render(blocks, tail, notes):
    parts = []
    for block in blocks:
        if block["kind"] == "char":
            secs = ["\n".join(s) for s in block["sections"] if s]
            if secs:
                parts.append("[キャラ]\n" + "\n\n".join(secs))
        elif block["lines"]:
            if block["header"]:
                parts.append(block["header"] + "\n"
                             + "\n".join(block["lines"]))
            else:
                parts.append("\n".join(block["lines"]))
    parts.extend(notes)
    out = "\n\n".join(parts)
    if tail:
        out = (out + "\n\n" + tail) if out else tail
    return out

def trim_blocks(blocks, tail, notes):
    """人物節の後半→伏線行→プロット行の順に削る。前話末尾は残す。"""
    def size():
        return len(render(blocks, tail, notes))

    if size() <= CAP:
        return False
    by_kind = {b["kind"]: b for b in blocks}
    # 1. 人物節の後半（見出しと先頭行はできるだけ残す）
    char = by_kind.get("char")
    if char:
        while size() > CAP:
            target = None
            for sec in reversed(char["sections"]):
                if len(sec) > 2:
                    target = sec
                    break
            if target is None:
                break
            target.pop()
        while size() > CAP and len(char["sections"]) > 1:
            char["sections"].pop()
        if size() > CAP and char["sections"]:
            sec = char["sections"][0]
            while size() > CAP and len(sec) > 1:
                sec.pop()
            if size() > CAP:
                char["sections"] = []
    # 2. 伏線行（末尾から）、未回収ID行
    for kind in ("fore", "open"):
        block = by_kind.get(kind)
        if block:
            while size() > CAP and block["lines"]:
                block["lines"].pop()
    # 3. プロット行（末尾から）
    block = by_kind.get("plot")
    if block:
        while size() > CAP and block["lines"]:
            block["lines"].pop()
    # 4. それでも超える場合は不足表示を削り、最後に本文側を切り詰める
    block = by_kind.get("missing")
    if block and size() > CAP:
        block["lines"] = []
    return True

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("workdir")
    ap.add_argument("--ep", type=int, required=True)
    ap.add_argument("--chars", default="", help="comma-separated names")
    ap.add_argument("--pov", default="", help="視点人物名")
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
    pov = args.pov.strip()
    missing = []
    plot_path = find_file(w, ["03_プロット全体.md", "03_*.md", "plot.md"])
    plot_lines = []
    if plot_path:
        plot_lines = table_rows(read(plot_path), args.ep, 4)
    else:
        missing.append("プロット資料（03_*.md / plot.md）")
    fore_path = find_file(
        w, ["04_伏線管理表.md", "04_*.md", "foreshadowing.md"])
    if fore_path:
        fore_text = read(fore_path)
    else:
        fore_text = ""
        missing.append("伏線管理表（04_*.md / foreshadowing.md）")
    fore_lines = table_rows(fore_text, args.ep, 20)
    open_ids = open_foreshadow_ids(fore_text)
    names = [n.strip() for n in args.chars.split(",") if n.strip()]
    char_path = find_file(
        w, ["02_キャラクター管理.md", "02_*.md", "characters.md"])
    char_text = read(char_path) if char_path else ""
    sections = []
    if names:
        if char_path:
            sections = [s.splitlines()
                        for s in char_sections(char_text, names)]
            if len(sections) < len(names):
                missing.append("一部の登場人物の節")
        else:
            missing.append("キャラクター管理（02_*.md / characters.md）")
    other_names = char_headings(char_text) if char_text else []
    for n in names:
        if n not in other_names:
            other_names.append(n)
    excluded = 0
    if pov:
        plot_lines, d = filter_pov_lines(
            plot_lines, pov, args.ep, other_names)
        excluded += d
        fore_lines, d = filter_pov_lines(
            fore_lines, pov, args.ep, other_names, strict_future=True)
        excluded += d
        filtered = []
        for sec in sections:
            if not sec:
                continue
            head, rest = sec[0], sec[1:]
            owner = re.split(r"[（(：:　 ]",
                             head.lstrip("# ").strip())[0]
            rest, d = filter_pov_lines(rest, pov, args.ep, other_names,
                                       owner=owner)
            excluded += d
            filtered.append([head] + rest)
        sections = filtered
    undecided = 0
    plot_lines, c = mark_undecided(plot_lines)
    undecided += c
    fore_lines, c = mark_undecided(fore_lines)
    undecided += c
    marked = []
    for sec in sections:
        sec, c = mark_undecided(sec)
        undecided += c
        marked.append(sec)
    sections = marked
    blocks = [
        {"kind": "plot", "header": "[プロット]", "lines": plot_lines},
        {"kind": "fore", "header": "[伏線]", "lines": fore_lines},
        {"kind": "open", "header": "",
         "lines": ["[未回収伏線ID] " + " ".join(open_ids)]
         if open_ids else []},
        {"kind": "char", "header": "[キャラ]", "lines": [],
         "sections": sections},
        {"kind": "missing", "header": "",
         "lines": ["[不足] " + "、".join(missing)] if missing else []},
    ]
    notes = []
    if pov:
        notes.append(f"[POV安全: {pov}] 除外{excluded}件"
                     "（除外内容は表示しません）")
    if undecided:
        notes.append(f"[未確定] {undecided}件（行末に【未確定】）")
    prev = prev_episode(w, args.ep)
    if prev:
        try:
            prev_mtime = os.path.getmtime(prev)
        except OSError:
            prev_mtime = None
        if prev_mtime is not None:
            stale = []
            for path in (plot_path, fore_path, char_path):
                if not path:
                    continue
                try:
                    if os.path.getmtime(path) < prev_mtime:
                        stale.append(os.path.basename(path))
                except OSError:
                    pass
            if stale:
                notes.append("[鮮度警告] 前話本文より古い資料: "
                             + "、".join(stale)
                             + "（更新漏れの可能性）")
    tail = prev_tail(w, args.ep, args.tail, prev) if args.tail else ""
    trimmed = trim_blocks(blocks, tail, notes)
    if trimmed:
        notes.append("[切り詰め] 予算超過のため人物節の後半→伏線行→"
                     "プロット行の順に削りました"
                     "（前話末尾は最後まで保持）")
        # 切り詰め表示自体で上限を超えた分を同じ順序でさらに削る
        trim_blocks(blocks, tail, notes)
    out = render(blocks, tail, notes)
    if len(out) > CAP:
        if tail and len(tail) < CAP:
            keep = max(0, CAP - len(tail) - 20)
            out = out[:keep] + "\n…（抽出を切り詰め）\n\n" + tail
        elif tail:
            out = "…（抽出を切り詰め）\n" + tail[-(CAP - 20):]
        else:
            out = out[:CAP]
    print(out[:CAP] if out else "(該当なし)")
    return 0

if __name__ == "__main__":
    sys.exit(main() or 0)
