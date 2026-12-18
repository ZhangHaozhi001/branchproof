"""BranchProof CLI: analyze a PR diff, report gaps, generate test skeletons."""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

from . import __version__
from .analyze import Gap, find_gaps, scan_test_refs
from .coverage import load_coverage_json, match_coverage
from .diffparse import parse_unified_diff
from .fill import FireworksClient, build_prompt, extract_function_source, fill_gap
from .generate import generate_tests


def collect_gaps(diff_text: str, repo: Path, test_dirs: list[Path],
                 coverage_path: Path | None) -> tuple[list[Gap], list[str]]:
    """Return (gaps, warnings). Missing sources warn, never crash."""
    warnings: list[str] = []
    test_files: list[Path] = []
    for d in test_dirs:
        if d.is_dir():
            test_files += sorted(d.rglob("test_*.py")) + sorted(d.rglob("*_test.py"))
        elif d.is_file():
            test_files.append(d)
        else:
            warnings.append(f"test path not found: {d}")
    test_text = scan_test_refs(test_files)
    cov = load_coverage_json(coverage_path) if coverage_path else {}
    gaps: list[Gap] = []
    for fd in parse_unified_diff(diff_text):
        if not fd.path or not fd.path.endswith(".py") or fd.is_deleted:
            continue
        # A crafted diff must not read sources outside the repo
        # (../ or absolute paths): warn and skip, never follow.
        repo_root = repo.resolve()
        src_path = (repo_root / fd.path).resolve()
        if not src_path.is_relative_to(repo_root):
            warnings.append(f"changed path escapes repo, skipped: {fd.path}")
            continue
        if not src_path.is_file():
            warnings.append(f"source not found for changed file: {fd.path}")
            continue
        try:
            source = src_path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            warnings.append(f"could not read changed file {fd.path}: {exc}")
            continue
        entry = match_coverage(cov, fd.path) if cov else None
        missing = entry["missing"] if entry else None
        gaps += find_gaps(fd, source, test_text, missing, warnings)
    gaps.sort(key=lambda g: (-g.score, g.path, g.branch_lineno))
    return gaps, warnings


def render_markdown(gaps: list[Gap], warnings: list[str]) -> str:
    out = ["# BranchProof report", ""]
    if warnings:
        out += ["Warnings:"] + [f"- {w}" for w in warnings] + [""]
    if not gaps:
        out += [("No test gaps could be confirmed, but analysis was "
                 "incomplete (see warnings above)."
                 if warnings else
                 "No test gaps found in the changed Python code."), ""]
        return "\n".join(out)
    out += [f"{len(gaps)} gap(s), highest risk first:", "",
            "| score | location | branch | condition | why |",
            "|---|---|---|---|---|"]
    for g in gaps:
        cond = g.condition.replace("|", "\\|")
        out.append(f"| {g.score:.0f} | {g.path}:{g.branch_lineno} "
                   f"`{g.function}` | {g.branch_kind} | `{cond}` | {g.reason} |")
    out.append("")
    return "\n".join(out)


def render_json(gaps: list[Gap], warnings: list[str]) -> str:
    return json.dumps({
        "warnings": warnings,
        "gaps": [vars(g) for g in gaps],
    }, indent=2)


def render_pr_comment(gaps: list[Gap], warnings: list[str]) -> str:
    """Markdown sized for a PR comment: verdict first, table collapsed."""
    if not gaps:
        if warnings:
            return ("### BranchProof\n\nNo test gaps could be confirmed, "
                    "but analysis was incomplete — do not read this as "
                    "full cover:\n\n"
                    + "\n".join(f"- {w}" for w in warnings) + "\n")
        return ("### BranchProof\n\nNo test gaps found in the changed Python "
                "code. Every changed branch has a test reference or "
                "coverage evidence.\n")
    proven = sum(1 for g in gaps if g.score >= 5)
    likely = sum(1 for g in gaps if 4 <= g.score < 5)
    checklist = len(gaps) - proven - likely
    verdict = ("**Action needed:** " if proven or likely else "")
    out = [
        "### BranchProof: tests this PR may have forgotten",
        "",
        f"{verdict}{len(gaps)} changed branch(es) with weak or no test "
        f"cover — {proven} proven untested by coverage, {likely} in "
        f"functions no test references, {checklist} checklist item(s).",
        "",
        "<details><summary>Ranked gaps</summary>",
        "",
        "| score | location | branch | condition | why |",
        "|---|---|---|---|---|",
    ]
    for g in gaps:
        cond = g.condition.replace("|", "\\|")
        out.append(f"| {g.score:.0f} | {g.path}:{g.branch_lineno} "
                   f"`{g.function}` | {g.branch_kind} | `{cond}` | "
                   f"{g.reason} |")
    out += ["", "</details>", ""]
    if warnings:
        out += ["Warnings:"] + [f"- {w}" for w in warnings] + [""]
    return "\n".join(out)


