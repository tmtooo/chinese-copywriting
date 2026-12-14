#!/usr/bin/env python3
"""Regression tests for scripts/lint_and_fix.py (stdlib unittest, zero dependencies).

Run: python3 -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from lint_and_fix import process_text


def fix(text: str, quote_style: str = "curly") -> str:
    return process_text(text, quote_style=quote_style)[0]


class TestSpacing(unittest.TestCase):
    def test_cjk_latin_digit_spacing(self):
        self.assertEqual(fix("我在github上提交了3个PR"), "我在 GitHub 上提交了 3 个 PR")

    def test_number_unit(self):
        self.assertEqual(fix("内存16GB,延迟50ms"), "内存 16 GB，延迟 50 ms")

    def test_no_space_symbols(self):
        self.assertEqual(fix("湿度 90 %,温度 25 °C"), "湿度 90%，温度 25°C")

    def test_fullwidth_punct_no_space(self):
        self.assertEqual(fix("买了一部 iPhone ，好开心"), "买了一部 iPhone，好开心")


class TestPunctuation(unittest.TestCase):
    def test_sentence_period(self):
        self.assertEqual(fix("今天天气真好."), "今天天气真好。")
        self.assertEqual(fix("我用的是 Python."), "我用的是 Python。")

    def test_comma_after_latin_before_cjk(self):
        self.assertEqual(fix("写 Python,感觉不错"), "写 Python，感觉不错")

    def test_protected_numbers(self):
        self.assertEqual(fix("价格 1,000 元,时间 14:30,比例 16:9,版本 v2.4.1,圆周率 3.14"),
                         "价格 1,000 元，时间 14:30，比例 16:9，版本 v2.4.1，圆周率 3.14")

    def test_ellipsis_and_dash(self):
        self.assertEqual(fix("他说...就走了"), "他说……就走了")
        self.assertEqual(fix("这是中文--破折号"), "这是中文——破折号")

    def test_straight_quotes(self):
        self.assertEqual(fix('他说"中文引号"很好'), "他说“中文引号”很好")

    def test_corner_quote_style(self):
        self.assertEqual(fix("他说“你好”", quote_style="corner"), "他说「你好」")

    def test_repeated_punct(self):
        self.assertEqual(fix("太厉害了!!!真的吗???"), "太厉害了！真的吗？")

    def test_parens(self):
        self.assertEqual(fix("这是一个(中文)括号"), "这是一个（中文）括号")


class TestFullwidth(unittest.TestCase):
    def test_fullwidth_alnum(self):
        self.assertEqual(fix("数字１２３和字母ＡＢＣ"), "数字 123 和字母 ABC")


class TestProperNouns(unittest.TestCase):
    def test_common_nouns(self):
        self.assertEqual(fix("我在 github 上用 vscode 和 chatgpt"), "我在 GitHub 上用 VS Code 和 ChatGPT")

    def test_no_false_positive_in_paths(self):
        self.assertEqual(fix("运行 python3 脚本"), "运行 python3 脚本")


class TestProtection(unittest.TestCase):
    def test_code_block_untouched(self):
        src = "```python\nx = '中文,no space'\n```\n正文没空格的GitHub"
        out = fix(src)
        self.assertIn("x = '中文,no space'", out)
        self.assertIn("正文没空格的 GitHub", out)

    def test_inline_code_and_url_untouched(self):
        src = "看`code,中文`和 https://example.com/a,b 再说"
        out = fix(src)
        self.assertIn("`code,中文`", out)
        self.assertIn("https://example.com/a,b", out)

    def test_frontmatter_untouched(self):
        src = "---\ntitle: 中文,no\n---\n正文。"
        self.assertEqual(fix(src), src)

    def test_english_sentence_kept(self):
        src = "他说 Stay hungry, stay foolish. 然后离开了"
        out = fix(src)
        self.assertIn("Stay hungry, stay foolish.", out)

    def test_image_syntax_untouched(self):
        # The ! of ![alt](src) must not become full-width ！after CJK text
        for src in (
            "见下图![截图](a.png)，效果不错。\n",
            "![单独一行](b.png)\n",
            "> ![引用块里](c.png)\n",
            "参考式图片![说明][img1]在这里。\n",
            "快捷式图片![图]在这里。\n",
            "如图所示![截图](a.png)。\n",
        ):
            self.assertEqual(fix(src), src)

    def test_footnote_untouched(self):
        # [^1]: must keep its half-width colon or the footnote breaks
        for src in (
            "这是正文[^1]。\n",
            "[^1]:注脚说明文字。\n",
            "[^2]: 这是带空格的注脚。\n",
        ):
            self.assertEqual(fix(src), src)

    def test_emoji_shortcode_untouched(self):
        # :smile: next to CJK must not become ：smile：
        for src in (
            "太棒了:smile:继续。\n",
            "发布成功:tada:感谢大家。\n",
            "这个方案:+1:没问题。\n",
        ):
            self.assertEqual(fix(src), src)


    def test_reference_link_definition_untouched(self):
        # [ref]: url "标题" — straight quotes in the title must stay straight,
        # or the link title breaks; footnote bodies still get proofread
        for src in (
            '[ref]: https://example.com "标题"\n',
            "[ref2]: /path/to/page (说明)\n",
            "[ref3]: https://example.com '标题'\n",
        ):
            self.assertEqual(fix(src), src)
        self.assertEqual(fix("[^1]: 注脚正文,需要校对.\n"), "[^1]: 注脚正文，需要校对。\n")


if __name__ == "__main__":
    unittest.main()
