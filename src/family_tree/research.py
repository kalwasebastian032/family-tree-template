"""research/REQUESTS.md (things only the user can fetch) and research/inbox/ processing."""

from __future__ import annotations

import json
import re
import shutil
from datetime import date
from pathlib import Path

from . import source_schema
from .match import Decision, apply_finding
from .tree import Tree

REQ_HEADER = """# Requests for the user

Sources the agent could not reach itself (login, CAPTCHA, manual scan browsing, no automated
access allowed). Put what you find in `research/inbox/<request id>/` (screenshots, scans, notes)
and run the family-inbox skill.

"""
REQ_RE = re.compile(r"^## (R\d{4}) — \[(open|done)\] (.*)$", re.M)


def requests_path(root: Path) -> Path:
    return Path(root) / "research" / "REQUESTS.md"


def inbox_dir(root: Path) -> Path:
    return Path(root) / "research" / "inbox"


def list_requests(root: Path) -> list[tuple[str, str, str]]:
    p = requests_path(root)
    if not p.exists():
        return []
    return REQ_RE.findall(p.read_text(encoding="utf-8"))


def add_request(root: Path, title: str, why: str, url: str, how: str, look_for: str,
                person: str = "") -> str:
    p = requests_path(root)
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(REQ_HEADER, encoding="utf-8")
    nums = [int(r[0][1:]) for r in list_requests(root)]
    rid = f"R{max(nums, default=0) + 1:04d}"
    target = inbox_dir(root) / rid
    entry = (f"## {rid} — [open] {title}\n\n"
             f"- **Person:** {person or '—'}\n"
             f"- **Why:** {why}\n"
             f"- **Where:** {url}\n"
             f"- **How to search:** {how}\n"
             f"- **What to look for on the scan:** {look_for}\n"
             f"- **Put the result in:** `research/inbox/{rid}/`\n"
             f"- **Added:** {date.today().isoformat()}\n\n")
    with p.open("a", encoding="utf-8") as f:
        f.write(entry)
    target.mkdir(parents=True, exist_ok=True)
    (target / ".gitkeep").touch()
    return rid


def close_request(root: Path, rid: str, note: str) -> bool:
    p = requests_path(root)
    if not p.exists():
        return False
    text = p.read_text(encoding="utf-8")
    pat = re.compile(rf"^## {rid} — \[open\] (.*)$", re.M)
    if not pat.search(text):
        return False
    text = pat.sub(lambda m: f"## {rid} — [done] {m.group(1)}", text, count=1)
    # add the outcome line right after the entry's "Added" line
    text = re.sub(rf"(## {rid} — \[done\] .*\n\n(?:- .*\n)*)",
                  lambda m: m.group(1) + f"- **Outcome ({date.today().isoformat()}):** {note}\n",
                  text, count=1)
    p.write_text(text, encoding="utf-8")
    return True


def list_inbox(root: Path) -> list[tuple[str, list[str]]]:
    d = inbox_dir(root)
    if not d.exists():
        return []
    out = []
    for item in sorted(d.iterdir()):
        if item.name.startswith(("_", ".")):
            continue
        if item.is_dir():
            files = sorted(f.name for f in item.iterdir() if not f.name.startswith("."))
            if files:
                out.append((item.name, files))
        elif item.is_file():
            out.append((item.name, [item.name]))
    return out


def load_finding(path: Path) -> dict:
    """A finding from a source.md (schema-checked; claims derived by code) or from a finding JSON."""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    if path.suffix != ".md":
        return json.loads(text)
    errors = source_schema.check_file(path)
    if errors:
        raise ValueError(f"{path} does not pass ft check-source:\n  " + "\n  ".join(errors))
    return {**source_schema.to_finding(text), "evidence": text}


def register_inbox_item(tree: Tree, root: Path, item: str, extraction: Path | None = None) -> list[Decision]:
    """Turn an inbox item into a source and apply the matching rule.

    The reading is research/inbox/<item>/source.md (written by the record-reader subagent) or, in the
    older form, extraction.json. Original files (everything else) are copied into
    research/sources/<id>/. The item is then moved to research/inbox/_processed/.
    """
    src = inbox_dir(root) / item
    if not src.exists():
        raise FileNotFoundError(f"no inbox item {src}")
    folder = src if src.is_dir() else src.parent
    readings = ("source.md", "extraction.json")
    ex_path = Path(extraction) if extraction else next(
        (folder / n for n in readings if (folder / n).exists()), None)
    if ex_path is None or not ex_path.exists():
        raise FileNotFoundError(f"{folder / 'source.md'} missing: the record-reader subagent must read the item first")
    finding = load_finding(ex_path)
    originals = [f for f in (sorted(folder.iterdir()) if src.is_dir() else [src])
                 if f.is_file() and f.name not in readings and not f.name.startswith(".")]
    decisions = apply_finding(tree, root, finding, originals)
    rid = finding.get("request_id") or (item if re.fullmatch(r"R\d{4}", item) else None)
    if rid:
        linked = [d.best.label for d in decisions if d.status == "link"]
        cand = sum(d.status == "candidate" for d in decisions)
        close_request(root, rid, f"processed inbox item {item}: linked {', '.join(linked) or 'nobody'}; "
                                 f"{cand} candidate(s)")
    done = inbox_dir(root) / "_processed"
    done.mkdir(parents=True, exist_ok=True)
    dest = done / item
    if dest.exists():
        dest = done / f"{item}-{date.today().isoformat()}"
    shutil.move(str(src), str(dest))
    return decisions
