import json
import tempfile
import unittest
from pathlib import Path

from branchproof.analyze import Gap
from branchproof.cli import collect_gaps, main, render_json, render_markdown
from branchproof.coverage import coverage_delta, load_coverage_json, match_coverage
from branchproof.generate import generate_tests, module_for_path

GAP = Gap("src/pricing/discount.py", "discount_rate", "elif", 9,
          "subtotal >= 100", "changed branch", 4.0, False, [9, 10])


class TestGenerate(unittest.TestCase):
    def test_module_for_path(self):
        self.assertEqual(module_for_path("src/pricing/discount.py"),
                         "pricing.discount")
        self.assertEqual(module_for_path("pkg/__init__.py"), "pkg")
        self.assertEqual(module_for_path("app.py"), "app")

    def test_generated_is_valid_and_runnable_shape(self):
        src = generate_tests([GAP, GAP])  # duplicate gap must dedupe
        compile(src, "gen.py", "exec")
        self.assertEqual(src.count("def test_elif_line_9"), 1)
        self.assertIn("subtotal >= 100", src)
        self.assertIn("unittest.skip", src)

    def test_generated_empty(self):
        compile(generate_tests([]), "gen.py", "exec")


class TestCoverage(unittest.TestCase):
    def test_load_and_match(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "cov.json"
            p.write_text(json.dumps({"files": {
                "/repo/src/a.py": {"executed_lines": [1, 2],
                                   "missing_lines": [3]}}}))
            cov = load_coverage_json(p)
            entry = match_coverage(cov, "src/a.py")
            self.assertEqual(entry["missing"], {3})
            self.assertIsNone(match_coverage(cov, "src/b.py"))

    def test_delta(self):
        d = coverage_delta({"a.py": {1, 2}}, {"a.py": {1, 2, 3}, "b.py": {1}})
        self.assertEqual(d["a.py"]["newly_covered"], [3])
        self.assertEqual(d["b.py"]["delta"], 1)


class TestCli(unittest.TestCase):
    def _repo(self, td):
        root = Path(td)
        (root / "shop.py").write_text(
            "def price(n):\n    if n >= 100:\n        return n * 0.9\n"
            "    return n\n")
        (root / "tests").mkdir()
        (root / "tests" / "test_shop.py").write_text(
            "def test_x():\n    assert True\n")
        patch = root / "pr.patch"
        patch.write_text(
            "diff --git a/shop.py b/shop.py\n--- a/shop.py\n+++ b/shop.py\n"
            "@@ -1,2 +1,4 @@\n def price(n):\n+    if n >= 100:\n"
            "+        return n * 0.9\n     return n\n")
        return root, patch

    def test_collect_and_render(self):
        with tempfile.TemporaryDirectory() as td:
            root, patch = self._repo(td)
            gaps, warnings = collect_gaps(
                patch.read_text(), root, [root / "tests"], None)
            self.assertEqual(warnings, [])
            self.assertEqual(len(gaps), 1)
            self.assertIn("price", render_markdown(gaps, warnings))
            self.assertEqual(len(json.loads(render_json(gaps, warnings))["gaps"]), 1)

    def test_main_generate_and_fail_gate(self):
        with tempfile.TemporaryDirectory() as td:
            root, patch = self._repo(td)
            gen = root / "test_gen.py"
            rc = main(["analyze", "--diff", str(patch), "--repo", str(root),
                       "--generate", str(gen), "--fail-on-gap",
                       "--out", str(root / "report.md")])
            self.assertEqual(rc, 1)  # untested changed branch trips the gate
            compile(gen.read_text(), "test_gen.py", "exec")
            self.assertIn("BranchProof report", (root / "report.md").read_text())

    def test_missing_source_warns_not_crashes(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            gaps, warnings = collect_gaps(
                "diff --git a/ghost.py b/ghost.py\n--- a/ghost.py\n"
                "+++ b/ghost.py\n@@ -1 +1,2 @@\n x = 1\n+y = 2\n",
                root, [root / "tests"], None)
            self.assertEqual(gaps, [])
            self.assertTrue(any("ghost.py" in w for w in warnings))


if __name__ == "__main__":
    unittest.main()


class TestRegressions(unittest.TestCase):
    def test_quoted_condition_compiles(self):
        g = Gap("app.py", "check", "if", 2, "mode == 'fast'", "r", 4.0, False, [2])
        compile(generate_tests([g]), "gen.py", "exec")

    def test_hyphenated_module_compiles(self):
        g = Gap("my-pkg/mod.py", "f", "if", 2, "x", "r", 4.0, False, [2])
        compile(generate_tests([g]), "gen.py", "exec")

    def test_unparsable_source_warns_not_silent_clean(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "bad.py").write_text(
                "def f(x):\n    if x:\n        return 1\n    return (\n")
            gaps, warnings = collect_gaps(
                "diff --git a/bad.py b/bad.py\n--- a/bad.py\n+++ b/bad.py\n"
                "@@ -1,2 +1,3 @@\n def f(x):\n+    if x:\n     return 1\n",
                root, [], None)
            self.assertEqual(gaps, [])
            self.assertTrue(any("could not parse bad.py" in w
                                for w in warnings))

    def test_missing_diff_file_clear_error(self):
        with self.assertRaises(SystemExit) as cm:
            main(["analyze", "--diff", "/nonexistent-xyz/pr.patch"])
        self.assertIn("cannot read diff file", str(cm.exception))

    def test_malformed_coverage_clear_error(self):
        with tempfile.TemporaryDirectory() as td:
            root, patch = TestCli()._repo(td)
            cov = root / "cov.json"
            cov.write_text("{not json")
            with self.assertRaises(SystemExit) as cm:
                main(["analyze", "--diff", str(patch), "--repo", str(root),
                      "--coverage", str(cov),
                      "--out", str(root / "report.md")])
            self.assertIn("cannot load coverage file", str(cm.exception))

    def test_diff_path_escaping_repo_is_skipped_with_warning(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "repo"
            root.mkdir()
            (Path(td) / "outside.py").write_text(
                "def f(x):\n    if x:\n        return 1\n")
            gaps, warnings = collect_gaps(
                "diff --git a/../outside.py b/../outside.py\n"
                "--- a/../outside.py\n+++ b/../outside.py\n"
                "@@ -0,0 +1,3 @@\n+def f(x):\n+    if x:\n+        return 1\n",
                root, [], None)
            self.assertEqual(gaps, [])
            self.assertTrue(any("escapes repo" in w for w in warnings))

    def test_git_base_option_injection_rejected(self):
        with self.assertRaises(SystemExit) as cm:
            main(["analyze", "--git-base=--output=/tmp/bp-pwn", "--repo", "."])
        self.assertIn("invalid --git-base", str(cm.exception))

    def test_unwritable_out_clear_error(self):
        with tempfile.TemporaryDirectory() as td:
            root, patch = TestCli()._repo(td)
            with self.assertRaises(SystemExit) as cm:
                main(["analyze", "--diff", str(patch), "--repo", str(root),
                      "--out", str(root / "no-dir" / "r.md")])
            self.assertIn("cannot write", str(cm.exception))

    def test_fill_attempts_and_nan_score_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root, patch = TestCli()._repo(td)
            for extra in (["--fill-attempts", "0"], ["--min-score", "nan"]):
                with self.assertRaises(SystemExit) as cm:
                    main(["analyze", "--diff", str(patch),
                          "--repo", str(root)] + extra)
                self.assertEqual(cm.exception.code, 2)
