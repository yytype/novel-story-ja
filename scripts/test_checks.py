#!/usr/bin/env python3
"""同梱チェッカーの合成フィクスチャによる回帰テスト（標準ライブラリのみ）。

使い方: python3 scripts/test_checks.py
実原稿は使わない。プロファイル分離、漂流判定、タイトル正規化、
場面記号の除外、開示前用語の漏れを固定する。
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent

FLOW_GOOD = """第1話 朝の台所

朝の光が台所の窓から差し込んでいたので、彼女は湯気の立つ鍋を前にして、昨夜の約束をどう切り出すべきか迷っていた。夫はまだ何も知らない顔で新聞を開いているけれど、その横顔を見ていると、期待してしまった自分が少し恥ずかしくなる。とはいえ黙ったままでは何も変わらないし、今日こそ自分の言葉で伝えなければならないのだと思った。

「おはようございます。昨日の話なのですが、少しだけ時間をいただけますか」

彼女の声は思ったより震えていたが、夫は新聞を畳んでこちらを向いたので、胸の奥で何かがほどけるような気がした。期待していいのか分からないまま、それでも彼女は椅子に座り、温かい茶碗を両手で包んで息を整えた。言いたいことは山ほどあるのに、最初の一言がなかなか出てこないのは、認められなかった年月が長かったからかもしれない。

◆ ◆ ◆

午後の市場は人で溢れていたけれど、彼女は買い物籠を抱えたまま、店先の野菜を一つずつ確かめるように歩いていた。家計の数字は頭に入っているので、無駄な買い物はしないつもりだったが、夫の好きな果物を見つけるとつい手が伸びてしまう。そんな自分に苦笑しながらも、帰る場所があるという感覚が少しずつ戻ってきているのを感じていた。
"""

BULLET_BAD = """第1話 短い朝

朝だった。

彼女は起きた。

台所へ行った。

「おはよう」

夫がいた。

新聞を読んでいた。

彼女は座った。

茶を飲んだ。

何も言えなかった。

外は晴れていた。

市場へ行った。

野菜を買った。

