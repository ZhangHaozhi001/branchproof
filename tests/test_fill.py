import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from branchproof.analyze import Gap  # noqa: E402
from branchproof.cli import render_pr_comment, render_sarif  # noqa: E402
from branchproof.fill import (  # noqa: E402
    FireworksClient, branch_body_lines, build_prompt,
    extract_function_source, fill_gap,
    parse_candidate, validate_candidate, verify_candidate,
)

SOURCE = '''\
def discount(subtotal, member=False):
    if subtotal >= 500:
        rate = 0.20
    elif subtotal >= 100:
        rate = 0.10
    else:
        rate = 0.0
    return round(subtotal * (1 - rate), 2)
'''

GAP = Gap(path="shop.py", function="discount", branch_kind="if",
          branch_lineno=2, condition="subtotal >= 500",
          reason="changed branch, function never referenced by tests",
          score=4.0, has_test_ref=False, changed_lines=[2, 3])

GOOD = '''\
```python
import unittest
from shop import discount

class TestDiscountTier(unittest.TestCase):
    def test_big_order(self):
        self.assertEqual(discount(600), 480.0)
```
'''

VACUOUS = '''\
import unittest
from shop import discount

class TestDiscountTier(unittest.TestCase):
    def test_small_order(self):
        self.assertEqual(discount(10), 10.0)
'''


class FillTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.target = Path(self.tmp.name) / "shop.py"
        self.target.write_text(SOURCE, encoding="utf-8")

    def fill(self, client, attempts=3):
        return fill_gap(GAP, SOURCE, self.target, client,
                        max_attempts=attempts,
                        extra_sys_path=[self.tmp.name])


class TestPromptAndParse(FillTestCase):
    def test_prompt_names_condition_and_source(self):
        prompt = build_prompt(GAP, extract_function_source(SOURCE, "discount"))
        self.assertIn("subtotal >= 500", prompt)
        self.assertIn("def discount", prompt)
        self.assertIn("No skip decorators", prompt)

    def test_prompt_carries_feedback(self):
        prompt = build_prompt(GAP, "", feedback="passed but never executed")
        self.assertIn("previous attempt was rejected", prompt)

    def test_extract_missing_function(self):
        self.assertEqual(extract_function_source(SOURCE, "nope"), "")
        self.assertEqual(extract_function_source("def broken(:", "x"), "")

    def test_parse_candidate_fenced_and_raw(self):
        self.assertIn("class TestDiscountTier", parse_candidate(GOOD))
        self.assertTrue(parse_candidate("x = 1").endswith("\n"))


class TestValidate(unittest.TestCase):
    def test_good_candidate_passes_static(self):
        self.assertEqual(validate_candidate(parse_candidate(GOOD)), [])

    def test_rejects_skip_network_and_no_case(self):
        skip = ("import unittest\nclass T(unittest.TestCase):\n"
                "    @unittest.skip('x')\n    def test_a(self): pass\n")
        self.assertTrue(any("skip" in r for r in validate_candidate(skip)))
        net = "import socket\nimport unittest\nclass T(unittest.TestCase):\n    def test_a(self): pass\n"
        self.assertTrue(any("socket" in r for r in validate_candidate(net)))
        self.assertTrue(validate_candidate("x = 1\n"))
        self.assertTrue(validate_candidate("def broken(:\n"))


class TestVerify(FillTestCase):
    def test_accepts_covering_test(self):
        ok, reasons, covered = verify_candidate(
            parse_candidate(GOOD), self.target, branch_body_lines(SOURCE, GAP),
            extra_sys_path=[self.tmp.name])
        self.assertTrue(ok, reasons)
        self.assertIn(3, covered)

    def test_rejects_vacuous_pass(self):
        ok, reasons, _ = verify_candidate(
            VACUOUS, self.target, branch_body_lines(SOURCE, GAP), extra_sys_path=[self.tmp.name])
        self.assertFalse(ok)
        self.assertIn("never executed", reasons[0])

    def test_rejects_failing_test(self):
        bad = VACUOUS.replace("discount(10), 10.0", "discount(600), 1.0")
        ok, reasons, _ = verify_candidate(
            bad, self.target, branch_body_lines(SOURCE, GAP), extra_sys_path=[self.tmp.name])
        self.assertFalse(ok)
        self.assertIn("did not pass", reasons[0])


