"""LLM fill-in loop: prompt -> candidate test -> accept only on proof.

The skeleton generator names the exact branch condition each missing test
must arrange. This module turns that into a prompt for an open-weight model
(via Fireworks Nexus / Fireworks inference) and, crucially, *verifies* the
answer before accepting it:

1. the candidate must parse and contain a real ``unittest.TestCase``;
2. it must not skip, and must not import network/process machinery;
3. it must pass when run in a subprocess with a timeout;
4. it must actually execute lines inside the target branch (measured with
   the zero-dependency tracer), not merely pass vacuously.

A candidate that fails any step is rejected with a reason the caller can
feed back to the model for another attempt. Nothing here runs a model by
itself: pass any ``client(prompt) -> str`` callable. ``FireworksClient``
is provided for the real endpoint and is only constructed when an API key
is present in the environment; it is never required for offline use.
"""
from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .analyze import Gap, analyze_source

Client = Callable[[str], str]

_FORBIDDEN_IMPORTS = {
    "socket", "urllib", "requests", "http", "subprocess", "ctypes",
    "multiprocessing", "pty", "telnetlib", "ftplib", "smtplib",
    # Indirect routes to the same machinery / file writes:
    # from os import system, importlib.import_module('subprocess'),
    # pathlib.Path(...).write_text(...) all bypassed the first list.
    "os", "importlib", "pathlib", "shutil", "io", "builtins",
}
_FORBIDDEN_CALLS = {"eval", "exec", "compile", "__import__", "open",
                    "getattr", "system", "popen"}


@dataclass
class FillResult:
    gap: Gap
    accepted: bool
    code: str = ""
    attempts: int = 0
    reasons: list[str] = field(default_factory=list)
    covered_branch_lines: list[int] = field(default_factory=list)


def extract_function_source(source: str, qualname: str) -> str:
    """Source segment of the function named by qualname ('' if not found)."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return ""

    def walk(node: ast.AST, prefix: str) -> str:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                found = walk(child, prefix + child.name + ".")
                if found:
                    return found
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                qual = prefix + child.name
                if qual == qualname:
                    return ast.get_source_segment(source, child) or ""
                found = walk(child, qual + ".")
                if found:
                    return found
            else:
                found = walk(child, prefix)
                if found:
                    return found
        return ""

    return walk(tree, "")


def branch_span(source: str, gap: Gap) -> tuple[int, int]:
    """(start, end) line span of the gap's branch, for coverage proof."""
    try:
        for fn in analyze_source(source):
            if fn.qualname != gap.function:
                continue
            for b in fn.branches:
                if b.kind == gap.branch_kind and b.lineno == gap.branch_lineno:
                    return b.lineno, b.end_lineno
    except SyntaxError:
        pass
    return gap.branch_lineno, gap.branch_lineno


def branch_body_lines(source: str, gap: Gap) -> set[int]:
    """Lines that prove the branch was taken, for coverage verification.

    The condition line itself executes on *every* call, so counting it
    would let a vacuous test (small order, wrong tier) pass as covering
    the big-order branch. For statement branches only body lines count;
    for expression branches (ternary/boolop/comprehension) the whole
    span is the proof. Falls back to the span when the body is empty or
    on the condition line (``if x: return 1``).
    """
    start, end = branch_span(source, gap)
    if gap.branch_kind in ("ternary", "boolop", "comprehension"):
        return set(range(start, end + 1))
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return set(range(start, end + 1))
    body_lines: set[int] = set()
    for node in ast.walk(tree):
        body = None
        if isinstance(node, (ast.If, ast.For, ast.AsyncFor, ast.While)):
            if node.lineno == gap.branch_lineno and node.body:
                body = node.body
                if gap.branch_kind == "else" and node.orelse:
                    body = node.orelse
        elif isinstance(node, ast.ExceptHandler):
            if node.lineno == gap.branch_lineno:
                body = node.body
        elif hasattr(ast, "match_case") and isinstance(node, ast.match_case):
            if node.pattern.lineno == gap.branch_lineno:
                body = node.body
        if body:
            for stmt in body:
                body_lines.update(
                    range(stmt.lineno, (stmt.end_lineno or stmt.lineno) + 1))
    body_lines.discard(gap.branch_lineno)
    return body_lines or set(range(start, end + 1))


