#!/usr/bin/env python3
"""話と設定表を横断する整合性チェック（読み直しを抑えるための機械判定）。

機械判定のみを行う。話数の連続性、話数ログの網羅、ログが参照する
伏線IDが管理表に存在するか、プロット範囲に欠けがないか、各話の
簡易判定を1行に集約する。意味上の矛盾は、要約をもとに別途確認する。

資料がそろっている範囲では、承認状態、人物名の参照切れ、伏線の
回収予定超過、TBD等の残留、禁止語の出現、初出ふりがな、一人称の
揺れも警告する。いずれも該当データがある場合のみ判定する。

使い方: novel_consistency.py <作品フォルダ> [--from 1 --to 10]
"""
import argparse, glob, os, re, subprocess, sys

def read(p):
    try:
        return open(p, encoding="utf-8-sig").read()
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

def read_found(workdir, patterns):
    path = find_file(workdir, patterns)
    return path, (read(path) if path else "")

def approval_issue(workdir, ep_count):
    """production.md の状態欄が未承認・提案のまま本文がある場合。"""
    path = os.path.join(workdir, "production.md")
    if not ep_count or not os.path.isfile(path):
        return None
    text = read(path)
    status_lines = [l for l in text.splitlines()
                    if re.search(r"状態|status", l, re.I)
                    and re.search(r"未承認|提案|proposed|未確定|承認済|"
                                  r"approved|完了|進行", l, re.I)]
    current = status_lines[-1] if status_lines else ""
    if current:
        if re.search(r"未承認|提案|proposed|未確定", current, re.I) \
                and "承認済" not in current:
            return f"承認状態が未確定のまま本文{ep_count}話が存在"
        return None
    if "未承認" in text and "承認済" not in text:
        return f"承認状態が未確定のまま本文{ep_count}話が存在"
    if re.search(r"提案中|提案状態", text) and "承認済" not in text:
        return f"承認状態が未確定のまま本文{ep_count}話が存在"
    return None

def character_names(text):
    names = []
    for m in re.finditer(r"(?m)^#{2,3}\s+(.+?)\s*$", text):
        name = re.split(r"[（(：:　 ]", m.group(1).strip())[0].strip()
        if name and name not in names:
            names.append(name)
    for line in text.splitlines():
        m = re.match(r"\s*[-*]?\s*(?:別名|呼称|あだ名)\s*[:：]\s*(.+)", line)
        if m:
            for token in re.split(r"[、,・/／]", m.group(1)):
                token = token.strip().strip("「」『』")
                if token and token not in names:
                    names.append(token)
    return names

def split_names(cell):
    out = []
    for token in re.split(r"[、,・/／\s]+", cell):
        token = token.strip().strip("「」『』\"'|-")
        token = re.split(r"[（(]", token)[0].strip()
        if token and token not in ("なし", "全員", "その他", "-", "―",
                                   "TBD", "未定", "仮名"):
            out.append(token)
    return out

def log_referenced_names(log):
    refs = []
    lines = log.splitlines()
    for line in lines:
        m = re.search(r"(?:登場人物|登場|人物|キャラ)\s*[:：]\s*(.+)", line)
        if m:
            refs.extend(split_names(m.group(1)))
    # 表の見出しに人物欄がある場合だけ、その列を参照として読む。
    col = None
    for line in lines:
        if not line.startswith("|"):
            col = None
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if any(re.fullmatch(r"登場人物|登場|人物|キャラ", c)
               for c in cells):
            col = next(i for i, c in enumerate(cells)
                       if re.fullmatch(r"登場人物|登場|人物|キャラ", c))
            continue
        if col is not None and col < len(cells) \
                and not re.fullmatch(r"[-: ]+", cells[col] or "-"):
            refs.extend(split_names(cells[col]))
    return refs

def normalize_name(name):
    name = re.sub(r"[・\s　]", "", name)
    return name.replace("ー", "").replace("ヶ", "ケ").replace("ヵ", "カ")

def name_reference_issue(char_text, log):
    names = character_names(char_text)
    refs = log_referenced_names(log)
    if not names or not refs:
        return None
    unknown, variants = [], []
    normalized = {normalize_name(n): n for n in names}
    for ref in refs:
        base = re.sub(r"(さん|様|くん|ちゃん|先生)$", "", ref)
        if ref in names or base in names:
            continue
        if any(base and (base in n or n in base) for n in names):
            continue
        if normalize_name(ref) in normalized:
            if ref not in variants:
                variants.append(ref)
        elif ref not in unknown:
            unknown.append(ref)
    parts = []
    if unknown:
        parts.append(f"人物表にない名前の参照{unknown[:10]}")
    if variants:
        parts.append(f"人物名の表記ゆれ{variants[:10]}")
    return "、".join(parts) if parts else None

