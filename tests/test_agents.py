"""The project subagents: definitions, and the guard hook that limits their files."""

import importlib.util
import json
import re
import time
from pathlib import Path

import pytest

REPO = Path(__file__).parent.parent
spec = importlib.util.spec_from_file_location("agent_guard", REPO / "tools" / "agent_guard.py")
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)

OFFLINE = {"glossary", "convert_calendar", "normalize_date", "feast_date", "birth_year_from_age", "name_variants",
           "cyrillic_numerals"}


def front(name):
    return (REPO / ".claude" / "agents" / f"{name}.md").read_text(encoding="utf-8").split("\n---\n")[0]


@pytest.mark.parametrize("name, own", [("record-reader", {"Read", "Write", "Glob"}),
                                       ("match-verifier", {"Read", "Grep", "Glob", "Write"})])
def test_agents_use_opus_and_only_offline_tools(name, own):
    text = front(name)
    assert re.search(r"^model: opus$", text, re.M) and f"agent_guard.py\" {name}" in text
    tools = set(re.search(r"^tools: (.+)$", text, re.M).group(1).split(", "))
    mcp = {t.removeprefix("mcp__genealogy__") for t in tools if t.startswith("mcp__")}
    assert tools - {f"mcp__genealogy__{t}" for t in mcp} == own
    assert mcp == (OFFLINE if name == "record-reader" else set())


def skill(name):
    return (REPO / ".claude" / "skills" / name / "SKILL.md").read_text(encoding="utf-8")


def test_skills_delegate_reading_and_verification():
    reader, verifier = 'subagent_type: "record-reader"', 'subagent_type: "match-verifier"'
    for name, needed in (("family-research", (reader, "ft check-source", "ft ratelimit acquire", "family-integrate")),
                         ("family-inbox", (reader, verifier, "ft check-source")),
                         ("family-integrate", (verifier, "ft thread pending", "ft thread integrate")),
                         ("family-next", ('subagent_type: "branch-researcher"', "ft status"))):
        for n in needed:
            assert n in skill(name), (name, n)


def test_session_start_hook_prints_the_status():
    hooks = json.loads((REPO / ".claude" / "settings.json").read_text())["hooks"]["SessionStart"]
    assert hooks[0]["matcher"] == "startup|clear" and "ft status" in hooks[0]["hooks"][0]["command"]
    assert "family-next" in (REPO / "CLAUDE.md").read_text(encoding="utf-8")


def call(agent, project, tool, **args):
    return guard.check(agent, {"tool_name": tool, "tool_input": args, "cwd": str(project)}, project)


def test_record_reader_writes_only_source_md(tmp_path):
    ok = lambda p, tool="Write": call("record-reader", tmp_path, tool, file_path=p, content="x") is None  # noqa: E731
    assert ok("research/inbox/R0001/source.md") and ok(str(tmp_path / "research/sources/S0001/source.md"))
    assert ok("output/agent-test/research/inbox/a/source.md")
    for p in ("data/family.ged", "research/links.md", "research/inbox/R0001/scan.jpg",
              "research/inbox/../../data/source.md", "/tmp/research/inbox/a/source.md"):
        assert not ok(p), p
    assert not ok("research/inbox/R0001/source.md", "Edit")


def test_match_verifier_sees_only_evidence_and_tree(tmp_path):
    read = lambda p: call("match-verifier", tmp_path, "Read", file_path=p) is None  # noqa: E731
    assert read("data/family.ged") and read("research/sources/S0001/source.md") and read("research/verification.md")
    for p in ("research/log.md", "research/candidates.md", "research/REQUESTS.md", "SUMMARY.md"):
        assert not read(p), p
    assert call("match-verifier", tmp_path, "Grep", pattern="Jan")                      # no path = whole project
    assert call("match-verifier", tmp_path, "Grep", pattern="Jan", path="research")     # includes the log
    assert call("match-verifier", tmp_path, "Grep", pattern="I5", path="data/family.ged") is None
    assert call("match-verifier", tmp_path, "Glob", pattern="../../log.md", path="research/inbox/R0001")


