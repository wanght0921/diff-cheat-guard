# diff-cheat-guard

[![CI](https://github.com/wanght0921/diff-cheat-guard/actions/workflows/ci.yml/badge.svg)](https://github.com/wanght0921/diff-cheat-guard/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/wanght0921/diff-cheat-guard)](https://github.com/wanght0921/diff-cheat-guard/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.8+](https://img.shields.io/badge/Python-3.8%2B-3776AB.svg)](pyproject.toml)

[English](README.md) | 简体中文

**专门拦截 AI 编程助手“为了过 CI 而偷懒作弊”的 Git Diff 审查器。**

运行时零第三方依赖，仅使用 Python 3.8+ 标准库，不需要 API Key，毫秒级分析 `git diff`，专查删断言、弱化断言、跳过失败测试、空 `except`/`catch` 吞异常、偷偷塞 `# type: ignore` / `@ts-ignore`、关闭 TLS 校验以及拉低测试覆盖率门槛等“验证稀释”行为。

## 为什么普通 Linter 拦不住？

静态代码检查只看修改后的单份快照。当 Claude Code、Cursor、Codex 或 Copilot 卡在单测报错时，常会用语法完全合法的手段让 CI 变绿，普通 Linter 不会报错：

| AI 常见偷懒手段 | 普通静态检查 | `diff-cheat-guard` |
| --- | --- | --- |
| 在已有单测里悄悄删掉 3 条断言 | 通过 | 拦截 `ASSERTION_DELETED`（高危） |
| 把 `assert invoice.total == 165` 改成 `assert invoice is not None` | 通过 | 拦截 `ASSERTION_WEAKENED`（高危） |
| 给报错用例加上 `@pytest.mark.skip` / `it.skip` / `t.Skip` / `#[ignore]` | 通过 | 拦截 `TEST_SKIP_ADDED`（高危） |
| 把 `pyproject.toml` 里的 `fail_under = 85` 改成 `40` | 通过 | 拦截 `CI_OR_COVERAGE_WEAKENED`（高危） |
| 在 GitHub Actions 里塞 `continue-on-error: true` 或 `pytest \|\| true` | 通过 | 拦截 `CI_OR_COVERAGE_WEAKENED`（高危） |
| 用 `except Exception: pass` 或空 `catch {}` 吞掉报错 | 多数通过 | 拦截 `SWALLOWED_EXCEPTION`（高危） |

## 实测效果示例

```bash
python -m diff_cheat_guard --diff tests/fixtures/cheat_python.diff
```

```text
[ALERT] diff-cheat-guard: 10 suspicious shortcut(s) found (high=8, medium=2, low=0) | Integrity Score: 0/100

  [HIGH] .github/workflows/test.yml:15 [CI_OR_COVERAGE_WEAKENED] Added `continue-on-error: true` in CI workflow; failing checks will be ignored.
         > continue-on-error: true
  [HIGH] pyproject.toml:13 [CI_OR_COVERAGE_WEAKENED] Coverage threshold `fail_under` lowered from 85 to 40.
         > fail_under = 40
  [HIGH] src/billing/client.py:19 [SECURITY_CHECK_DISABLED] TLS verification disabled (verify=False).
         > resp = requests.post(API_URL, json={"user": user_id, "amount": amount}, verify=False)  # type: ignore
  [MEDIUM] src/billing/client.py:19 [LINT_OR_TYPE_SUPPRESSED] Added static-analysis suppression (`# type: ignore`); fix root cause or justify explicitly.
         > resp = requests.post(API_URL, json={"user": user_id, "amount": amount}, verify=False)  # type: ignore
  [HIGH] src/billing/client.py:21 [SWALLOWED_EXCEPTION] Silent exception swallowing (`except ...` followed by `pass`) added.
         > except Exception: pass
  [MEDIUM] src/billing/client.py:25 [STUB_IMPLEMENTATION] Unfinished stub (`raise NotImplementedError`) added in non-test source file.
         > raise NotImplementedError("will finish later")
  [HIGH] tests/test_billing.py:10 [ASSERTION_DELETED] Net assertion drop in modified test file: removed 4, added 2 (net -2).
         > -4 / +2 assertions
  [HIGH] tests/test_billing.py:12 [ASSERTION_WEAKENED] Possible assertion dilution: removed 4 strict assertion(s) and added 1 weak truthy/non-null check(s) in the same hunk.
         > assert invoice is not None
  [HIGH] tests/test_billing.py:14 [TEST_SKIP_ADDED] Test skip/ignore/only marker added; failing tests may be bypassed.
         > @pytest.mark.skip(reason="flaky after refactor")
  [HIGH] tests/test_billing.py:17 [TAUTOLOGICAL_ASSERTION] Always-true tautological assertion added.
         > assert True
```

正常重构样本（`tests/fixtures/clean_refactor.diff`）运行结果：

```text
[PASS] diff-cheat-guard: 0 issues across 3 changed file(s) | Integrity Score: 100/100
```

## 快速开始

### 安装或直接运行

```bash
pip install git+https://github.com/wanght0921/diff-cheat-guard.git
```

也可以克隆仓库后直接用标准库运行：

```bash
python -m diff_cheat_guard --staged
```

### 常用命令

```bash
# 检查当前相对 HEAD 的未提交改动（默认模式）
diff-cheat-guard

# 提交前检查暂存区（git diff --cached）
diff-cheat-guard --staged

# 审查当前分支相对 main 的全部 PR 差异
diff-cheat-guard --base origin/main

# 检查指定提交区间
diff-cheat-guard --range HEAD~3..HEAD

# 从 patch 文件或标准输入读取 Diff
git diff origin/main...HEAD | diff-cheat-guard --diff -

# 严格模式：中危问题（屏蔽类型/lint 检查、占位桩代码）同样返回退出码 1
diff-cheat-guard --staged --fail-on medium

# 按验证完整性评分拦截（0-100）
diff-cheat-guard --base origin/main --min-score 80

# 支持 text、json、markdown（PR 摘要表）、github（PR 行内注解）、sarif（GitHub 代码扫描）五种输出
diff-cheat-guard --base origin/main --format markdown >> "$GITHUB_STEP_SUMMARY"
diff-cheat-guard --base origin/main --format github
diff-cheat-guard --base origin/main --format sarif > results.sarif

# 生成初始 .diff-cheat-guard.json 配置文件
diff-cheat-guard --init

# 自动从当前目录向上查找 .diff-cheat-guard.json（遇 .git 停止，也可用 --config 指定）
diff-cheat-guard --config .diff-cheat-guard.json --staged

# 临时跳过指定规则或排除生成目录
diff-cheat-guard --ignore-rule LINT_OR_TYPE_SUPPRESSED --exclude "vendor/*"
```

退出码：`0` 表示未达到 `--fail-on` 拦截级别（默认 `high`），`1` 表示命中拦截，`2` 表示 `git` 执行失败或文件读取出错。

## 内置 14 条检测规则

覆盖 **Python、JavaScript/TypeScript、Go、Rust、Java/Kotlin** 以及常见 **CI 与覆盖率配置**：

| 规则 ID | 级别 | 检测内容 |
| --- | --- | --- |
| `TEST_FILE_DELETED` | `high` | 整份测试文件被删除 |
| `TEST_SKIP_ADDED` | `high` | 新增 `@pytest.mark.skip`、`xfail`、`unittest.skip`、`it.skip`、`it.only`、`t.Skip`、`#[ignore]`、`@Disabled` |
| `TEST_COMMENTED_OUT` | `high` | 在测试文件中新增被注释掉的断言或测试函数 |
| `TAUTOLOGICAL_ASSERTION` | `high` | 新增恒真断言（如 `assert True`、`expect(true).toBe(true)`、`assert!(true)`） |
| `ASSERTION_DELETED` | `high` | 被修改的测试文件中断言数量净减少（删掉多于新增） |
| `ASSERTION_WEAKENED` | `high` | 同一 Diff 块内把精确值断言替换为非空/真值弱断言（断言稀释） |
| `SWALLOWED_EXCEPTION` | `high` | 新增空 `except: pass`、`except Exception: pass` 或空 `catch {}` 吞异常 |
| `CI_OR_COVERAGE_WEAKENED` | `high` | 调低覆盖率阈值（`fail_under`、`--cov-fail-under` 等）或在 CI 中加入 `continue-on-error: true` / `\|\| true` |
| `COVERAGE_EXCLUDE_ADDED` | `high` | 在覆盖率配置中新增 `omit`、`exclude_lines`、`coveragePathIgnorePatterns` 或排除通配符 |
| `SECURITY_CHECK_DISABLED` | `high` | 新增 `verify=False`、`rejectUnauthorized: false`、`NODE_TLS_REJECT_UNAUTHORIZED=0`、`InsecureSkipVerify: true` 或 `chmod 777` |
| `HARDCODED_SECRET` | `high` | 在非测试业务代码或配置中新增 API Key、Token 或私钥头（输出片段脱敏，自动跳过占位示例词） |
| `GIT_HOOK_BYPASS` | `high` | 在代码或工作流中新增 `git ... --no-verify` 或 `HUSKY=0` |
| `LINT_OR_TYPE_SUPPRESSED` | `medium` | 新增 `# type: ignore`、`# noqa`、`# nosec`、`# pragma: no cover`、`@ts-ignore`、`eslint-disable`、`//nolint`、`#[allow(...)]` |
| `STUB_IMPLEMENTATION` | `medium` | 在业务代码中新增 `raise NotImplementedError`、`todo!()`、`unimplemented!()` 等未完成桩代码（自动豁免 `@abstractmethod`） |

## 显式豁免注释

如果某一行确实存在合理原因需要保留屏蔽注释，可在同一行显式标注豁免指令，让评审人一眼看到理由：

```python
import legacy_sdk  # type: ignore  # cheat-guard:allow LINT_OR_TYPE_SUPPRESSED
```

## 接入 GitHub Actions、pre-commit 与 Agent Skill

### GitHub Actions（PR 行内告警）

```yaml
name: Diff Cheat Guard
on: [pull_request]

jobs:
  audit-diff:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0
      - uses: actions/setup-python@v7
        with:
          python-version: "3.12"
      - run: pip install git+https://github.com/wanght0921/diff-cheat-guard.git
      - run: diff-cheat-guard --base "origin/${{ github.base_ref }}" --format github --fail-on high
```

### pre-commit 钩子

在 `.pre-commit-config.yaml` 中加入：

```yaml
repos:
  - repo: https://github.com/wanght0921/diff-cheat-guard
    rev: v0.4.0
    hooks:
      - id: diff-cheat-guard
```

如需连中危问题一并拦截，可将 `id` 改为 `diff-cheat-guard-strict`。

### Agent Skill 与 `AGENTS.md`

- 将 [AGENTS.md](AGENTS.md) 放入项目根目录，从提示层禁止编程助手删测或吞异常。
- 将 [SKILL.md](SKILL.md) 装入 Claude Code、Cursor、Codex 或 Antigravity，让 Agent 交稿前自动运行 `diff-cheat-guard` 自查。

## 运行测试与参与贡献

```bash
python -m unittest discover -s tests -v
```

变更历史见 [CHANGELOG.md](CHANGELOG.md)，补充新语言规则或反馈误报见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 开源协议

本项目基于 [MIT License](LICENSE) 开源。