def render_sarif(gaps: list[Gap], warnings: list[str]) -> str:
    """SARIF 2.1.0 so gaps land in GitHub code-scanning / IDEs."""
    results = []
    for g in gaps:
        level = "error" if g.score >= 5 else "warning" if g.score >= 4 \
            else "note"
        results.append({
            "ruleId": "branchproof/untested-changed-branch",
            "level": level,
            "message": {"text": (
                f"Changed {g.branch_kind} branch in {g.function} "
                f"({g.condition}): {g.reason} (score {g.score:.0f})")},
            "locations": [{"physicalLocation": {
                "artifactLocation": {"uri": g.path},
                "region": {"startLine": max(g.branch_lineno, 1)},
            }}],
            "properties": {"score": g.score, "function": g.function,
                           "branchKind": g.branch_kind,
                           "condition": g.condition,
                           "hasTestRef": g.has_test_ref},
        })
    sarif = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [{
            "tool": {"driver": {
                "name": "BranchProof",
                "version": __version__,
                "rules": [{
                    "id": "branchproof/untested-changed-branch",
                    "name": "UntestedChangedBranch",
                    "shortDescription": {
                        "text": "Changed branch with weak or no test cover"},
                    "fullDescription": {"text": (
                        "A branch touched by this diff has no test "
                        "reference, or coverage marks its lines "
                        "unexecuted.")},
                }],
            }},
            "results": results,
            "properties": {"warnings": warnings},
        }],
    }
    return json.dumps(sarif, indent=2)


_RENDERERS = {"md": render_markdown, "markdown": render_markdown, "json": render_json,
              "pr-comment": render_pr_comment, "sarif": render_sarif}


def _git_diff(repo: Path, base: str) -> str:
    # A base starting with '-' would be parsed as a git option
    # (e.g. --output=<file> writes a file); refs never start with '-'.
    if base.startswith("-"):
        raise SystemExit(f"invalid --git-base ref: {base!r}")
    proc = subprocess.run(
        ["git", "-C", str(repo), "diff", base, "--"],
        capture_output=True, text=True, timeout=60,
    )
    if proc.returncode != 0:
        raise SystemExit(f"git diff failed: {proc.stderr.strip()}")
    return proc.stdout


