# Fireworks Ultra-fast Buildathon — TestGap submission checklist

Deadline: **2026-12-21 12:59 CST** (04:59 UTC, UPDATED per official rules rechecked 2026-12-18; the old 15:59 CST is void — 3 hours earlier). HackerSquad submission
opens 2026-12-18. Track: Indie, open-weight model class. Prize pool
$100,000.00 USD total; Indie open-weight top three $11,000.00 /
$4,000.00 / $3,000.00 USD (per eligibility notes 2026-12-17).

## Blocked on account (not code)

- [ ] Fireworks account SMS verification completed (old code expired;
      request a fresh code, fill it, never share it in chat).
- [ ] Registration status moves from Under review to approved; if
      rejected for region, stop — do not work around it.
- [ ] Nexus access confirmed: sign in, run one real task with an
      open-weight model, confirm credits (7-day Pro / $40.00 USD).
      If card binding or payment is demanded: stop, do not bind/pay.
- [ ] `FIREWORKS_API_KEY` available in environment for `--fill`
      (never committed, never pasted into chat or the repo).

## Code (offline, in this repo)

- [x] Diff parsing, AST branch analysis, gap scoring (5/4/2/1).
- [x] Runnable honest-skip skeleton generation.
- [x] Coverage.py JSON ingestion + zero-dep tracer delta proof.
- [x] LLM fill-in loop: prompt builder, static validation, subprocess
      verifier (pass + no-skip + branch-body coverage), feedback retry.
- [x] Fireworks/Nexus client (env key only, open-weight default model).
- [x] Reports: Markdown, PR comment, JSON, SARIF; `--min-score`,
      `--fail-on-gap --fail-on-score` CI gate.
- [x] Offline prompt export `--prompts-out` (works before account opens).
- [x] Demo: 7 gaps, +7 measured delta, reject-then-accept fill loop.
- [x] GitHub Action example (PR comment + SARIF + gate).
- [ ] Run `--fill` against the real model on the pricing demo; keep the
      accepted output + terminal log as evidence. (Needs account above.)
- [ ] Public repo created and pushed; README links resolve; fresh-clone
      demo command verified from a clean directory.

## Submission materials

- [x] Project overview text (SUBMISSION-OVERVIEW.md) (EN + 中文对照 for owner review): problem,
      pipeline, verifier accept rule, measured demo numbers, limits.
- [ ] Public GitHub repo URL (rules S6), link tested logged-out.
- [ ] Demo video: real human voice (EN or 中文 take per DEMO-SCRIPT.md),
      no AI narration; must run the project on a real input AND show a
      specific way Nexus was used (rules S6) — scripted stand-in fill
      must be disclosed as such on camera, never as a live model run.
- [ ] TWO Nexus usage screenshots, redacted (rules S6): Analytics > Usage
      (usage chart, total tokens, model names) AND Savings (estimated
      savings + spend), build dates visible; plus a short note on how
      Nexus activity contributed. Crop/blur email and any key material.
- [ ] Upload Nexus proof, THEN click "I'm ready to submit" (solo
      readiness unlocks after proof, rules S6), then submit; project
      overview <=180 characters naming user/problem/approach (166,
      see SUBMISSION-OVERVIEW.md); list every builder, track, coding
      agent actually connected to Nexus + model option ("Open only"),
      disclose material AI assistance and prior work (rules S4/S6);
      video includes "My favorite feature about Fireworks Nexus
      is..." segment; keep a timestamped copy of the entry (S5).
- [ ] Track/model-class fields: Indie / open-weight, solo, residence
      answered truthfully (China).
- [ ] Final read-back of every form field before submit; screenshot the
      confirmation page; record submission ID/time here.

- [ ] NAME COLLISION DECISION (found 2026-12-18): HackerSquad already
      lists a submitted "TestGap" in this event (solo, Startup track,
      TypeScript/Vitest + mutation verification, github gomyway/testgap,
      submitted 2026-12-17). Verify whether gomyway is a teammate
      double-submit; either way decide before pushing whether to rename
      this Indie/Python entry to avoid same-event judge confusion.
      Differentiation if kept: Python branch-level gaps + branch-body
      coverage proof vs their TS function-level + mutation proof.

## Honesty guardrails

- Demo fill-in stand-in is labelled scripted in code and script; never
  present it as a live model run. Live evidence only after `--fill` runs.
- Coverage claims only from measured runs (+7 lines on pricing demo).
- Payout to mainland China is unconfirmed in official materials; that
  risk was accepted at registration, not hidden.
