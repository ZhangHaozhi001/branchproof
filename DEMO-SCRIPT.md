# BranchProof demo video script (human voice, no AI narration)

Rules reminder: presenter must be a real human voice; native language is
allowed. Record screen + voice together, or voice over the screen capture.
Target length 90-120 seconds. Two takes planned: English (primary) and
Chinese (backup / if English delivery is rough). Read the version you can
deliver most naturally — a fluent Chinese take beats a stumbled English one.

Before recording: terminal font large, `cd` into the repo, clear scrollback,
run the demo once off-camera so caches are warm. Commands on screen:

```bash
PYTHONPATH=src python3 examples/demo.py
PYTHONPATH=src python3 -m unittest discover -s tests
```

## English take (~110 seconds)

[0:00, face or title card]
"Coverage tools tell you a repo is at seventy-one percent. They don't
answer the reviewer's real question: did this pull request test the
branches it just added? BranchProof does."

[0:12, screen: examples/pricing/pr.patch, scroll the diff]
"Here's a small PR: tiered discounts, a member bonus, a guard for negative
input. The existing test suite only covers a small order."

[0:22, run demo, gap table appears]
"BranchProof reads the diff, walks the AST of the changed files, and ranks
seven gaps: every discount tier, the negative-input guard, the member
bonus, the exception path. Each row names the exact condition a missing
test must arrange. Score four means no test even references the function;
with coverage data, proven-untested branches score five."

[0:45, generated skeleton file]
"It also generates a runnable test skeleton — honest skips, never fake
assertions, because we know the condition, not the expected behaviour.
That skip message is exactly the prompt an open-weight model needs."

[0:58, fill-in loop output]
"So the fill-in loop asks the model, then verifies before accepting. In this recording the model reply is a scripted stand-in, labelled in the code — the verifier, rejection and coverage measurement are real:"
the test must pass, must not skip, and must measurably execute the
branch body. Watch attempt one: a small-order test passes but covers
nothing new, so it's rejected with that feedback. Attempt two covers
the five-hundred tier and is accepted. Measured, not asserted —
the coverage delta on this PR is plus seven newly covered lines."

[1:25, tests green + SARIF/PR comment mention]
"Forty-two unit tests, zero dependencies, Python standard library only.
Output as Markdown, a PR comment, JSON, or SARIF for code scanning,
with a CI gate that fails on high-score gaps."

[1:32, Nexus segment — FILL-AFTER-NEXUS, required by submission guide]
"My favorite feature about Fireworks Nexus is FILL-AFTER-NEXUS (name the
feature actually used, with the on-screen Nexus session as evidence)."
Also narrate here how Nexus was used with the coding agent on this
project; never script this before real Nexus use exists.

[1:40, close]
"BranchProof: find the tests your PR forgot, then prove the coverage moved.
Built for the Fireworks Ultra-fast Buildathon, Indie track, open-weight
models via Nexus. Thanks for watching."

## 中文版 (~110 秒)

[0:00] "覆盖率工具只会告诉你整个仓库是百分之七十一。它回答不了评审
真正问的问题：这个 PR 新加的分支，到底测了没有？BranchProof 回答这个问题。"

[0:12, 画面: pr.patch] "这是一个小 PR：阶梯折扣、会员加成、负数输入
防护。现有测试只覆盖了一个小额订单。"

[0:22, 跑 demo] "BranchProof 读 diff、遍历改动文件的语法树，排出七个缺口：
每个折扣档、负数防护、会员加成、异常路径。每一行都写清缺失测试必须
构造的确切条件。四分表示没有任何测试引用过这个函数；接上覆盖率数据，
被证实未测的分支是五分。"

[0:45, 生成的骨架] "它还会生成可运行的测试骨架——诚实的 skip，绝不
假装断言，因为我们知道条件、不知道期望行为。而这条 skip 信息，正是
开源模型需要的提示词。"

[0:58, fill-in 输出] "补全循环向模型提问，然后验收才接受。本录像中模型回复是代码里明示的脚本替身，验收、拒绝与覆盖实测是真的："测试必须
通过、不能 skip、必须实测执行到分支体。看第一次尝试：小额订单测试
通过了，但没覆盖任何新行，被拒绝并把原因反馈回去。第二次覆盖了
五百档，被接受。覆盖率增量是实测的：这个 PR 新增覆盖七行。"

[1:25] "四十二个单元测试、零依赖、只用 Python 标准库。输出支持
Markdown、PR 评论、JSON 和 SARIF，还能做 CI 门禁。"

[1:32, Nexus 段 — 真用后填，提交指南必填] "我最喜欢 Fireworks Nexus
的功能是 FILL-AFTER-NEXUS（说真用过的功能，画面切 Nexus 会话为证）。"
同时讲清 Nexus 与编码 agent 在本项目里怎么配合；真用之前不许预写。

[1:40] "BranchProof：找出 PR 忘了写的测试，再证明覆盖率真的动了。谢谢观看。"

## Recording checklist

- [ ] Real human voice only (no TTS/AI narration) — hard rule.
- [ ] Show the repo URL / project name on screen at start or end.
- [ ] Demo output legible: 7 gaps table, +7 delta, rejected-then-accepted.
- [ ] Video itself shows a specific way Nexus was used (rules S6):
      cut to the Nexus session/dashboard (redacted, no keys ever) and
      narrate what Nexus did on this project. Do not record until real
      Nexus use exists; the scripted stand-in must be disclosed.
- [ ] Includes "My favorite feature about Fireworks Nexus is..." segment (submission guide) from real use.
- [ ] Export MP4, check audio levels, keep under platform size limit.
