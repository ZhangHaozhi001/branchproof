"""AST branch analysis + gap detection for changed Python code."""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path

from .diffparse import FileDiff


@dataclass
class Branch:
    kind: str  # if / elif / else / for / while / except / ternary / boolop / match
    lineno: int
    end_lineno: int
    condition: str
    function: str  # qualified name, "" for module level


@dataclass
class FunctionInfo:
    name: str
    qualname: str
    lineno: int
    end_lineno: int
    args: list[str] = field(default_factory=list)
    branches: list[Branch] = field(default_factory=list)
    is_async: bool = False


@dataclass
class Gap:
    path: str
    function: str
    branch_kind: str
    branch_lineno: int
    condition: str
    reason: str
    score: float
    has_test_ref: bool
    changed_lines: list[int] = field(default_factory=list)


def _segment(source_lines: list[str], node: ast.AST) -> str:
    try:
        seg = ast.get_source_segment("\n".join(source_lines), node)
    except Exception:
        seg = None
    if seg:
        return " ".join(seg.split())[:120]
    ln = getattr(node, "lineno", 0)
    return source_lines[ln - 1].strip()[:120] if 0 < ln <= len(source_lines) else ""


def analyze_source(source: str) -> list[FunctionInfo]:
    """Return every function (incl. methods/nested) with its branch nodes."""
    tree = ast.parse(source)
    lines = source.splitlines()
    functions: list[FunctionInfo] = []

    def branches_in(node: ast.AST, qual: str) -> list[Branch]:
        out: list[Branch] = []

        def visit(n: ast.AST, in_elif: bool = False) -> None:
            # Nested function/class bodies belong to themselves, not the parent.
            if n is not node and isinstance(
                n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
            ):
                return
            if isinstance(n, ast.If):
                kind = "elif" if in_elif else "if"
                # Span = own body only, so touching the else body does not
                # also flag the if (the else gets its own branch entry).
                body_end = n.body[-1].end_lineno if n.body else n.lineno
                out.append(Branch(kind, n.lineno, body_end or n.lineno,
                                  _segment(lines, n.test), qual))
                for child in n.body:
                    visit(child)
                if len(n.orelse) == 1 and isinstance(n.orelse[0], ast.If):
                    visit(n.orelse[0], in_elif=True)
                elif n.orelse:
                    first = n.orelse[0]
                    out.append(Branch("else", first.lineno,
                                      n.end_lineno or first.lineno,
                                      "else of: " + _segment(lines, n.test), qual))
                    for child in n.orelse:
                        visit(child)
                return
            if isinstance(n, (ast.For, ast.AsyncFor)):
                body_end = n.body[-1].end_lineno if n.body else n.lineno
                out.append(Branch("for", n.lineno, body_end or n.lineno,
                                  _segment(lines, n.iter), qual))
            elif isinstance(n, ast.While):
                body_end = n.body[-1].end_lineno if n.body else n.lineno
                out.append(Branch("while", n.lineno, body_end or n.lineno,
                                  _segment(lines, n.test), qual))
            elif isinstance(n, (ast.ListComp, ast.SetComp, ast.DictComp,
                                ast.GeneratorExp)):
                for gen in n.generators:
                    for cond in gen.ifs:
                        out.append(Branch("comprehension", cond.lineno,
                                          cond.end_lineno or cond.lineno,
                                          _segment(lines, cond), qual))
            elif isinstance(n, ast.ExceptHandler):
                cond = _segment(lines, n.type) if n.type else "bare except"
                out.append(Branch("except", n.lineno, n.end_lineno or n.lineno,
                                  cond, qual))
            elif isinstance(n, ast.IfExp):
                out.append(Branch("ternary", n.lineno, n.end_lineno or n.lineno,
                                  _segment(lines, n.test), qual))
            elif isinstance(n, ast.BoolOp):
                op = "and" if isinstance(n.op, ast.And) else "or"
                out.append(Branch("boolop", n.lineno, n.end_lineno or n.lineno,
                                  f"{op}: " + _segment(lines, n), qual))
            elif hasattr(ast, "match_case") and isinstance(n, ast.match_case):
                # match_case itself has no lineno; its pattern/body do.
                start = n.pattern.lineno
                end = n.body[-1].end_lineno if n.body else start
                out.append(Branch("match", start, end or start,
                                  _segment(lines, n.pattern), qual))
            for child in ast.iter_child_nodes(n):
                visit(child)

        visit(node)
        return out

    def walk(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                walk(child, prefix + child.name + ".")
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                qual = prefix + child.name
                args = [a.arg for a in child.args.posonlyargs + child.args.args]
                if child.args.vararg:
                    args.append("*" + child.args.vararg.arg)
                args += [a.arg for a in child.args.kwonlyargs]
                if child.args.kwarg:
                    args.append("**" + child.args.kwarg.arg)
                start = min([child.lineno]
                            + [d.lineno for d in child.decorator_list])
                functions.append(FunctionInfo(
                    name=child.name, qualname=qual, lineno=start,
                    end_lineno=child.end_lineno or child.lineno, args=args,
                    branches=branches_in(child, qual),
                    is_async=isinstance(child, ast.AsyncFunctionDef),
                ))
                walk(child, qual + ".")
            else:
                walk(child, prefix)

    walk(tree, "")
    return functions


def scan_test_refs(test_paths: list[Path]) -> str:
    """Concatenated text of existing tests, for reference checks."""
    chunks = []
    for p in test_paths:
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        # Generated skeletons are skips, not coverage: counting them as test
        # references would mask the very gaps they were generated for.
        if "Generated by BranchProof" in text:
            continue
        chunks.append(text)
    return "\n".join(chunks)


def has_test_ref(test_text: str, func_name: str) -> bool:
    return re.search(r"\b" + re.escape(func_name) + r"\b", test_text) is not None


def find_gaps(
    file_diff: FileDiff,
    source: str,
    test_text: str = "",
    missing_lines: set[int] | None = None,
    warnings: list[str] | None = None,
) -> list[Gap]:
    """Gaps = changed branches (or changed functions) with weak/no test cover.

    A branch is a gap when the diff touches it AND at least one signal says it
    is untested: no test references the function, or coverage marks lines in
    the branch missing. With no signals at all, changed branches are still
    reported at low score so a fresh PR gets a checklist, not silence.
    """
    if file_diff.is_deleted or file_diff.is_binary or not file_diff.added:
        return []
    path = file_diff.path or ""
    if not path.endswith(".py"):
        return []
    try:
        functions = analyze_source(source)
    except SyntaxError as exc:
        # Unparsable changed file: gaps are unknown, never silently absent
        # (a clean "no gaps" here would wave the CI gate through).
        if warnings is not None:
            warnings.append(
                f"could not parse {path}: {exc.msg} (line {exc.lineno}); "
                "gaps in this file are unknown, not absent")
        return []
    added = file_diff.added_linenos
    gaps: list[Gap] = []
    for fn in functions:
        fn_changed = sorted(ln for ln in added if fn.lineno <= ln <= fn.end_lineno)
        if not fn_changed:
            continue
        ref = has_test_ref(test_text, fn.name) if test_text else False
        touched = [
            b for b in fn.branches
            if any(b.lineno <= ln <= b.end_lineno for ln in fn_changed)
        ]
        if not touched:
            # Changed function with no branch touched: still worth a test if
            # nothing references it.
            if not ref:
                gaps.append(Gap(path, fn.qualname, "function", fn.lineno,
                                f"def {fn.name}({', '.join(fn.args)})",
                                "changed function has no test reference",
                                2.0, ref, fn_changed))
            continue
        for b in touched:
            branch_missing = (
                sorted(ln for ln in (missing_lines or set())
                       if b.lineno <= ln <= b.end_lineno)
            )
            if branch_missing:
                reason = f"coverage marks lines {branch_missing} unexecuted"
                score = 5.0
            elif not ref:
                reason = "changed branch, function never referenced by tests"
                score = 4.0
            else:
                reason = "changed branch; function is tested but branch cover unknown"
                score = 1.0
            gaps.append(Gap(path, fn.qualname, b.kind, b.lineno, b.condition,
                            reason, score, ref, fn_changed))
    gaps.sort(key=lambda g: (-g.score, g.path, g.branch_lineno))
    return gaps
