# BranchProof architecture

## Pipeline

```
PR diff (file or git)          existing tests          coverage.json (optional)
        |                            |                          |
        v                            v                          v
  diffparse.parse_unified_diff   scan_test_refs        load_coverage_json
        |  FileDiff[]: added lines w/ new-file numbers
        v
  analyze.find_gaps  -- AST branches of changed files, touched by added lines
        |  Gap[]: path, function, branch kind/line/condition, reason, score
        +--> cli.render_markdown / render_json   (ranked report, CI gate)
        +--> generate.generate_tests             (runnable unittest skeleton)
        +--> coverage.measure_line_coverage + coverage_delta  (proof)
```

## Modules

| module | responsibility | key types |
|---|---|---|
| `diffparse.py` | unified/git diff parsing | `FileDiff`, `AddedLine` |
| `analyze.py` | AST branch extraction + gap scoring | `Branch`, `FunctionInfo`, `Gap` |
| `generate.py` | runnable test skeletons from gaps | `generate_tests`, `module_for_path` |
| `coverage.py` | coverage.py JSON + zero-dep tracer + delta | `measure_line_coverage`, `coverage_delta` |
| `cli.py` | argument parsing, orchestration, reports | `collect_gaps`, `main` |
| `fill.py` | LLM prompt + proof-based acceptance loop | `build_prompt`, `verify_candidate`, `fill_gap`, `FireworksClient` |

## Scoring model

| score | signal | meaning |
|---|---|---|
| 5 | coverage marks lines in the changed branch unexecuted | proven untested |
| 4 | changed branch, function never referenced by any test | almost surely untested |
| 2 | changed function, no branch touched, no test reference | worth one test |
| 1 | changed branch in a tested function, branch cover unknown | checklist |

Rationale: a fresh PR with no coverage setup must still get a useful ranked
checklist (score 4/1), while real coverage data sharpens it (score 5).
`--fail-on-gap` gates CI at score >= 4 only, so checklist items never block.

## Design decisions

- **Zero dependencies, stdlib only.** `ast`, `unittest`, `sys.settrace`.
  A reviewer tool that needs a heavy install does not get run in CI.
- **Generated tests are honest skips.** We know the branch condition, not the
  expected behaviour; faking assertions would manufacture green tests that
  prove nothing. Each skip names the exact condition to arrange, which is
  also the precise prompt an LLM fill-in step needs.
- **Import-guarded generation.** If the target module is not importable in
  the environment where the generated file lands, tests skip instead of
  erroring — the skeleton is safe to commit before it is filled in.
- **Nested functions own their branches.** A branch inside a nested function
  is attributed to the nested function, never double-counted on the parent.
- **Warnings, not crashes.** Missing source files, missing test dirs, and
  unparsable sources degrade to warnings/empty results; a PR tool must never
  take down CI because one file moved.
- **Coverage path matching by suffix.** coverage.py keys may be absolute or
  repo-relative depending on where it ran; matching tolerates both.

## Known limits (skeleton scope)

- Python targets only; other languages in a diff are ignored, not misparsed.
- Test-reference detection is name-based (word-boundary search of test
  sources), not call-graph based; a same-named helper can mask a gap at
  score 1, which is why coverage data upgrades scoring to proven signals.
- The tracer measures line coverage of named files in-process; it is a
  delta-proof fallback, not a coverage.py replacement (no branch arcs).
- Class-body and module-level branches are not attributed to a function and
  produce no gap; `--git-base` uses `git diff <ref>`, so untracked new files
  are invisible until added. Paths with spaces in diff headers are not
  unquoted.
- Generated skeletons target top-level names for methods/nested functions
  (existence check); branch skips still name the full qualified function.

## Fill-in acceptance rule

Prompt = gap condition + function source + rejection feedback. A candidate
is accepted only if all hold: parses, defines a TestCase with a test
method, no skip decorators/calls, no network/process imports or
eval/exec/open, passes in a timed subprocess, zero skipped tests, and the
tracer measures execution of branch-*body* lines (the condition line runs
on every call, so it proves nothing — a vacuous small-order test must not
count as covering the big-order tier). `FireworksClient` speaks the
OpenAI-compatible chat API; key from `FIREWORKS_API_KEY` env only, model
and base overridable for a Nexus gateway. `--prompts-out` exports the same
prompts offline. The verifier is not a hostile-code sandbox: static bans
plus subprocess timeout, suitable for model output you would run in CI.

## Not yet built

- Live Nexus evidence run (account approval pending; loop is unit-tested
  with scripted clients and a mocked transport).
- JS/TS analyzer behind the same `Gap` model.

## Testing

`PYTHONPATH=src python3 -m unittest discover -s tests` — 45 tests covering
diff edge cases (rename/binary/new/deleted/no-newline), every branch kind,
scoring tiers, generation validity/dedup, coverage load/match/delta, and
CLI end-to-end including the CI gate exit code, plus fill-in prompt/
validation/verification/feedback-loop and PR-comment/SARIF rendering.
The pricing example under `examples/` is the end-to-end demo fixture.