帰ってきた。
"""


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, *args], capture_output=True, text=True)


class CheckerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name: str, text: str) -> Path:
        path = self.dir / name
        path.write_text(text, encoding="utf-8")
        return path

    def test_flow_good_passes_drift_but_not_zamaa(self):
        path = self.write("flow.md", FLOW_GOOD)
        flow = run(str(SCRIPTS / "ja_prose_check.py"), "--profile", "josei-flow",
                   "--fail-on-josei-flow-drift", str(path))
        self.assertEqual(flow.returncode, 0, flow.stdout + flow.stderr)
        self.assertIn("流れる文", flow.stdout)
        zamaa = run(str(SCRIPTS / "ja_prose_check.py"), "--profile", "zamaa",
                    "--fail-on-zamaa-gate", str(path))
        self.assertEqual(zamaa.returncode, 1, zamaa.stdout + zamaa.stderr)

    def test_bullet_bad_is_drift(self):
        path = self.write("bullet.md", BULLET_BAD)
        result = run(str(SCRIPTS / "ja_prose_check.py"), "--profile", "josei-flow",
                     "--fail-on-josei-flow-drift", str(path))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("漂流", result.stdout)

    def test_rhythm_profiles_and_help(self):
        path = self.write("flow.md", FLOW_GOOD)
        flow = run(str(SCRIPTS / "check_rhythm.py"), "--profile", "josei-flow",
                   str(path))
        self.assertEqual(flow.returncode, 0, flow.stdout + flow.stderr)
        help_result = run(str(SCRIPTS / "check_rhythm.py"), "--help")
        self.assertEqual(help_result.returncode, 0)
        dup_help = run(str(SCRIPTS / "check_duplicates.py"), "--help")
        self.assertEqual(dup_help.returncode, 0)

    def test_title_whitespace_duplicate_and_count_assert(self):
        titles = self.write("titles.txt", "\n".join([
            "作品A｜第1話｜朝の 台所｜2027-01-01 06:00",
            "作品B｜第2話｜朝の　台所｜2027-01-02 06:00",
            "作品A｜第3話｜夜の市場｜2027-01-03 06:00",
        ]))
        result = run(str(SCRIPTS / "check_titles.py"),
                     "--expected-count", "3", str(titles))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("保持", result.stdout)
        self.assertIn("修正側", result.stdout)
        mismatch = run(str(SCRIPTS / "check_titles.py"),
                       "--expected-count", "4", str(titles))
        self.assertEqual(mismatch.returncode, 1)
        self.assertIn("不一致", mismatch.stdout)

    def test_title_proposal_conflict(self):
        titles = self.write("titles.txt", "作品A｜第1話｜朝の台所｜2027-01-01 06:00\n")
        proposals = self.write("proposals.txt", "朝の台所\n夜の市場\n")
        result = run(str(SCRIPTS / "check_titles.py"),
                     "--proposals", str(proposals), str(titles))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("改題案の衝突", result.stdout)

    def test_duplicates_excludes_scene_marker_and_reveal(self):
        first = self.write("ep01.md", "第1話 朝\n\n彼女は台所で茶を淹れた。\n\n◆ ◆ ◆\n\n市場へ出かけた。\n")
        second = self.write("ep02.md", "第2話 昼\n\n彼女は庭で花に水をやった。\n\n◆ ◆ ◆\n\n夕食の支度を始めた。\n")
        result = run(str(SCRIPTS / "check_duplicates.py"), str(first), str(second))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        leaked = self.write("ep00.md", "第0話 前夜\n\n秘密の名前が地の文に出てしまった。\n")
        reveal = run(str(SCRIPTS / "check_duplicates.py"),
                     "--reveal-term", "秘密の名前", "--reveal-from", "ep02.md",
                     str(leaked), str(first), str(second))
        self.assertEqual(reveal.returncode, 1, reveal.stdout + reveal.stderr)
        self.assertIn("開示前用語", reveal.stdout)

    def male_manuscript(self):
        paras = ["第1話 帳簿のずれ"]
        for i in range(1, 121):
            paras.append(
                f"彼は{i}番の帳簿を開き、ずれを確かめた。"
                f"倉庫の{i}番の棚も、同じ順で見直した。")
            if i % 3 == 0:
                paras.append(f"「{i}番は合っている。次を見よう」")
            if i == 60:
                paras.append("◆◆◆")
        return "\n\n".join(paras) + "\n"

    def test_male_isekai_brief_and_lint(self):
        path = self.write("male.md", self.male_manuscript())
        brief = run(str(SCRIPTS / "ja_prose_check.py"),
                    "--profile", "male-isekai", "--brief", str(path))
        self.assertEqual(brief.returncode, 0, brief.stdout + brief.stderr)
        self.assertTrue(brief.stdout.startswith("OK 字数"), brief.stdout)
        lint = run(str(SCRIPTS / "novel_lint.py"), "--brief", str(path))
        self.assertEqual(lint.returncode, 0, lint.stdout + lint.stderr)
        self.assertTrue(lint.stdout.startswith("OK 字数"), lint.stdout)
        conflict = run(str(SCRIPTS / "ja_prose_check.py"),
                       "--profile", "male-isekai", "--fail-on-zamaa-gate",
                       str(path))
        self.assertEqual(conflict.returncode, 2)

    def test_duplicates_scene_marker_crlf_bom_and_missing(self):
        first = self.dir / "ep01.md"
        second = self.dir / "ep02.md"
        first.write_bytes(
            "第1話 朝\r\n\r\n彼は帳簿を開いた。\r\n\r\n◆◆◆\r\n\r\n倉庫へ向かった。\r\n"
            .encode("utf-8-sig"))
        second.write_bytes(
            "第2話 昼\r\n\r\n彼女は庭で花を見た。\r\n\r\n◆◆◆\r\n\r\n夕食の支度を始めた。\r\n"
            .encode("utf-8-sig"))
        result = run(str(SCRIPTS / "check_duplicates.py"),
                     str(first), str(second))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        missing = run(str(SCRIPTS / "check_duplicates.py"),
                      str(self.dir / "missing.md"))
        self.assertEqual(missing.returncode, 2)
        rhythm_missing = run(str(SCRIPTS / "check_rhythm.py"),
                             str(self.dir / "missing.md"))
        self.assertEqual(rhythm_missing.returncode, 2)

    def test_context_exact_character_and_consistency_duplicate(self):
        work = self.dir / "work"
        (work / "episodes").mkdir(parents=True)
        (work / "02_キャラクター管理.md").write_text(
            "## 主人公の姉\n別人。\n\n## 主人公\n口調は短い。\n",
            encoding="utf-8")
        (work / "03_プロット全体.md").write_text(
            "| 1〜10 | 導入 |\n", encoding="utf-8")
        (work / "04_伏線管理表.md").write_text(
            "| F01 | 鍵 | 2話 | 仕込み済 |\n", encoding="utf-8")
        (work / "07_話数ログ.md").write_text(
            "第1話 始まり F01\n", encoding="utf-8")
        (work / "episodes" / "第001話_始まり.md").write_text(
            self.male_manuscript(), encoding="utf-8")
        context = run(str(SCRIPTS / "novel_context.py"), str(work),
                      "--ep", "2", "--chars", "主人公")
        self.assertEqual(context.returncode, 0, context.stdout + context.stderr)
        self.assertIn("## 主人公\n", context.stdout)
        self.assertNotIn("主人公の姉", context.stdout)
        (work / "episodes" / "第001話_重複.md").write_text(
            self.male_manuscript(), encoding="utf-8")
        consistency = run(str(SCRIPTS / "novel_consistency.py"), str(work),
                          "--from", "1", "--to", "1")
        self.assertEqual(consistency.returncode, 1,
                         consistency.stdout + consistency.stderr)
        self.assertIn("同話数ファイルの重複", consistency.stdout)

    def test_titles_explicit_modes(self):
        manuscript = self.write(
            "short.md", "第1話 朝の台所\n\n朝だった。\n\n彼女は起きた。\n")
        result = run(str(SCRIPTS / "check_titles.py"), "--manuscripts",
                     "--expected-count", "1", str(manuscript))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        titles = self.write("titles.txt", "朝の台所\n夜の市場\n")
        listed = run(str(SCRIPTS / "check_titles.py"), "--list",
                     "--expected-count", "2", str(titles))
        self.assertEqual(listed.returncode, 0, listed.stdout + listed.stderr)



if __name__ == "__main__":
    unittest.main()
