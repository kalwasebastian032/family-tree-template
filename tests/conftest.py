import re
import shutil
from pathlib import Path

import pytest

from family_tree.cli import main
from family_tree.tree import Tree

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def state_dir(tmp_path, monkeypatch):
    """The rate-limit state never touches ~/.config in tests."""
    monkeypatch.setenv("FT_STATE_DIR", str(tmp_path / "state"))


@pytest.fixture
def proj(tmp_path: Path) -> Path:
    """A project root with a copy of the sample tree in data/family.ged."""
    (tmp_path / "data").mkdir()
    shutil.copy(FIX / "sample.ged", tmp_path / "data" / "family.ged")
    return tmp_path


@pytest.fixture
def ft(proj, capsys):
    """Run the CLI against the copy; returns (exit_code, stdout)."""
    def run(*args):
        code = main(["--root", str(proj), *args])
        out = capsys.readouterr()
        return code, out.out + out.err
    return run


def verdict(ft, proj: Path, finding: Path, word: str = "accept") -> list[str]:
    """Stand-in for the match-verifier subagent: append a verdict for every LINK proposal."""
    from family_tree.match import VERDICT_HEADER
    _, out = ft("match", str(finding))
    found = re.findall(r"^proposal ([0-9a-f]{8}): (.+?) <- .*\[link\]", out, re.M)
    p = proj / "research" / "verification.md"
    p.parent.mkdir(exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(VERDICT_HEADER if p.stat().st_size == 0 else "")
        for pid, who in found:
            f.write(f"| 2026-12-12 | {pid} | {who} | {finding.name} | {word} | test verdict |\n")
    return [pid for pid, _ in found]


def load(proj: Path) -> Tree:
    return Tree.load(proj / "data" / "family.ged")
