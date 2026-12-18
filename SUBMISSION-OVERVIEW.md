# BranchProof — submission overview (draft for HackerSquad form)

## Form fields (rules S6, rechecked 2026-12-18)

- Project overview (<=180 characters, 170; names user, problem, approach per rules S6): "For PR reviewers: BranchProof finds changed branches no test exercises, generates honest test skeletons, and verifies model-filled tests by measured branch-body coverage."
- Track: Indie. Model option: open-weight only. Builder: solo, residence China (truthful).
- Coding agent + AI disclosure: built with a disclosed AI coding assistant; Nexus use must be shown with Analytics + Savings screenshots and a contribution note — fill only from real Nexus activity, never fabricated.
- Deadline: 2026-12-21 04:59 UTC = 12:59 CST (updated; old 15:59 CST void).

## English (paste-ready)

**BranchProof: find the tests your PR forgot — then prove the coverage moved.**

Coverage tools report a whole-repo percentage. They don't answer the
reviewer's real question: did this pull request test the branches it just
added? BranchProof reads the PR diff, walks the AST of every changed Python
file, and ranks the changed branches with weak or no test cover — proven
untested by coverage data (score 5), in functions no test references
(score 4), or checklist items (score 1). Each gap names the exact
condition a missing test must arrange.

That condition is also a precise prompt. BranchProof's fill-in loop asks an
open-weight model (via Fireworks Nexus) for one test per gap, then
verifies before accepting: the candidate must parse, contain a real
TestCase, use no skips and no network/process machinery, pass in a timed
subprocess, and be *measured* executing the target branch body with a
built-in tracer. A vacuous test that passes without covering the branch
is rejected, and the rejection reason feeds the next attempt. Generated
skeletons without the model are honest skips — never fake assertions.

Demo: a pricing PR adds tiered discounts while existing tests cover only
a small order. BranchProof reports 7 gaps and measures a +7 newly-covered-line
delta; the fill-in loop rejects a small-order test for covering nothing
new, then accepts a tier test after measured branch coverage.

Zero dependencies, Python 3.10+ standard library only. Reports in
Markdown, PR-comment, JSON, and SARIF formats, with a CI gate and a
GitHub Action example. 50 unit tests. Limits, stated plainly: Python
targets only, name-based test-reference detection, and the verifier is a
CI-grade checker, not a hostile-code sandbox.

Built new during the buildathon period; no prior codebase and no third-party code (Python standard library only). Track: Indie. Model class: open-weight. Solo builder.

## 中文对照（供本人核对，不提交）

**BranchProof：找出 PR 忘了写的测试，再证明覆盖率真的动了。**

覆盖率工具只报全仓百分比，回答不了评审真正的问题：这个 PR 新加的分支
测了没有？BranchProof 读 PR diff、遍历改动文件的语法树，给弱覆盖/无覆盖的
改动分支排序——覆盖率证实未测 5 分、函数无测试引用 4 分、清单项 1 分，
每个缺口写清缺失测试必须构造的确切条件。

这个条件同时是精确提示词。补全循环向开源模型（经 Fireworks Nexus）
逐缺口要一个测试，验收才接受：必须可解析、含真 TestCase、无 skip、
无网络/进程调用、在限时子进程中通过、且被内置追踪器实测执行到分支体。
空转通过但没覆盖分支的测试会被拒绝，拒绝原因反馈给下一轮。无模型时
生成的骨架是诚实 skip，绝不假装断言。

演示：定价 PR 加阶梯折扣、现有测试只覆盖小额订单，BranchProof 报 7 个
缺口、实测新增覆盖 7 行；补全循环拒绝小额订单测试（没覆盖新行），
接受实测覆盖到折扣档的测试。

零依赖、Python 3.10+ 标准库。输出 Markdown/PR 评论/JSON/SARIF，带 CI
门禁与 GitHub Action 示例，50 个单元测试。边界明说：只支持 Python、
测试引用为名字匹配、验收器是 CI 级检查而非恶意代码沙箱。

构建期内新建，无既有代码库、无第三方代码（只用 Python 标准库）。赛道 Indie，模型类开源，单人。