def planned_episode(row, cells, col):
    if col is not None and col < len(cells):
        cell = cells[col]
        nums = [int(n) for n in re.findall(r"(\d+)\s*話", cell)]
        if nums:
            return max(nums)
        m = re.search(r"(?<!\d)(\d+)(?!\d)", cell)
        if m:
            return int(m.group(1))
        return None
    m = re.search(r"回収(?:予定)?\s*[:：]?\s*第?\s*(\d+)\s*話", row)
    if m:
        return int(m.group(1))
    m = re.search(r"第?\s*(\d+)\s*話\s*(?:で|に)?\s*回収", row)
    if m:
        return int(m.group(1))
    return None

def foreshadow_overdue_issue(fore, max_ep):
    if not fore or not max_ep:
        return None
    col = None
    overdue = []
    for line in fore.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if any(c in ("回収予定", "回収予定話", "回収話", "回収")
               for c in cells):
            col = next(i for i, c in enumerate(cells)
                       if c in ("回収予定", "回収予定話", "回収話", "回収"))
            continue
        m = re.search(r"\b(F\d+)\b", line)
        if not m:
            continue
        if any(w in line for w in ("回収済", "回収完了", "破棄", "廃止")):
            continue
        planned = planned_episode(line, cells, col)
        if planned is not None and planned <= max_ep:
            overdue.append(f"{m.group(1)}(予定{planned}話)")
    if overdue:
        return f"伏線の回収予定超過{overdue[:10]}"
    return None

PLACEHOLDER = re.compile(
    r"(?<![A-Za-z])TBD(?![A-Za-z])|未定|(?<![平片])仮名(?!遣い)", re.I)

def placeholder_issue(named_texts):
    hits = []
    for name, text in named_texts:
        if not text:
            continue
        words = PLACEHOLDER.finditer(text)
        counts = {}
        for m in words:
            counts[m.group(0)] = counts.get(m.group(0), 0) + 1
        if counts:
            detail = ",".join(f"{w}x{c}" for w, c in sorted(counts.items()))
            hits.append(f"{name}:{detail}")
    if hits:
        return f"TBD等残留{hits[:10]}"
    return None

def section_lines(text, keyword):
    """見出しに keyword を含む節の行を返す。節が無ければ空。"""
    out = []
    level = None
    for line in text.splitlines():
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            if level is not None and len(m.group(1)) <= level:
                level = None
            if keyword in m.group(2):
                level = len(m.group(1))
                continue
        if level is not None:
            out.append(line)
    return out

def clean_term(raw):
    raw = raw.strip()
    m = re.search(r"[「『\"]([^」』\"]+)[」』\"]", raw)
    if m:
        return m.group(1).strip()
    raw = re.split(r"[（(：:]", raw)[0].strip()
    raw = raw.strip("「」『』\"'・- ")
    if not raw or "。" in raw or " " in raw or "　" in raw:
        return ""
    if len(raw) > 20:
        return ""
    return raw

def forbidden_terms(continuity):
    terms = []
    for line in section_lines(continuity, "禁止語"):
        s = line.strip()
        if s.startswith(("-", "*", "・")):
            term = clean_term(s.lstrip("-*・ "))
            if len(term) >= 2 and term not in terms:
                terms.append(term)
        elif s.startswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if cells and not re.fullmatch(r"[-: ]+", cells[0] or "-") \
                    and cells[0] not in ("禁止語", "語", "言葉"):
                term = clean_term(cells[0])
                if len(term) >= 2 and term not in terms:
                    terms.append(term)
    for line in continuity.splitlines():
        m = re.search(r"禁止語\s*[:：]\s*(.+)", line)
        if m and not line.lstrip().startswith("#"):
            for token in re.split(r"[、,・/／]", m.group(1)):
                term = clean_term(token)
                if len(term) >= 2 and term not in terms:
                    terms.append(term)
    return terms

def forbidden_issue(continuity, bodies):
    terms = forbidden_terms(continuity)
    if not terms or not bodies:
        return None
    hits = []
    for term in terms:
        for no in sorted(bodies):
            if term in bodies[no]:
                hits.append(f"{term}:第{no}話")
                break
    if hits:
        return f"禁止語の出現{hits[:10]}"
    return None

RUBY = re.compile(r"([一-龯々ヶ]+)《([^》]+)》")

