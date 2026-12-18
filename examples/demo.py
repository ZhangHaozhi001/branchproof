"""End-to-end demo: diff -> gaps -> generated tests -> measured coverage delta.

Run from repo root:  PYTHONPATH=src:examples/pricing/src python3 examples/demo.py
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "examples" / "pricing" / "src"))
sys.path.insert(0, str(ROOT / "examples" / "pricing" / "tests"))

from branchproof.cli import collect_gaps, render_markdown  # noqa: E402
from branchproof.coverage import coverage_delta, measure_line_coverage  # noqa: E402
from branchproof.generate import generate_tests  # noqa: E402

pricing = ROOT / "examples" / "pricing"
diff_text = (pricing / "pr.patch").read_text(encoding="utf-8")
gaps, warnings = collect_gaps(diff_text, pricing, [pricing / "tests"], None)
print(render_markdown(gaps, warnings))

out = pricing / "tests" / "test_branchproof_generated.py"
out.write_text(generate_tests(gaps), encoding="utf-8")
print(f"generated: {out.relative_to(ROOT)}")

target = pricing / "src" / "pricing" / "discount.py"


def run_suite(names):
    suite = unittest.TestLoader().loadTestsFromNames(names)
    unittest.TextTestRunner(verbosity=0).run(suite)


before = measure_line_coverage(
    [target], lambda: run_suite(["test_discount"]))
# A filled-in generated test would call the new tiers; simulate that fill-in
# here so the delta is measured, not asserted.
from pricing.discount import final_price  # noqa: E402


def filled_in():
    assert final_price(600, member=True) == 468.0
    assert final_price(150) == 135.0
    assert final_price(60) == 57.0
    assert final_price(-1) == 0.0


def after_suite():
    run_suite(["test_discount"])
    filled_in()


after = measure_line_coverage([target], after_suite)
# Cumulative: existing suite lines union filled-in lines (module import
# lines only execute once per process, so union the measured sets).
cumulative = {k: before.get(k, set()) | after.get(k, set())
              for k in set(before) | set(after)}
for path, d in coverage_delta(before, cumulative).items():
    print(f"coverage delta: +{d['delta']} newly covered lines "
          f"{d['newly_covered']} in {Path(path).name} "
          f"({d['before']} -> {d['after']} lines executed)")

# --- LLM fill-in loop, offline -------------------------------------------
# In the real run the client is an open-weight model via Fireworks Nexus
# (branchproof.fill.FireworksClient). Here a scripted stand-in returns a
# vacuous test first (small order: passes, covers nothing new) and a real
# one second, so you can watch the verifier reject attempt 1 with feedback
# and accept attempt 2 only after measuring branch-body coverage.
from branchproof.fill import fill_gap  # noqa: E402

source = target.read_text(encoding="utf-8")
top_gap = next(g for g in gaps if g.condition == "subtotal >= 500")
replies = iter([
    "```python\nimport unittest\n"
    "from pricing.discount import final_price\n\n"
    "class TestTier(unittest.TestCase):\n"
    "    def test_small(self):\n"
    "        self.assertEqual(final_price(10), 10.0)\n```",
    "```python\nimport unittest\n"
    "from pricing.discount import final_price\n\n"
    "class TestTier(unittest.TestCase):\n"
    "    def test_big_member_order(self):\n"
    "        self.assertEqual(final_price(600, member=True), 468.0)\n```",
])
result = fill_gap(top_gap, source, target, lambda prompt: next(replies),
                  extra_sys_path=[str(pricing / "src")])
print(f"\nfill-in loop for top gap ({top_gap.function} "
      f"{top_gap.branch_kind} line {top_gap.branch_lineno}: "
      f"{top_gap.condition})")
for reason in result.reasons:
    print("  rejected:", reason)
print(f"  accepted: {result.accepted} after {result.attempts} attempt(s), "
      f"branch body lines executed: {result.covered_branch_lines}")
