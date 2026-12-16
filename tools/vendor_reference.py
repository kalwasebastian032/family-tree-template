"""Vendor ex-ussr-kinship-research as read-only reference material.

Usage: python tools/vendor_reference.py <clone-dir> <dest-dir>

The clone is made separately (git clone --depth 1 --branch v1.73.0 ...). This script only
copies reading material, drops everything executable or irrelevant, comments out the
self-update and FamilySearch sign-in/session passages, and prints a JSON report
(kept files, removed files, edited passages) for docs/reference/README.md.
Deterministic: the same clone gives the same output.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

KEEP_TOP = {"LICENSE", "README.md", "README.pl.md", "SKILL.md"}
KEEP_DIRS = {"references", "assets"}
DROP_SUFFIXES = {".py", ".sh", ".js", ".pem"}
DROP_FILES = {"references/familysearch-mcp.md"}  # FamilySearch connector / account-session workflow
RENAME = {"SKILL.md": "ORIGINAL-SKILL.md"}  # never discoverable as a skill

# (file, regex matching a whole passage, label). Each match is wrapped in an HTML comment.
EDITS = [
    ("SKILL.md", r"# Skill updates\n.*?(?=\n# Autonomous research)", "self-update instruction"),
    ("SKILL.md", r"- \*\*FamilySearch MCP:\*\*[^\n]*", "FamilySearch connector/session use"),
    ("references/browser-and-captcha.md", r"## 5a\. Account sign-in\n.*?(?=\n## 5b)",
     "account sign-in and FamilySearch session reuse"),
    ("references/familysearch-indexes.md", r"2\. Use a legitimate existing browser session[^\n]*",
     "FamilySearch browser-session searching"),
    ("references/familysearch-indexes.md", r"## Local search\n.*?(?=\Z)",
     "helper-script usage (scripts removed) and session-derived imports"),
    ("README.md", r"- \*\*Targeted indexed-record research\.\*\*[^\n]*", "FamilySearch browser-session research"),
    ("README.md", r"- \*\*Connected FamilySearch MCP\.\*\*[^\n]*", "FamilySearch connector"),
    ("README.pl.md", r"- \*\*Ukierunkowane badanie indeksowanych zapisów\.\*\*[^\n]*",
     "FamilySearch browser-session research"),
    ("README.pl.md", r"- \*\*Podłączony FamilySearch MCP\.\*\*[^\n]*", "FamilySearch connector"),
]


def main(src: Path, dest: Path) -> dict:
    src, dest = src.resolve(), dest.resolve()
    all_files = sorted(p.relative_to(src).as_posix() for p in src.rglob("*")
                       if p.is_file() and ".git" not in p.relative_to(src).parts)
    kept, removed = [], []
    for rel in all_files:
        top = rel.split("/", 1)[0]
        ok = (rel in KEEP_TOP or top in KEEP_DIRS) and Path(rel).suffix not in DROP_SUFFIXES \
            and rel not in DROP_FILES
        (kept if ok else removed).append(rel)
    removed.append(".git/ (directory)")
    if dest.exists():
        shutil.rmtree(dest)
    for rel in kept:
        out = dest / RENAME.get(rel, rel)
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src / rel, out)
    edits = []
    for rel, pattern, label in EDITS:
        f = dest / RENAME.get(rel, rel)
        text = f.read_text(encoding="utf-8")
        new, n = re.subn(pattern, lambda m: f"<!-- removed by family-tree vendoring ({label}):\n"
                         + m.group(0).replace("--", "- -") + "\n-->", text, count=1, flags=re.S)
        if n != 1:
            raise SystemExit(f"edit not applied: {rel}: {label}")
        f.write_text(new, encoding="utf-8")
        edits.append({"file": RENAME.get(rel, rel), "passage": label})
    return {"kept": [RENAME.get(k, k) for k in kept], "renamed": RENAME, "removed": removed, "edits": edits}


if __name__ == "__main__":
    print(json.dumps(main(Path(sys.argv[1]), Path(sys.argv[2])), ensure_ascii=False, indent=1))
