# BranchProof demo video script (human voice, no AI narration)

Current form requirement: **30-60 seconds**, real human voice only
(no TTS/AI narration; native language allowed). This file is synced to
the v2 ~55-second take (2026-12-20). Any earlier longer take is void —
do not record it.

Do not record until real Nexus use exists. Replace the two bracketed
placeholders only with the feature actually used and one true sentence
about that use; never fabricate either. The timing example used during
drafting was for length measurement only and must not be read as fact.

Before recording: terminal font large, `cd` into the repo, clear
scrollback, run the demo once off-camera so caches are warm. Commands
on screen:

```bash
PYTHONPATH=src python3 examples/demo.py
PYTHONPATH=src python3 -m unittest discover -s tests
```

## Primary take, Chinese v2 (~55 seconds, 211 chars with placeholders)

> BranchProof 查 PR 新加的分支测没测——覆盖率总百分比回答不了。看，七个缺口：折扣档、会员加成、负数防护、异常路径。它生成测试骨架，补全后新增覆盖七行。验收很严：通过、不跳过、实测覆盖分支体，第一次没覆盖新行被拒绝，第二次覆盖五百档才接受。五十个测试、零依赖。我最喜欢 Fireworks Nexus 的功能是[功能名]，[一句实况]。BranchProof，找出 PR 忘了写的测试，再证明覆盖率真的动了。

English gloss of the required Nexus sentence (not a separate take):
"My favorite feature about Fireworks Nexus is [feature actually used],
[one true sentence about that use]." Any English take must be timed
end-to-end at 60 seconds or under before use; the Chinese v2 above is
the authoritative take.

Stand-in variant: if live `--fill` has not run and the demo still uses
the disclosed scripted stand-in, replace "补全后新增覆盖七行" with
"演示中模型回复是脚本替身、验收是真的，补全后新增覆盖七行" and drop
the "五十个测试、零依赖" sentence to stay within 60 seconds. Never
present the scripted stand-in as a live model run.

## Screen order (aligned sentence by sentence with demo output)

1. 0-8s: title / "BranchProof for Python PRs" + repo URL
   https://github.com/ZhangHaozhi001/branchproof
2. 8-20s: demo 7-gaps table (discount tiers / member bonus /
   negative-input guard / exception path legible).
3. 20-30s: generated skeleton lines + coverage delta +7 (13 -> 20).
4. 30-42s: fill-in rejected attempt 1, then accepted attempt 2.
5. 42-46s: unittest 50 tests OK (or the README 50-tests line).
6. 46-55s: Nexus sentence over the real Nexus session/Analytics
   screen, then back to the project name to close.

## Recording checklist

- [ ] Real human voice only (no TTS/AI narration) — hard rule.
- [ ] Total length 30-60 seconds, timed on the final export.
- [ ] Repo URL / project name on screen at start or end.
- [ ] Demo output legible: 7 gaps table, +7 delta, rejected-then-accepted.
- [ ] Scripted stand-in disclosed on camera if live `--fill` did not run.
- [ ] Video shows a specific way Nexus was used (rules S6): cut to the
      real Nexus session/Analytics screen and narrate what Nexus did
      on this project. Keep the Nexus Account ID visible; redact only
      API keys, email, and billing details — never redact the Account
      ID, dates, model names, or usage totals.
- [ ] Includes the "My favorite feature about Fireworks Nexus is..."
      segment, filled from real use only.
- [ ] Export MP4, check audio levels, keep under platform size limit,
      verify the uploaded link plays logged-out.
