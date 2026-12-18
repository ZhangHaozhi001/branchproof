import unittest

from branchproof.diffparse import parse_unified_diff

PATCH = """diff --git a/src/app.py b/src/app.py
--- a/src/app.py
+++ b/src/app.py
@@ -1,3 +1,5 @@
 import os
-x = 1
+x = 2
+if x:
+    y = 3
 print(x)
diff --git a/README.md b/README.md
--- a/README.md
+++ b/README.md
@@ -1 +1,2 @@
 hi
+there
"""


class TestDiffParse(unittest.TestCase):
    def test_files_and_added_linenos(self):
        files = parse_unified_diff(PATCH)
        self.assertEqual([f.path for f in files], ["src/app.py", "README.md"])
        self.assertEqual(files[0].added_linenos, {2, 3, 4})
        self.assertEqual(files[0].removed_count, 1)
        self.assertEqual(files[1].added_linenos, {2})

    def test_new_and_deleted_files(self):
        patch = ("diff --git a/new.py b/new.py\nnew file mode 100644\n"
                 "--- /dev/null\n+++ b/new.py\n@@ -0,0 +1 @@\n+x = 1\n"
                 "diff --git a/old.py b/old.py\ndeleted file mode 100644\n"
                 "--- a/old.py\n+++ /dev/null\n@@ -1 +0,0 @@\n-x = 1\n")
        files = parse_unified_diff(patch)
        self.assertTrue(files[0].is_new)
        self.assertEqual(files[0].added_linenos, {1})
        self.assertTrue(files[1].is_deleted)

    def test_rename_and_binary(self):
        patch = ("diff --git a/a.py b/b.py\nrename from a.py\nrename to b.py\n"
                 "--- a/a.py\n+++ b/b.py\n@@ -1 +1,2 @@\n x = 1\n+y = 2\n"
                 "diff --git a/img.png b/img.png\n"
                 "Binary files a/img.png and b/img.png differ\n")
        files = parse_unified_diff(patch)
        self.assertEqual(files[0].path, "b.py")
        self.assertTrue(files[1].is_binary)

    def test_empty_and_garbage(self):
        self.assertEqual(parse_unified_diff(""), [])
        self.assertEqual(parse_unified_diff("not a diff\nhello\n"), [])

    def test_no_newline_marker(self):
        patch = ("diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n"
                 "@@ -1 +1 @@\n-x = 1\n\\ No newline at end of file\n"
                 "+x = 2\n\\ No newline at end of file\n")
        files = parse_unified_diff(patch)
        self.assertEqual(files[0].added_linenos, {1})


if __name__ == "__main__":
    unittest.main()
