"""PreToolUse hook of the project subagents: keeps each one to the files its job needs.

Usage (from .claude/agents/*.md): python3 tools/agent_guard.py record-reader|match-verifier|branch-researcher
Reads the hook JSON on stdin; exit 2 + a reason on stderr blocks the call. Fails closed.
Paths are checked below the project and below output/agent-test/ (a throwaway copy for tests).
"""

import json
import os
import re
import shlex
import sys
import time
from pathlib import Path

EVIDENCE = r"research/(?:inbox|inbox/_processed|sources)/[^/]+"
VERIFICATION = "research/verification.md"
WRITE = {"record-reader": rf"{EVIDENCE}/source\.md", "match-verifier": re.escape(VERIFICATION)}
# What the match-verifier may read: the evidence, the tree, its own log. Not the search log.
VERIFIER_READ = rf"{EVIDENCE}(?:/[^/]+)?|data/family\.ged|{re.escape(VERIFICATION)}"

# branch-researcher: new page text next to its evidence, and these `ft` commands, nothing else.
PAGE_FILE = r"research/sources/S\d{4}/[^/]+"
FT = {"status", "summary", "gaps", "find", "show-person", "plan-skeleton", "privacy-check", "check-source", "match"}
FT_SUB = {"thread": {"list", "show", "new-source", "propose", "log", "request", "pending"},
          "ratelimit": {"acquire", "release", "status"}}
PERMIT_SECONDS = 180  # a query must follow its `ft ratelimit acquire` within this time
ASK_FIRST = "run `ft ratelimit acquire <service> --thread <id>` right before every query or browser action"


def relative(path: str, cwd: str, project: Path) -> str | None:
    p = (Path(cwd) / path).resolve()
    for base in (project / "output" / "agent-test", project):
        if p.is_relative_to(base):
            return p.relative_to(base).as_posix()
    return None


def check(agent: str, event: dict, project: Path) -> str | None:
    """Reason to block, or None."""
    tool, args = event.get("tool_name", ""), event.get("tool_input") or {}
    cwd = event.get("cwd") or str(project)
    if agent == "branch-researcher":
        return check_researcher(tool, args, cwd, project)
    if tool in ("Write", "Edit"):
        path = args.get("file_path", "")
        rel = relative(path, cwd, project)
        if tool != "Write" or rel is None or not re.fullmatch(WRITE[agent], rel):
            return f"{agent} may only Write {'its source.md' if agent == 'record-reader' else VERIFICATION}"
        if agent == "match-verifier":
            p = (Path(cwd) / path).resolve()
            old = p.read_text(encoding="utf-8").rstrip() if p.exists() else ""
            if not args.get("content", "").startswith(old):
                return f"{VERIFICATION} is append-only: keep the existing text exactly and add rows at the end"
        return None
    if agent == "match-verifier" and tool in ("Read", "Grep", "Glob"):
        path = args.get("file_path") if tool == "Read" else args.get("path")
        pattern = args.get("pattern", "") if tool == "Glob" else ""
        if ".." in pattern or pattern.startswith("/"):
            return "give the folder in `path` and a plain pattern"
        rel = relative(path, cwd, project) if path else None
        if rel is None or not re.fullmatch(VERIFIER_READ, rel):
            return ("match-verifier judges only the evidence and the tree: name a path under "
                    "research/inbox/<id>, research/sources/<id>, data/family.ged or " + VERIFICATION)
    return None


def check_researcher(tool: str, args: dict, cwd: str, project: Path) -> str | None:
    if tool in ("Write", "Edit"):
        path = args.get("file_path", "")
        rel, p = relative(path, cwd, project), Path(cwd) / path
        if tool != "Write" or rel is None or not re.fullmatch(PAGE_FILE, rel) or p.name == "source.md":
            return ("branch-researcher may only Write page text into a source folder it reserved (ft thread new-source); "
                    "threads, requests and logs go through `ft thread`, source.md through record-reader")
        if not p.parent.is_dir() or p.exists() or (p.parent / "source.md").exists():
            return "this source folder is not reserved, or already holds a reading: use `ft thread new-source <thread>`"
        return None
    if tool == "Bash":
        return check_command(args.get("command", ""), cwd, project)
    if tool in ("Agent", "Task"):
        return None if args.get("subagent_type") == "record-reader" else "only the record-reader subagent may be launched"
    browser = tool.startswith("mcp__Claude_Browser__")
    if browser and tool.rsplit("__", 1)[1].startswith("tabs_"):
        return None
    if browser or tool == "WebFetch" or re.fullmatch(r"mcp__genealogy__(search_online|search_book_pages|place_history)",
                                                     tool):
        state = Path(os.environ.get("FT_STATE_DIR") or Path.home() / ".config" / "family-tree") / "ratelimit.json"
        stamps = json.loads(state.read_text())["browser" if browser else "external"] if state.exists() else []
        return None if stamps and time.time() - stamps[-1] < PERMIT_SECONDS else ASK_FIRST
    return None


def check_command(command: str, cwd: str, project: Path) -> str | None:
    """One plain `ft` command from the list: no shell operators, substitutions or other programs."""
    no = "branch-researcher may only run single `ft` commands for its own thread (see its instructions)"
    if re.search(r"[`$\\\n]", command):
        return no
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    words = list(lexer)
    if any(re.fullmatch(r"[();<>|&]+", w) for w in words):
        return no
    if words[:2] == ["uv", "run"]:
        words = words[2:]
    if not words or words[0] not in ("ft", ".venv/bin/ft", str(project / ".venv/bin/ft")):
        return no
    words = words[1:]
    while len(words) > 1 and words[0] == "--root":
        if (Path(cwd) / words[1]).resolve() not in (project, project / "output" / "agent-test"):
            return no
        words = words[2:]
    cmd, sub = (words + ["", ""])[:2]
    if (cmd in FT and "--apply" not in words) or sub in FT_SUB.get(cmd, ()):
        return None
    return f"`ft {cmd} {sub}` is for the main session: {no}"


def main() -> int:
    try:
        project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).parent.parent).resolve()
        reason = check(sys.argv[1], json.load(sys.stdin), project)
    except Exception as e:  # a broken guard must not open the door
        reason = f"guard error: {e!r}"
    if reason:
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