def test_match_verifier_can_only_append_to_the_verification_log(tmp_path):
    p = tmp_path / "research" / "verification.md"
    p.parent.mkdir()
    p.write_text("# Log\n\nold row\n", encoding="utf-8")
    w = lambda text, f="research/verification.md": call("match-verifier", tmp_path, "Write", file_path=f,  # noqa: E731
                                                        content=text)
    assert w("# Log\n\nold row\nnew row\n") is None
    assert "append-only" in w("# Log\n\nnew row\n")
    assert w("x", "research/inbox/R0001/source.md")


# --- branch-researcher ---------------------------------------------------------------

def test_branch_researcher_definition():
    text = front("branch-researcher")
    assert re.search(r"^model: sonnet$", text, re.M) and 'agent_guard.py" branch-researcher' in text
    tools = re.search(r"^tools: (.+)$", text, re.M).group(1)
    for writer in ("project_save", "project_transfer", "project_log", "project_coverage", "project_policy", "Edit"):
        assert writer not in tools


@pytest.mark.parametrize("cmd, ok", [
    ('uv run ft thread log t1 --external --tool x --query "Zieliński; Żak & co" --result "a | b"', True),
    (".venv/bin/ft thread propose t1 S0009", True), ("ft ratelimit acquire browser --thread t1", True),
    ("ft --root output/agent-test match research/sources/S0002/source.md", True),
    ("ft match research/sources/S0002/source.md --apply", False), ("ft thread integrate t1", False),
    ("ft session-start x", False), ("ft add-person --given X", False), ("ft thread update t1 --status done", False),
    ("ft --root /tmp/x status", False), ("ft status; rm -rf data", False), ("ft status > data/family.ged", False),
    ("ft status && git push", False), ('ft find "$(cat /etc/passwd)"', False), ("ft status\nrm x", False),
    ("curl https://example.org", False), ("cat data/family.ged", False), ("", False)])
def test_branch_researcher_runs_only_its_ft_commands(tmp_path, cmd, ok):
    assert (call("branch-researcher", tmp_path, "Bash", command=cmd) is None) == ok


def test_branch_researcher_writes_only_new_page_text(tmp_path):
    (tmp_path / "research/sources/S0009").mkdir(parents=True)
    (tmp_path / "research/sources/S0001").mkdir()
    (tmp_path / "research/sources/S0001/source.md").touch()
    ok = lambda p: call("branch-researcher", tmp_path, "Write", file_path=p, content="x") is None  # noqa: E731
    assert ok("research/sources/S0009/page.txt")
    for p in ("research/sources/S0009/source.md", "research/sources/S0001/page.txt", "research/sources/S0099/page.txt",
              "data/family.ged", "research/log.md", "research/REQUESTS.md", "research/candidates.md",
              "research/threads/t1/thread.md"):
        assert not ok(p), p


def test_branch_researcher_needs_a_fresh_slot_for_every_query(tmp_path, monkeypatch):
    monkeypatch.setenv("FT_STATE_DIR", str(tmp_path))
    use = lambda tool: call("branch-researcher", tmp_path, tool) is None  # noqa: E731
    nav, search = "mcp__Claude_Browser__navigate", "mcp__genealogy__search_online"
    assert not use(nav) and not use(search) and not use("WebFetch") and use("mcp__genealogy__glossary")
    state = tmp_path / "ratelimit.json"
    state.write_text(json.dumps({"browser": [], "external": [time.time()]}))
    assert use(search) and use("WebFetch") and not use(nav)
    state.write_text(json.dumps({"browser": [time.time()], "external": [time.time() - 999]}))
    assert use(nav) and not use(search)
    assert call("branch-researcher", tmp_path, "Agent", subagent_type="match-verifier")
    assert call("branch-researcher", tmp_path, "Agent", subagent_type="record-reader") is None
