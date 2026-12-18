"""Coverage ingestion (coverage.py JSON) + zero-dep line measurement."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Callable


def load_coverage_json(path: str | Path) -> dict[str, dict[str, set[int]]]:
    """Parse `coverage json` output: {file: {executed, missing}}."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    out: dict[str, dict[str, set[int]]] = {}
    for fname, info in (data.get("files") or {}).items():
        out[fname] = {
            "executed": set(info.get("executed_lines") or []),
            "missing": set(info.get("missing_lines") or []),
        }
    return out


def match_coverage(
    cov: dict[str, dict[str, set[int]]], repo_path: str
) -> dict[str, set[int]] | None:
    """Coverage keys may be absolute or repo-relative; match by suffix."""
    if repo_path in cov:
        return cov[repo_path]
    suffix = "/" + repo_path
    for key, val in cov.items():
        if key.endswith(suffix) or repo_path.endswith("/" + key):
            return val
    return None


def measure_line_coverage(
    target_files: list[str | Path], run: Callable[[], None]
) -> dict[str, set[int]]:
    """Run `run()` under sys.settrace; return executed lines per target file.

    This is the no-coverage.py fallback: enough to prove a generated test
    actually moves coverage on the changed lines, which is BranchProof's claim.
    """
    targets = {str(Path(p).resolve()): str(p) for p in target_files}
    executed: dict[str, set[int]] = {str(p): set() for p in target_files}

    def tracer(frame, event, arg):
        filename = frame.f_code.co_filename
        key = targets.get(str(Path(filename).resolve())) if filename else None
        if key is None:
            return None
        if event == "line":
            executed[key].add(frame.f_lineno)
        return tracer

    prev = sys.gettrace()
    sys.settrace(tracer)
    try:
        run()
    finally:
        sys.settrace(prev)
    return executed


def coverage_delta(
    before: dict[str, set[int]], after: dict[str, set[int]]
) -> dict[str, dict[str, object]]:
    """Per-file newly-covered lines and counts, before -> after."""
    out: dict[str, dict[str, object]] = {}
    for path in sorted(set(before) | set(after)):
        b, a = before.get(path, set()), after.get(path, set())
        out[path] = {
            "before": len(b),
            "after": len(a),
            "newly_covered": sorted(a - b),
            "delta": len(a - b),
        }
    return out
