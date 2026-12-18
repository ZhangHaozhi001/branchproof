# BranchProof for Python PRs

**Find the tests your PR forgot — then prove the coverage moved.**

> Name note (checked 2026-12-19): an unrelated Ruby gem also called
> `branchproof` (MC/DC analysis for Ruby tests, github.com/lucianghinda/branchproof)
> exists. This project is the Python PR-diff tool above — different language,
> different job (changed-branch gaps + verified model-filled tests), no affiliation.
> Always cite it with its subtitle: *BranchProof for Python PRs*.

BranchProof reads a pull-request diff, finds the changed branches that no test
exercises, generates a runnable test skeleton for each one, and measures the
line-coverage delta when those tests are filled in. Zero dependencies,
Python 3.10+, works offline.

## Why

Coverage tools tell you a whole repo is at 71%. They do not answer the only
question a reviewer actually asks: *did this PR test the branches it just
added?* BranchProof answers that question per branch, ranked by risk, with the
exact condition each missing test must arrange.

## Quick start

```bash
# from a checkout of this repo, no install needed:
PYTHONPATH=src python3 -m branchproof analyze \
  --diff pr.patch --repo . --tests tests \
  --generate tests/test_branchproof_generated.py

# or against git directly:
PYTHONPATH=src python3 -m branchproof analyze --git-base origin/main --repo .

# optional: feed real coverage data (coverage.py JSON) for sharper scoring
coverage run -m pytest && coverage json -o coverage.json
PYTHONPATH=src python3 -m branchproof analyze --diff pr.patch --coverage coverage.json

# CI gate: fail when an untested changed branch scores >= 4
PYTHONPATH=src python3 -m branchproof analyze --git-base origin/main --fail-on-gap

# PR comment / SARIF for code scanning
PYTHONPATH=src python3 -m branchproof analyze --git-base origin/main --format pr-comment
PYTHONPATH=src python3 -m branchproof analyze --git-base origin/main --format sarif

# LLM fill-in prompts, exported offline (no model account needed)
PYTHONPATH=src python3 -m branchproof analyze --diff pr.patch --prompts-out prompts.json

# LLM fill-in loop (open-weight model via Fireworks/Nexus; env key only).
# A candidate test is accepted only if it passes, does not skip, and is
# measured executing the target branch body; rejections feed back as
# prompt feedback for the next attempt.
FIREWORKS_API_KEY=... PYTHONPATH=src python3 -m branchproof analyze \
  --diff pr.patch --fill --generate tests/test_branchproof_filled.py
```

## Demo (30 seconds)

```bash
PYTHONPATH=src python3 examples/demo.py
```

The demo PR adds tiered discounts; the existing suite only covers a small
order. BranchProof reports 7 gaps (each discount tier, the negative-input guard,
the member bonus, the exception path), generates a skeleton test file, and
measures a real coverage delta of **+7 newly covered lines** after the
generated tests are filled in — measured with a built-in `sys.settrace`
fallback, so no coverage.py install is required to prove the delta. The
demo then runs the fill-in loop with a scripted stand-in client (labelled
as such in code): a vacuous small-order test is rejected for covering
nothing new, a real tier test is accepted after measured branch-body
coverage. Swap in `FireworksClient` for the live open-weight model.

## How it works

1. **Parse the diff** — unified/git diff, added lines with new-file numbers,
   renames, new/deleted/binary files handled (`diffparse.py`).
2. **Find changed branches** — AST walk of each changed Python file:
   `if/elif/else`, `for`, `while`, `except`, ternary, boolean ops,
   comprehension filters, `match`
   cases, attributed to the enclosing function/method (`analyze.py`).
3. **Score the gaps** — coverage-missing lines score 5, changed branch in a
   function no test references scores 4, changed branch in a tested function
   scores 1 (checklist item, not an alarm).
4. **Generate tests** — one explicitly-skipped unittest per gap naming the
   exact condition to arrange; import-guarded so the file runs green
   anywhere. Generated tests never fake-assert behaviour we cannot know
   (`generate.py`).
5. **Prove the delta** — coverage.py JSON ingestion, or the zero-dependency
   tracer, diffed before/after (`coverage.py`).
6. **Fill and verify** — each gap becomes a model prompt; candidate tests
   are statically checked (no skips, no network/process imports), run in a
   subprocess, and accepted only if they pass *and* execute branch-body
   lines. Rejection reasons feed the next attempt (`fill.py`).

See [ARCHITECTURE.md](ARCHITECTURE.md) for design decisions and limits.

## How it differs from diff-coverage tools

Tools like diff-cover report what percentage of changed *lines* a
coverage report executed. BranchProof works at branch level and goes two
steps further: it names the exact condition each missing test must
arrange (usable with no coverage setup at all, sharpened by coverage
data when present), generates the test skeleton, and verifies
model-filled tests by measured branch-body execution instead of
trusting a green run.

## Roadmap

- Live fill-in evidence run against Nexus once the account is approved
  (loop, verifier, and client are built and unit-tested offline).
- JavaScript/TypeScript branch analysis behind the same gap model.
- Call-graph test-reference detection to replace name matching.

## Status

Hackathon build: diff parsing, branch analysis, scoring, generation,
coverage delta, LLM fill-in loop with proof-based acceptance, PR-comment
and SARIF reports, CI gate, demo, and 50 unit tests are in and green.
The only network call anywhere is the opt-in `--fill` model request
(env-provided key); everything else runs offline. See
SUBMISSION-CHECKLIST.md for what remains (account approval, live run,
video) and DEMO-SCRIPT.md for the presenter script.

## 中文说明

BranchProof 读 PR 的 diff，找出改了却没被任何测试覆盖的分支，按风险排序，
为每个缺口生成可运行的测试骨架（明确 skip 并写清要构造的条件，绝不
假装断言），填好后实测覆盖率增量。零依赖、Python 3.10+、可离线运行。
快速体验见上方 Demo 命令；设计与边界见 ARCHITECTURE.md。

## License

MIT