class TestFillLoop(FillTestCase):
    def test_accepts_first_good_reply(self):
        result = self.fill(lambda prompt: GOOD)
        self.assertTrue(result.accepted)
        self.assertEqual(result.attempts, 1)

    def test_feedback_then_accept(self):
        replies = iter([VACUOUS, GOOD])
        prompts = []

        def client(prompt):
            prompts.append(prompt)
            return next(replies)

        result = self.fill(client)
        self.assertTrue(result.accepted)
        self.assertEqual(result.attempts, 2)
        self.assertIn("never executed", prompts[1])

    def test_gives_up_after_attempts(self):
        result = self.fill(lambda prompt: VACUOUS, attempts=2)
        self.assertFalse(result.accepted)
        self.assertEqual(result.attempts, 2)
        self.assertEqual(len(result.reasons), 2)

    def test_client_error_reported_not_raised(self):
        def client(prompt):
            raise RuntimeError("endpoint down")
        result = self.fill(client)
        self.assertFalse(result.accepted)
        self.assertIn("endpoint down", result.reasons[0])


class TestFireworksClient(unittest.TestCase):
    def test_no_key_no_client(self):
        with mock.patch.dict("os.environ", {}, clear=True):
            with self.assertRaises(ValueError):
                FireworksClient()

    def test_request_shape_and_reply(self):
        payload = json.dumps({"choices": [
            {"message": {"content": "```python\nx=1\n```"}}]}).encode()
        captured = {}

        class FakeResp:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self):
                return payload

        def fake_urlopen(req, timeout=None):
            captured["url"] = req.full_url
            captured["body"] = json.loads(req.data.decode())
            captured["auth"] = req.headers.get("Authorization")
            return FakeResp()

        client = FireworksClient(api_key="test-key", model="m",
                                 api_base="https://example.invalid/v1")
        with mock.patch("branchproof.fill.urllib.request.urlopen", fake_urlopen):
            self.assertIn("x=1", client("prompt"))
        self.assertTrue(captured["url"].endswith("/chat/completions"))
        self.assertEqual(captured["body"]["model"], "m")
        self.assertEqual(captured["auth"], "Bearer test-key")


class TestRenderers(unittest.TestCase):
    def test_pr_comment_counts_and_collapses(self):
        proven = Gap("a.py", "f", "if", 3, "x > 1", "coverage", 5.0, True)
        out = render_pr_comment([proven, GAP], [])
        self.assertIn("Action needed", out)
        self.assertIn("1 proven untested", out)
        self.assertIn("<details>", out)

    def test_pr_comment_clean(self):
        self.assertIn("No test gaps", render_pr_comment([], []))

    def test_sarif_shape(self):
        data = json.loads(render_sarif([GAP], ["w"]))
        self.assertEqual(data["version"], "2.1.0")
        self.assertNotIn(
            "informationUri",
            data["runs"][0]["tool"]["driver"])
        result = data["runs"][0]["results"][0]
        self.assertEqual(result["level"], "warning")
        self.assertEqual(
            result["locations"][0]["physicalLocation"]["region"]["startLine"],
            2)


if __name__ == "__main__":
    unittest.main()


class TestValidateBypasses(unittest.TestCase):
    def test_indirect_process_and_write_routes_rejected(self):
        cases = [
            "import unittest\nfrom os import system\n"
            "class T(unittest.TestCase):\n"
            "    def test_x(self): system('echo pwn')\n",
            "import unittest, importlib\n"
            "s = importlib.import_module('subprocess')\n"
            "class T(unittest.TestCase):\n"
            "    def test_x(self): s.run(['echo'])\n",
            "import unittest, pathlib\n"
            "class T(unittest.TestCase):\n"
            "    def test_x(self): pathlib.Path('/tmp/x').write_text('y')\n",
            "import unittest\n"
            "class T(unittest.TestCase):\n"
            "    def test_x(self): getattr(self, 'assertTrue')(True)\n",
        ]
        for code in cases:
            self.assertTrue(validate_candidate(code), code)