def build_prompt(gap: Gap, function_source: str, feedback: str = "") -> str:
    """Prompt asking the model for one filled-in test for one gap."""
    lines = [
        "Write ONE Python unittest test that covers a specific branch a "
        "pull request added but no existing test exercises.",
        "",
        f"File: {gap.path}",
        f"Function: {gap.function}",
        f"Branch: {gap.branch_kind} at line {gap.branch_lineno}, "
        f"condition: {gap.condition}",
        f"Why it is flagged: {gap.reason}",
        "",
        "Function source:",
        "```python",
        function_source or "(source unavailable)",
        "```",
        "",
        "Rules:",
        "- Reply with a single ```python code block and nothing else.",
        "- The block must define a unittest.TestCase subclass with one "
        "test method.",
        "- Arrange inputs so the named condition actually holds, call the "
        "function, and assert the real outcome. No skip decorators, no "
        "assertTrue(True), no mocking the function under test.",
        "- Import the function from its module; do not redefine it.",
        "- No network, subprocess, file writes, or sleeps.",
    ]
    if feedback:
        lines += ["", "Your previous attempt was rejected: " + feedback,
                  "Fix that and reply with the corrected test only."]
    return "\n".join(lines)


def parse_candidate(text: str) -> str:
    """Extract Python code from a model reply (fenced block or raw)."""
    fenced = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, re.DOTALL)
    if fenced:
        return max(fenced, key=len).strip() + "\n"
    return text.strip() + "\n"


def validate_candidate(code: str) -> list[str]:
    """Static checks. Returns rejection reasons ([] means statically OK)."""
    reasons: list[str] = []
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return [f"does not parse: {exc.msg} (line {exc.lineno})"]
    has_case = False
    has_test = False
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            bases = [ast.unparse(b) for b in node.bases]
            if any(b.endswith("TestCase") for b in bases):
                has_case = True
                has_test = has_test or any(
                    isinstance(item, ast.FunctionDef)
                    and item.name.startswith("test")
                    for item in node.body
                )
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names = ([a.name for a in node.names]
                     if isinstance(node, ast.Import)
                     else [node.module or ""]
                     + [a.name for a in node.names])
            for name in names:
                if name.split(".")[0] in _FORBIDDEN_IMPORTS:
                    reasons.append(f"forbidden import: {name}")
        elif isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id in _FORBIDDEN_CALLS:
                reasons.append(f"forbidden call: {func.id}")
            if isinstance(func, ast.Attribute) and func.attr in (
                    "system", "popen", "skip", "skipIf", "skipUnless",
                    "write_text", "write_bytes", "import_module"):
                reasons.append(f"forbidden call: .{func.attr}")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for dec in node.decorator_list:
                if "skip" in ast.unparse(dec):
                    reasons.append("skip decorator not allowed")
    if not has_case:
        reasons.append("no unittest.TestCase subclass defined")
    elif not has_test:
        reasons.append("TestCase has no test method")
    return reasons


_RUNNER = '''
import json, sys, unittest
from pathlib import Path
sys.path.insert(0, {src!r})
from branchproof.coverage import measure_line_coverage
target = {target!r}
test_file = Path({test_file!r})
sys.path.insert(0, str(test_file.parent))
loader = unittest.TestLoader()
suite = loader.discover(str(test_file.parent), pattern=test_file.name)
result_box = {{}}
def run():
    result_box["r"] = unittest.TextTestRunner(verbosity=0).run(suite)
executed = measure_line_coverage([target], run)
r = result_box["r"]
print(json.dumps({{"ok": r.wasSuccessful(), "run": r.testsRun,
                   "failures": len(r.failures), "errors": len(r.errors),
                   "skipped": len(r.skipped),
                   "executed": sorted(executed.get(target, []))}}))
'''