def glossary_terms(texts):
    terms = []
    for text in texts:
        if not text:
            continue
        for line in section_lines(text, "用語集"):
            s = line.strip()
            candidates = []
            if s.startswith(("-", "*", "・")):
                candidates = [s.lstrip("-*・ ")]
            elif s.startswith("|"):
                cells = [c.strip() for c in s.strip("|").split("|")]
                if cells:
                    candidates = [cells[0]]
            for cand in candidates:
                term = clean_term(cand)
                if 2 <= len(term) <= 12 \
                        and re.search(r"[一-龯]", term) \
                        and term not in ("用語", "言葉") \
                        and term not in terms:
                    terms.append(term)
    return terms

def ruby_issues(bodies, lo, hi, glossary_texts):
    issues = []
    if not bodies:
        return issues
    seen = {}
    repeats = []
    for no in sorted(bodies):
        for m in RUBY.finditer(bodies[no]):
            key = (m.group(1), m.group(2))
            if key in seen:
                if lo <= no <= hi:
                    label = f"{key[0]}《{key[1]}》:第{no}話"
                    if label not in repeats:
                        repeats.append(label)
            else:
                seen[key] = no
    if repeats:
        issues.append(f"ふりがなの繰り返し{repeats[:10]}")
    terms = glossary_terms(glossary_texts)
    missing = []
    ordered = [(no, bodies[no]) for no in sorted(bodies)]
    for term in terms:
        for no, body in ordered:
            idx = body.find(term)
            if idx < 0:
                continue
            if not body.startswith("《", idx + len(term)):
                if lo <= no <= hi:
                    missing.append(f"{term}:第{no}話")
            break
    if missing:
        issues.append(f"用語集の語に初出ルビなし{missing[:10]}")
    return issues

PRONOUNS = {
    "私": "私", "わたし": "私", "ワタシ": "私",
    "僕": "僕", "ぼく": "僕",
    "俺": "俺", "おれ": "俺",
    "あたし": "あたし", "わし": "わし", "儂": "わし",
    "自分": "自分",
}

