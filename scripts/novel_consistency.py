#!/usr/bin/env python3
"""話と設定表を横断する整合性チェック（読み直しを抑えるための機械判定）。

機械判定のみを行う。話数の連続性、話数ログの網羅、ログが参照する
伏線IDが管理表に存在するか、プロット範囲に欠けがないか、各話の
簡易判定を1行に集約する。意味上の矛盾は、要約をもとに別途確認する。

使い方: novel_consistency.py <作品フォルダ> [--from 1 --to 10]
"""
import argparse, glob, os, re, subprocess, sys

def read(p):
    try:
        return open(p, encoding="utf-8-sig").read()
    except OSError:
        return ""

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
    log = read(os.path.join(w, "07_話数ログ.md"))
    no_log = [n for n in range(args.lo, hi + 1)
              if n in eps and not re.search(rf"第0*{n}話", log)]
    if no_log:
        issues.append(f"ログなし{no_log[:10]}")
    fore = read(os.path.join(w, "04_伏線管理表.md"))
    known = set(re.findall(r"\|\s*(F\d+)\s*\|", fore))
    used = set(re.findall(r"\b(F\d+)\b", log))
    unknown = sorted(used - known)
    if unknown:
        issues.append(f"伏線表にないID{unknown[:10]}")
    plot = read(os.path.join(w, "03_プロット全体.md"))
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
    for i in issues[:8]:
        print(f"  - {i}")
    return 0 if not issues else 1

if __name__ == "__main__":
    sys.exit(main())
