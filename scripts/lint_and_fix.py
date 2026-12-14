#!/usr/bin/env python3
"""Chinese copywriting typography linter and auto-fixer (zero dependencies).

Usage:
  python3 lint_and_fix.py --check <file>
  python3 lint_and_fix.py --fix --in-place <file>
  python3 lint_and_fix.py --fix --quote-style corner <file>
  cat doc.md | python3 lint_and_fix.py --fix
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import List, Tuple

CJK = r"\u4e00-\u9fff\u3400-\u4dbf\uf900-\ufaff"
CJK_PUNCT = r"，。！？；：、（）《》【】「」『』“”‘’……——"

UNITS = (
    "Gbps|Mbps|Kbps|bps|"
    "TiB|GiB|MiB|KiB|"
    "TB|GB|MB|KB|PB|"
    "GHz|MHz|kHz|Hz|"
    "ms|ns|us|μs|"
    "km|cm|mm|nm|μm|"
    "kg|mg|μg|"
    "mL|ml|dB|px|rem|em|pt|dp|sp|fps|rpm|kWh|Wh|mAh|Ah|kW|MW|mV|kV|mA"
)

PROPER_NOUNS = {
    "github": "GitHub",
    "gitlab": "GitLab",
    "javascript": "JavaScript",
    "typescript": "TypeScript",
    "python": "Python",
    "markdown": "Markdown",
    "macos": "macOS",
    "ios": "iOS",
    "ipados": "iPadOS",
    "iphone": "iPhone",
    "ipad": "iPad",
    "macbook": "MacBook",
    "openai": "OpenAI",
    "chatgpt": "ChatGPT",
    "nodejs": "Node.js",
    "nextjs": "Next.js",
    "vuejs": "Vue.js",
    "vscode": "VS Code",
    "mysql": "MySQL",
    "postgresql": "PostgreSQL",
    "mongodb": "MongoDB",
    "redis": "Redis",
    "docker": "Docker",
    "kubernetes": "Kubernetes",
    "graphql": "GraphQL",
    "webpack": "webpack",
    "wifi": "Wi-Fi",
    "youtube": "YouTube",
    "linkedin": "LinkedIn",
    "wordpress": "WordPress",
    "jquery": "jQuery",
    "pytorch": "PyTorch",
    "tensorflow": "TensorFlow",
    "huggingface": "Hugging Face",
    "anthropic": "Anthropic",
    "claude": "Claude",
    "deepseek": "DeepSeek",
    "gemini": "Gemini",
    "copilot": "Copilot",
    "nvidia": "NVIDIA",
}

PROPER_NOUN_RE = re.compile(
    r"(?<![A-Za-z0-9_./-])(" + "|".join(re.escape(k) for k in sorted(PROPER_NOUNS, key=len, reverse=True)) + r")(?![A-Za-z0-9_./-])",
    re.IGNORECASE,
)

FULLWIDTH_TRANS = str.maketrans(
    "０１２３４５６７８９"
    "ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺ"
    "ａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ"
    "　",
    "0123456789"
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "abcdefghijklmnopqrstuvwxyz"
    " ",
)

# Tokens to protect inside a single prose line:
# inline code, math, images, footnote refs/defs, autolinks, raw URLs, emails,
# HTML tags, markdown link destinations
PROTECT_RE = re.compile(
    r"(?m:^( {0,3}\[(?!\^)[^\]\n]+\]:[ \t]*\S+(?:[ \t]+(?:\"[^\"\n]*\"|'[^'\n]*'|\([^)\n]*\)))?[ \t]*)$)"
    r"|(`+[^`]*?`+)"
    r"|(\$\$[^$]+?\$\$)"
    r"|(\$[^$\n]+?\$)"
    r"|(!\[[^\]\n]*\]\([^)\n]*\))"
    r"|(!\[[^\]\n]*\]\[[^\]\n]*\])"
    r"|(!\[[^\]\n]+\])"
    r"|(\[\^[^\]\n]+\]:?)"
    r"|(:[A-Za-z0-9_+-]+:)"
    r"|(\]\([^)\n]+\))"
    r"|(<https?://[^>\s]+>)"
    r"|(https?://[^\s<>()\"'，。！？；：、（）【】《》]+)"
    r"|([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})"
    r"|(<[A-Za-z/][^>\n]*>)"
)

# Leading markdown structural prefix to preserve untouched
MD_PREFIX_RE = re.compile(r"^(\s*(?:>+\s*)*(?:#{1,6}\s+|[-*+]\s+(?:\[[ xX]\]\s+)?|\d+\.\s+)?)")


@dataclass
class Issue:
    line: int
    rule: str
    message: str
    before: str
    after: str


def apply_rules_to_segment(segment: str, quote_style: str) -> Tuple[str, List[Tuple[str, str]]]:
    """Apply typography rules to an unprotected prose segment."""
    changes: List[Tuple[str, str]] = []
    text = segment

    # 1. Full-width digits/letters/space -> half-width
    new_text = text.translate(FULLWIDTH_TRANS)
    if new_text != text:
        changes.append(("FULLWIDTH_ALNUM", "全角数字与字母应使用半角字符"))
        text = new_text

    # 2. Repeated Chinese/ASCII exclamation or question marks
    new_text = re.sub(r"([！？])\1+", r"\1", text)
    new_text = re.sub(r"(?<=[" + CJK + r"])([!?])\1+", lambda m: "！" if m.group(1) == "!" else "？", new_text)
    if new_text != text:
        changes.append(("NO_REPEAT_PUNCT", "避免重复使用感叹号或问号"))
        text = new_text

    has_cjk = re.search(rf"[{CJK}]", text) is not None

    # 3. Ellipsis and dash in Chinese context (before period conversion eats the dots)
    if has_cjk:
        new_text = re.sub(r"\.{3,}", "……", text)
        new_text = re.sub(r"(?<!…)…(?!…)", "……", new_text)
        new_text = re.sub(r"。{3,}", "……", new_text)
        new_text = re.sub(r"(?<=[" + CJK + r"])\s*--\s*(?=[" + CJK + r"])", "——", new_text)
        if new_text != text:
            changes.append(("ELLIPSIS_DASH", "中文省略号应为 ……，破折号应为 ——"))
            text = new_text

    # 4. Half-width punctuation in Chinese context -> full-width
    # Convert when the mark follows CJK, or precedes CJK without a digit before it
    # (protects thousands separators like 1,000, times like 14:30, ratios like 16:9).
    punct_map = {",": "，", ";": "；", "!": "！", "?": "？"}

    def _replace_punct(m: re.Match[str]) -> str:
        return punct_map[m.group(1)]

    new_text = re.sub(r"(?<=[" + CJK + r"])([,;!?])", _replace_punct, text)
    new_text = re.sub(r"([,;!?])(?=[" + CJK + r"])", _replace_punct, new_text)
    # Colon: not between digits (time/ratio) and not in "://" (URLs are stashed anyway)
    new_text = re.sub(r"(?<=[" + CJK + r"]):(?![0-9/])", "：", new_text)
    new_text = re.sub(r":(?=[" + CJK + r"])", "：", new_text)
    # Period: sentence-final in a Chinese segment (not decimals, versions, or domains)
    if has_cjk:
        new_text = re.sub(r"(?<![0-9])\.(?=[" + CJK + r"])", "。", new_text)
        new_text = re.sub(r"(?<=[" + CJK + r"])\.(?=\s|$)", "。", new_text)
        new_text = re.sub(r"(?<=[A-Za-z])\.(?=\s*$)", "。", new_text)
    # Half-width parentheses containing CJK
    new_text = re.sub(r"\(([^()\n]*[" + CJK + r"][^()\n]*)\)", lambda m: f"（{m.group(1).strip()}）", new_text)
    if new_text != text:
        changes.append(("FULLWIDTH_PUNCT", "中文语境应使用全角标点"))
        text = new_text

    # 5. Straight ASCII quotes in Chinese context -> curly quotes
    if has_cjk and ('"' in text or "'" in text):
        new_text = re.sub(r'"([^"\n]*)"', lambda m: f"“{m.group(1)}”", text)
        new_text = re.sub(r"'([^'\n]*)'", lambda m: f"‘{m.group(1)}’", new_text)
        if new_text != text:
            changes.append(("QUOTE_CURLY", "中文语境应使用弯引号"))
            text = new_text

    # 6. Optional quote style normalization (only when curly/corner quotes are used)
    if quote_style == "corner":
        new_text = text.replace("“", "「").replace("”", "」").replace("‘", "『").replace("’", "』")
        if new_text != text:
            changes.append(("QUOTE_STYLE", "统一转换为直角引号"))
            text = new_text

    # 7. Number + % / ‰ / ° / °C / °F should NOT have space
    new_text = re.sub(r"(\d)\s+(°[CF])", r"\1\2", text)
    new_text = re.sub(r"(\d)\s+([%‰°])", r"\1\2", new_text)
    if new_text != text:
        changes.append(("NO_SPACE_SYMBOL", "数字与 %、‰、° 之间不加空格"))
        text = new_text

    # 6. Number + common units should have a single space (e.g., 16GB -> 16 GB)
    new_text = re.sub(
        rf"(?<![A-Za-z0-9_])(\d+(?:\.\d+)?)({UNITS})(?![A-Za-z0-9_])",
        r"\1 \2",
        text,
    )
    if new_text != text:
        changes.append(("SPACE_NUMBER_UNIT", "数字与单位之间应加一个半角空格"))
        text = new_text

    # 7. Space between CJK and Latin letters
    new_text = re.sub(rf"([{CJK}])([A-Za-z])", r"\1 \2", text)
    new_text = re.sub(rf"([A-Za-z])([{CJK}])", r"\1 \2", new_text)
    if new_text != text:
        changes.append(("SPACE_CJK_LATIN", "中英文之间应加一个半角空格"))
        text = new_text

    # 8. Space between CJK and digits (including %/‰/° attached to digits before CJK)
    new_text = re.sub(rf"([{CJK}])([0-9])", r"\1 \2", text)
    new_text = re.sub(rf"([0-9%‰°])([{CJK}])", r"\1 \2", new_text)
    if new_text != text:
        changes.append(("SPACE_CJK_DIGIT", "中文与数字之间应加一个半角空格"))
        text = new_text

    # 9. Remove extraneous spaces adjacent to full-width CJK punctuation
    new_text = re.sub(rf"[ \t]+([{CJK_PUNCT}])", r"\1", text)
    new_text = re.sub(rf"([{CJK_PUNCT}])[ \t]+", r"\1", new_text)
    if new_text != text:
        changes.append(("NO_SPACE_CJK_PUNCT", "全角标点与其他字符之间不加空格"))
        text = new_text

    # 10. Proper noun capitalization
    def _fix_noun(m: re.Match[str]) -> str:
        word = m.group(1)
        canonical = PROPER_NOUNS[word.lower()]
        return canonical

    new_text = PROPER_NOUN_RE.sub(_fix_noun, text)
    if new_text != text:
        changes.append(("PROPER_NOUN_CASE", "专有名词应使用官方标准大小写"))
        text = new_text

    return text, changes


def process_line(line: str, line_no: int, quote_style: str) -> Tuple[str, List[Issue]]:
    """Process a single non-code line while protecting inline code, URLs, and tags."""
    # Preserve Markdown table separator rows or horizontal rules
    stripped = line.strip()
    if not stripped or re.fullmatch(r"[\|\s:\-]+", stripped) or re.fullmatch(r"[-*_]{3,}", stripped):
        return line, []

    prefix_match = MD_PREFIX_RE.match(line)
    prefix = prefix_match.group(1) if prefix_match else ""
    body = line[len(prefix):]

    placeholders: List[str] = []

    def _stash(m: re.Match[str]) -> str:
        idx = len(placeholders)
        placeholders.append(m.group(0))
        return f"\x00P{idx}\x00"

    masked = PROTECT_RE.sub(_stash, body)

    # Split around placeholders so spacing rules do not bleed across stashed tokens
    parts = re.split(r"(\x00P\d+\x00)", masked)
    line_changes: List[Tuple[str, str]] = []
    out_parts: List[str] = []

    def _needs_cjk_space(token: str) -> bool:
        """Return True for raw URLs, emails, and inline code that should have a space next to CJK."""
        if token.startswith("](") or token.startswith("<"):
            return False
        return token.startswith("http://") or token.startswith("https://") or token.startswith("`") or ("@" in token and " " not in token)

    for i, part in enumerate(parts):
        if part.startswith("\x00P") and part.endswith("\x00"):
            idx = int(part[2:-1])
            token = placeholders[idx]
            if _needs_cjk_space(token) and out_parts and out_parts[-1] and re.search(rf"[{CJK}]$", out_parts[-1]):
                out_parts.append(" ")
                line_changes.append(("SPACE_CJK_TOKEN", "中文与行内代码、URL 或邮箱之间应加一个半角空格"))
            out_parts.append(token)
        else:
            fixed_part, changes = apply_rules_to_segment(part, quote_style)
            if (
                i > 0
                and parts[i - 1].startswith("\x00P")
                and parts[i - 1].endswith("\x00")
                and _needs_cjk_space(placeholders[int(parts[i - 1][2:-1])])
                and fixed_part
                and re.match(rf"^[{CJK}]", fixed_part)
            ):
                fixed_part = " " + fixed_part
                changes.append(("SPACE_CJK_TOKEN", "中文与行内代码、URL 或邮箱之间应加一个半角空格"))
            out_parts.append(fixed_part)
            line_changes.extend(changes)

    fixed_line = prefix + "".join(out_parts)
    issues: List[Issue] = []
    if fixed_line != line:
        seen = set()
        for rule, msg in line_changes:
            if rule not in seen:
                seen.add(rule)
                issues.append(
                    Issue(
                        line=line_no,
                        rule=rule,
                        message=msg,
                        before=line.rstrip("\n"),
                        after=fixed_line.rstrip("\n"),
                    )
                )
    return fixed_line, issues


def process_text(text: str, quote_style: str = "curly") -> Tuple[str, List[Issue]]:
    """Lint and fix an entire Markdown or plain-text document."""
    lines = text.splitlines(keepends=True)
    out_lines: List[str] = []
    all_issues: List[Issue] = []

    in_frontmatter = False
    in_fence = False
    fence_char = ""
    fence_len = 0

    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()

        # YAML frontmatter at top of document
        if idx == 1 and stripped == "---":
            in_frontmatter = True
            out_lines.append(line)
            continue
        if in_frontmatter:
            out_lines.append(line)
            if stripped in ("---", "..."):
                in_frontmatter = False
            continue

        # Fenced code blocks (``` or ~~~)
        fence_match = re.match(r"^\s*(`{3,}|~{3,})", line)
        if fence_match:
            marker = fence_match.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len and stripped == marker:
                in_fence = False
            out_lines.append(line)
            continue

        if in_fence:
            out_lines.append(line)
            continue

        fixed_line, issues = process_line(line, idx, quote_style)
        out_lines.append(fixed_line)
        all_issues.extend(issues)

    return "".join(out_lines), all_issues


def main() -> int:
    parser = argparse.ArgumentParser(description="按中文排版规范检查和修正文档")
    parser.add_argument("file", nargs="?", help="输入文件路径（省略时从标准输入读取）")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="仅检查并输出问题报告（默认）")
    mode.add_argument("--fix", action="store_true", help="执行自动修复")
    parser.add_argument("-i", "--in-place", action="store_true", help="配合 --fix 原地写回文件")
    parser.add_argument(
        "--quote-style",
        choices=("curly", "corner"),
        default="curly",
        help="引号风格：curly（默认“”）或 corner（「」）",
    )
    parser.add_argument("--json", action="store_true", help="以 JSON 格式输出检查报告")
    args = parser.parse_args()

    if args.file:
        path = Path(args.file)
        if not path.is_file():
            print(f"错误：找不到文件 {args.file}", file=sys.stderr)
            return 2
        original = path.read_text(encoding="utf-8")
    else:
        original = sys.stdin.read()

    fixed, issues = process_text(original, quote_style=args.quote_style)

    if args.fix:
        if args.in_place:
            if not args.file:
                print("错误：--in-place 需要指定文件路径", file=sys.stderr)
                return 2
            Path(args.file).write_text(fixed, encoding="utf-8")
            print(f"已修复 {args.file}，共处理 {len(issues)} 处规范问题。", file=sys.stderr)
        else:
            sys.stdout.write(fixed)
        return 0

    # Default: --check mode
    if args.json:
        print(json.dumps({"issue_count": len(issues), "issues": [asdict(i) for i in issues]}, ensure_ascii=False, indent=2))
    else:
        if not issues:
            print("检查通过：未发现中文排版规范问题。")
        else:
            print(f"发现 {len(issues)} 处中文排版规范问题：")
            for issue in issues:
                print(f"  L{issue.line} [{issue.rule}] {issue.message}")
                print(f"    - {issue.before}")
                print(f"    + {issue.after}")
    return 1 if issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