def pronoun_issue(continuity, bodies, lo, hi):
    m = re.search(r"一人称\s*(?:は|が)?\s*[:：]?\s*[「『]?"
                  r"(私|わたし|ワタシ|僕|ぼく|俺|おれ|あたし|わし|儂|自分)",
                  continuity)
    if not m or not bodies:
        return None
    designated = PRONOUNS[m.group(1)]
    # 「自分」は再帰的な用法も多いため、指定でない場合は数えない。
    others = [p for p in PRONOUNS
              if PRONOUNS[p] != designated and p != "自分"]
    # 長い表記を先に数える。
    pattern = re.compile("|".join(
        re.escape(p) for p in sorted(others, key=len, reverse=True)))
    hits = []
    for no in sorted(bodies):
        if not lo <= no <= hi:
            continue
        body = re.sub(r"「[^」]*」|『[^』]*』", "", bodies[no])
        body = re.sub(r"《[^》]*》", "", body)
        counts = {}
        for hit in pattern.finditer(body):
            word = hit.group(0)
            tail = body[hit.end():hit.end() + 1]
            if word == "私" and tail in "立物服的用事":
                continue
            if word == "自分" and tail not in "はがのをにもへと":
                continue
            counts[word] = counts.get(word, 0) + 1
        for word, count in sorted(counts.items()):
            hits.append(f"{word}:第{no}話x{count}")
    if hits:
        return f"一人称の揺れ(指定:{designated}){hits[:10]}"
    return None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("workdir")
    ap.add_argument("--from", dest="lo", type=int, default=1)
    ap.add_argument("--to", dest="hi", type=int, default=0)
    args = ap.parse_args()
    if args.lo < 1:
        print("--from は1以上で指定してください", file=sys.stderr)
        return 2
    if args.hi and args.hi < args.lo:
        print("--to は --from 以上で指定してください", file=sys.stderr)
        return 2
    w = args.workdir
    if not os.path.isdir(w):
        print(f"作品フォルダがありません: {w}", file=sys.stderr)
        return 2
    issues = []
    eps = {}
    duplicate_eps = {}
    for f in sorted(glob.glob(os.path.join(w, "episodes", "*.md"))):
        m = re.search(r"第0*(\d+)話", os.path.basename(f))
        if m:
            ep_no = int(m.group(1))
            if ep_no in eps:
                duplicate_eps.setdefault(ep_no, [eps[ep_no]]).append(f)
            else:
                eps[ep_no] = f
    if duplicate_eps:
        dup_list = [f"第{n}話:{len(fs)}件"
                    for n, fs in sorted(duplicate_eps.items())[:10]]
        issues.append(f"同話数ファイルの重複{dup_list}")
    hi = args.hi or (max(eps) if eps else 0)
    missing = [n for n in range(args.lo, hi + 1) if n not in eps]
    if missing:
        issues.append(f"欠番{missing[:10]}")
    log_path, log = read_found(w, ["07_話数ログ.md", "07_*.md"])
    no_log = [n for n in range(args.lo, hi + 1)
              if n in eps and not re.search(rf"第0*{n}話", log)]
    if no_log:
        issues.append(f"ログなし{no_log[:10]}")
    fore_path, fore = read_found(
        w, ["04_伏線管理表.md", "04_*.md", "foreshadowing.md"])
    known = set(re.findall(r"\|\s*(F\d+)\s*\|", fore))
    used = set(re.findall(r"\b(F\d+)\b", log))
    unknown = sorted(used - known)
    if unknown:
        issues.append(f"伏線表にないID{unknown[:10]}")
    plot_path, plot = read_found(
        w, ["03_プロット全体.md", "03_*.md", "plot.md"])
    ranges = [(int(a), int(b)) for a, b in
              re.findall(r"\|\s*(\d+)\s*[〜~\-]\s*(\d+)\s*\|", plot)]
    gaps = []
    overlaps = []
    invalid_ranges = [(a, b) for a, b in ranges if b < a]
    if invalid_ranges:
        issues.append(f"プロット範囲が不正{invalid_ranges[:5]}")
    valid_ranges = [(a, b) for a, b in ranges if b >= a]
    if valid_ranges:
        cur = min(a for a, _ in valid_ranges)
        for a, b in sorted(valid_ranges):
            if a > cur:
                gaps.append(f"{cur}-{a - 1}")
            elif a < cur:
                overlaps.append(f"{a}-{min(b, cur - 1)}")
            cur = max(cur, b + 1)
    if gaps:
        issues.append(f"プロット範囲の欠け{gaps[:5]}")
    if overlaps:
        issues.append(f"プロット範囲の重なり{overlaps[:5]}")
    # ここから先は、該当する資料・本文がある場合だけ判定する追加警告。
    char_path, char_text = read_found(
        w, ["02_キャラクター管理.md", "02_*.md", "characters.md"])
    cont_path, continuity = read_found(
        w, ["continuity.md", "*継続性*.md", "*continuity*.md"])
    prod_path = os.path.join(w, "production.md")
    production = read(prod_path) if os.path.isfile(prod_path) else ""
    bodies = {n: read(eps[n]) for n in sorted(eps)}
    ranged_bodies = {n: b for n, b in bodies.items()
                     if args.lo <= n <= hi}
    issue = approval_issue(w, len(eps))
    if issue:
        issues.append(issue)
    issue = name_reference_issue(char_text, log)
    if issue:
        issues.append(issue)
    issue = foreshadow_overdue_issue(fore, max(eps) if eps else 0)
    if issue:
        issues.append(issue)
    named = []
    for path, text in ((plot_path, plot), (fore_path, fore),
                       (char_path, char_text), (cont_path, continuity),
                       (log_path, log)):
        if path and text:
            named.append((os.path.basename(path), text))
    if production:
        named.append(("production.md", production))
    for n in sorted(ranged_bodies):
        named.append((os.path.basename(eps[n]), ranged_bodies[n]))
    issue = placeholder_issue(named)
    if issue:
        issues.append(issue)
    issue = forbidden_issue(continuity, ranged_bodies)
    if issue:
        issues.append(issue)
    settings_path, settings = read_found(
        w, ["01_*.md", "settings.md", "glossary.md"])
    issues.extend(ruby_issues(
        bodies, args.lo, hi, [continuity, char_text, settings]))
    issue = pronoun_issue(continuity, bodies, args.lo, hi)
    if issue:
        issues.append(issue)
    lint = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "novel_lint.py")
    warn_eps = []
    lint_errors = []
    for n in range(args.lo, hi + 1):
        if n not in eps:
            continue
        try:
            r = subprocess.run([sys.executable, lint, "--brief", eps[n]],
                               capture_output=True, text=True, timeout=30)
        except subprocess.TimeoutExpired:
            lint_errors.append(n)
            continue
        if r.returncode == 1:
            warn_eps.append(n)
        elif r.returncode != 0:
            lint_errors.append(n)
    if warn_eps:
        issues.append(f"lint警告の話{warn_eps[:10]}")
    if lint_errors:
        issues.append(f"lint実行失敗の話{lint_errors[:10]}")
    verdict = "OK" if not issues else "WARN"
    print(f"{verdict} 話数{len(eps)} 範囲{args.lo}-{hi} "
          f"伏線ID{len(known)} プロット範囲{len(ranges)} 警告{len(issues)}")
    for i in issues:
        print(f"  - {i}")
    return 0 if not issues else 1

if __name__ == "__main__":
    sys.exit(main())