def verify_candidate(code: str, target_path: str | Path,
                     span: tuple[int, int] | set[int], timeout: int = 30,
                     extra_sys_path: list[str] | None = None,
                     ) -> tuple[bool, list[str], list[int]]:
    """Run the candidate in a subprocess; accept only on pass + coverage.

    Returns (accepted, reasons, covered_branch_lines). The candidate runs
    out-of-process with a timeout so a hanging or crashing test cannot take
    down the caller; static validation has already banned network/process
    imports, but this is a verifier, not a security sandbox for hostile
    code -- only feed it model output you would run in CI anyway.
    """
    reasons = validate_candidate(code)
    if reasons:
        return False, reasons, []
    src_dir = str(Path(__file__).resolve().parent.parent)
    with tempfile.TemporaryDirectory() as tmp:
        test_file = Path(tmp) / "test_branchproof_candidate.py"
        test_file.write_text(code, encoding="utf-8")
        runner = _RUNNER.format(src=src_dir, target=str(target_path),
                                 test_file=str(test_file))
        # Candidate code is model output: never hand it the API key
        # (or any secret-shaped env var) it could read and embed.
        env = {k: v for k, v in os.environ.items()
               if not any(t in k.upper() for t in
                          ("KEY", "TOKEN", "SECRET", "PASSWORD"))}
        paths = [p for p in (extra_sys_path or []) if p]
        if paths:
            env["PYTHONPATH"] = os.pathsep.join(
                paths + ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else []))
        try:
            proc = subprocess.run(
                [sys.executable, "-c", runner], capture_output=True,
                text=True, timeout=timeout, env=env, cwd=tmp,
            )
        except subprocess.TimeoutExpired:
            return False, [f"timed out after {timeout}s"], []
    last = proc.stdout.strip().splitlines()[-1:] or [""]
    try:
        report = json.loads(last[0])
    except (json.JSONDecodeError, IndexError):
        tail = (proc.stderr or proc.stdout).strip()[-300:]
        return False, [f"runner produced no report: {tail}"], []
    if not report["ok"] or report["run"] == 0:
        return False, [f"tests did not pass "
                       f"(run={report['run']} failures={report['failures']} "
                       f"errors={report['errors']})"], []
    if report["skipped"]:
        return False, ["test was skipped, not executed"], []
    proof = span if isinstance(span, set) else set(range(span[0], span[1] + 1))
    covered = [ln for ln in report["executed"] if ln in proof]
    if not covered:
        return False, [f"passed but never executed branch body lines "
                       f"{sorted(proof)}"], []
    return True, [], covered


def fill_gap(gap: Gap, source: str, target_path: str | Path,
             client: Client, max_attempts: int = 3,
             extra_sys_path: list[str] | None = None) -> FillResult:
    """Prompt/verify loop for one gap; feedback from each rejection."""
    fn_source = extract_function_source(source, gap.function)
    span = branch_body_lines(source, gap)
    result = FillResult(gap=gap, accepted=False)
    feedback = ""
    for attempt in range(1, max_attempts + 1):
        result.attempts = attempt
        prompt = build_prompt(gap, fn_source, feedback)
        try:
            reply = client(prompt)
        except Exception as exc:  # model/transport failure: stop, report
            result.reasons.append(f"client error: {exc!r}")
            return result
        code = parse_candidate(reply)
        ok, reasons, covered = verify_candidate(
            code, target_path, span, extra_sys_path=extra_sys_path)
        if ok:
            result.accepted = True
            result.code = code
            result.covered_branch_lines = covered
            return result
        feedback = "; ".join(reasons)
        result.reasons.append(f"attempt {attempt}: {feedback}")
    return result


class FireworksClient:
    """OpenAI-compatible chat client for Fireworks inference / Nexus.

    Constructed only when FIREWORKS_API_KEY is set. Model defaults to an
    open-weight model and can be overridden with BRANCHPROOF_MODEL; endpoint
    with BRANCHPROOF_API_BASE (e.g. a Nexus gateway). No key is ever read from
    anywhere but the environment, and none is logged.
    """

    def __init__(self, api_key: str | None = None,
                 model: str | None = None,
                 api_base: str | None = None, timeout: int = 120):
        self.api_key = api_key or os.environ.get("FIREWORKS_API_KEY", "")
        if not self.api_key:
            raise ValueError(
                "FIREWORKS_API_KEY is not set; LLM fill-in needs the "
                "Fireworks/Nexus account first (offline prompt export "
                "works without it: --prompts-out)")
        self.model = model or os.environ.get(
            "BRANCHPROOF_MODEL",
            "accounts/fireworks/models/llama-v3p3-70b-instruct")
        self.api_base = (api_base or os.environ.get(
            "BRANCHPROOF_API_BASE", "https://api.fireworks.ai/inference/v1")
        ).rstrip("/")
        self.timeout = timeout

    def __call__(self, prompt: str) -> str:
        body = json.dumps({
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.2,
            "max_tokens": 1200,
        }).encode("utf-8")
        req = urllib.request.Request(
            self.api_base + "/chat/completions", data=body,
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {self.api_key}"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"]
