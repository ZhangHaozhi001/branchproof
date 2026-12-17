"""Unified-diff parser (git diff / patch format), zero dependencies."""
from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class AddedLine:
    path: str
    lineno: int  # line number in the new file
    text: str


@dataclass
class FileDiff:
    old_path: str | None = None
    new_path: str | None = None
    added: list[AddedLine] = field(default_factory=list)
    removed_count: int = 0
    is_new: bool = False
    is_deleted: bool = False
    is_binary: bool = False

    @property
    def path(self) -> str | None:
        return self.new_path or self.old_path

    @property
    def added_linenos(self) -> set[int]:
        return {a.lineno for a in self.added}


_HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")
_GIT = re.compile(r"^diff --git a/(.*?) b/(.*)$")


def _clean(p: str) -> str | None:
    p = p.strip()
    if p == "/dev/null":
        return None
    for prefix in ("a/", "b/"):
        if p.startswith(prefix):
            return p[len(prefix):]
    return p


def parse_unified_diff(text: str) -> list[FileDiff]:
    """Parse unified diff text into per-file added lines with new-file numbers."""
    files: list[FileDiff] = []
    cur: FileDiff | None = None
    new_lineno: int | None = None

    def ensure() -> FileDiff:
        nonlocal cur
        if cur is None:
            cur = FileDiff()
            files.append(cur)
        return cur

    for raw in text.splitlines():
        line = raw.rstrip("\n")
        m = _GIT.match(line)
        if m:
            cur = FileDiff(old_path=m.group(1), new_path=m.group(2))
            files.append(cur)
            new_lineno = None
            continue
        if line.startswith("Binary files") or line.startswith("GIT binary patch"):
            ensure().is_binary = True
            continue
        if line.startswith("new file mode"):
            ensure().is_new = True
            continue
        if line.startswith("deleted file mode"):
            ensure().is_deleted = True
            continue
        if line.startswith("rename from "):
            ensure().old_path = line[len("rename from "):].strip()
            continue
        if line.startswith("rename to "):
            ensure().new_path = line[len("rename to "):].strip()
            continue
        if line.startswith("--- "):
            fd = ensure()
            fd.old_path = _clean(line[4:])
            if fd.old_path is None:
                fd.is_new = True
            continue
        if line.startswith("+++ "):
            fd = ensure()
            fd.new_path = _clean(line[4:])
            if fd.new_path is None:
                fd.is_deleted = True
            continue
        hm = _HUNK.match(line)
        if hm:
            ensure()
            new_lineno = int(hm.group(1))
            continue
        if new_lineno is None or cur is None:
            continue
        if line.startswith("\\"):  # "\ No newline at end of file"
            continue
        if line.startswith("+"):
            cur.added.append(AddedLine(cur.path or "", new_lineno, line[1:]))
            new_lineno += 1
        elif line.startswith("-"):
            cur.removed_count += 1
        else:  # context line (leading space, or empty in sloppy patches)
            new_lineno += 1
    # Drop header-only phantoms with no paths at all.
    return [f for f in files if f.path is not None]