def _write(path: str, text: str) -> None:
    try:
        Path(path).write_text(text, encoding="utf-8")
    except OSError as exc:
        raise SystemExit(f"cannot write {path}: {exc.strerror or exc}") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="branchproof", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("analyze", help="analyze a diff for missing tests")
    src = a.add_mutually_exclusive_group(required=True)
    src.add_argument("--diff", help="path to a unified diff / patch file")
    src.add_argument("--git-base", help="git ref to diff against, e.g. origin/main")
    a.add_argument("--repo", default=".", help="repo root (default: .)")
    a.add_argument("--tests", action="append", default=[],
                   help="test dir/file for reference checks (repeatable)")
    a.add_argument("--coverage", help="coverage.py JSON report path")
    a.add_argument("--format", choices=sorted(_RENDERERS), default="md")
    a.add_argument("--out", help="write report here instead of stdout")
    a.add_argument("--generate", help="write generated test skeleton to this path")
    a.add_argument("--min-score", type=float, default=0.0,
                   help="only report gaps scoring at least this")
    a.add_argument("--fail-on-gap", action="store_true",
                   help="exit 1 when any gap meets --fail-on-score (CI gate)")
    a.add_argument("--fail-on-score", type=float, default=4.0,
                   help="score threshold for --fail-on-gap (default 4)")
    a.add_argument("--prompts-out",
                   help="write LLM fill-in prompts (JSON) to this path; "
                        "works offline, no model account needed")
    a.add_argument("--fill", action="store_true",
                   help="run the LLM fill-in loop (needs FIREWORKS_API_KEY); "
                        "accepted tests are written to --generate path")
    a.add_argument("--fill-attempts", type=int, default=3,
                   help="max model attempts per gap with --fill")
    args = parser.parse_args(argv)
    if args.fill_attempts < 1:
        parser.error("--fill-attempts must be at least 1")
    for name in ("min_score", "fail_on_score"):
        if not math.isfinite(getattr(args, name)):
            parser.error(f"--{name.replace('_', '-')} must be a finite number")

    repo = Path(args.repo)
    if args.git_base:
        diff_text = _git_diff(repo, args.git_base)
    else:
        try:
            diff_text = Path(args.diff).read_text(
                encoding="utf-8", errors="replace")
        except OSError as exc:
            raise SystemExit(f"cannot read diff file {args.diff}: "
                             f"{exc.strerror or exc}") from exc
    if args.tests:
        test_dirs = [Path(t) for t in args.tests]
    else:  # default only when it exists; absence is not a warning
        test_dirs = [repo / "tests"] if (repo / "tests").is_dir() else []
    try:
        gaps, warnings = collect_gaps(
            diff_text, repo, test_dirs,
            Path(args.coverage) if args.coverage else None,
        )
    except (OSError, ValueError) as exc:
        # Malformed/missing coverage JSON: clear error, no traceback, and
        # never silently continue without the coverage signal.
        raise SystemExit(f"cannot load coverage file {args.coverage}: "
                         f"{exc}") from exc
    gaps = [g for g in gaps if g.score >= args.min_score]
    report = _RENDERERS[args.format](gaps, warnings)
    if args.out:
        _write(args.out, report)
    else:
        print(report)

    def source_of(gap: Gap) -> str:
        p = repo / gap.path
        return p.read_text(encoding="utf-8", errors="replace") \
            if p.is_file() else ""

    if args.prompts_out:
        prompts = [{
            "path": g.path, "function": g.function,
            "branch_kind": g.branch_kind, "branch_lineno": g.branch_lineno,
            "condition": g.condition, "score": g.score,
            "prompt": build_prompt(
                g, extract_function_source(source_of(g), g.function)),
        } for g in gaps]
        _write(args.prompts_out, json.dumps(prompts, indent=2))
        print(f"wrote {len(prompts)} fill-in prompt(s) to "
              f"{args.prompts_out}", file=sys.stderr)

    if args.fill:
        if not args.generate:
            raise SystemExit("--fill needs --generate <path> for the "
                             "accepted tests")
        try:
            client = FireworksClient()
        except ValueError as exc:
            raise SystemExit(str(exc)) from exc
        accepted: list[str] = []
        for g in gaps:
            result = fill_gap(g, source_of(g), repo / g.path, client,
                              max_attempts=args.fill_attempts)
            status = "accepted" if result.accepted else "rejected"
            print(f"fill {g.path}:{g.branch_lineno} {g.function}: "
                  f"{status} after {result.attempts} attempt(s)"
                  + ("" if result.accepted
                     else "; " + "; ".join(result.reasons)),
                  file=sys.stderr)
            if result.accepted:
                accepted.append(result.code)
        header = ('"""Filled in by BranchProof: every test below passed and '
                  'was measured executing its target branch."""\n')
        _write(args.generate, header + "\n\n".join(accepted))
        print(f"filled {len(accepted)}/{len(gaps)} gap(s) -> "
              f"{args.generate}", file=sys.stderr)
    elif args.generate:
        _write(args.generate, generate_tests(gaps))
        print(f"generated {args.generate} ({len(gaps)} gap(s))", file=sys.stderr)
    if args.fail_on_gap and any(g.score >= args.fail_on_score for g in gaps):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
