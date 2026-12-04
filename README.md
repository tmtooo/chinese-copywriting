# chinese-copywriting

一个 Agent Skill：按中文排版规范检查并修正文档。

- 中英文、数字之间自动加空格，全角/半角标点规范化
- 数字与单位、专有名词大小写修正
- 附 Python 脚本自动检查与修复，自动跳过代码块、链接、公式等 Markdown 结构

## 使用

把本仓库放入 agent 的 skills 目录即可。处理文件时先运行脚本做确定性修复，再人工复核语境：

```bash
python3 scripts/lint_and_fix.py --check <file>        # 仅检查
python3 scripts/lint_and_fix.py --fix --in-place <file>  # 原地修复
```

详细规则见 [SKILL.md](SKILL.md) 与 [references/rules.md](references/rules.md)。

要求：Python 3.8+，零第三方依赖。运行测试：`python3 -m unittest discover -s tests`

## License

[MIT](LICENSE)
