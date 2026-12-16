"""Pace between services, checked with real parallel processes."""

import json
import multiprocessing as mp
import time

import pytest

from family_tree import ratelimit as rl


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    p = tmp_path / "limits.toml"
    p.write_text("[limits]\nbrowser = 3\nexternal = 6\nlease_seconds = 600\n"
                 "[services.api]\ngap = 0.2\n[services.slow]\ngap = 120\n"
                 "[services.site]\ngap = 0.01\nbrowser = true\n[services.no]\nrefused = \"terms\"\n")
    monkeypatch.setattr(rl, "CONFIG", p)
    for t in ("a", "b"):
        (tmp_path / "research" / "threads" / t).mkdir(parents=True)
    return tmp_path


def _worker(cfg_path, root, service, thread, barrier, q):
    rl.CONFIG = cfg_path
    barrier.wait()
    try:
        rl.acquire(root, service, thread)
        q.put(time.time())
    except (rl.Busy, rl.Refused) as e:
        q.put(type(e).__name__)


def run(cfg, service, threads):
    ctx = mp.get_context("spawn")
    q, barrier = ctx.Queue(), ctx.Barrier(len(threads))
    ps = [ctx.Process(target=_worker, args=(rl.CONFIG, cfg, service, t, barrier, q)) for t in threads]
    for p in ps:
        p.start()
    out = [q.get(timeout=30) for _ in ps]
    for p in ps:
        p.join()
    return out


def test_parallel_processes_keep_the_gap_and_the_shared_cap(cfg):
    out = run(cfg, "api", ["a", "b"] * 4)
    times = sorted(t for t in out if isinstance(t, float))
    assert len(times) == 6 and out.count("Refused") == 2            # cap 6 for all together
    state = json.loads((rl.state_dir() / "ratelimit.json").read_text())
    slots = sorted(state["external"])
    assert all(b - a >= 0.2 - 1e-6 for a, b in zip(slots, slots[1:]))
    assert all(t >= s for t, s in zip(times, slots))                # nobody left before its slot


def test_only_one_thread_gets_the_browser(cfg):
    assert sorted(map(str, (type(x).__name__ for x in run(cfg, "browser", ["a", "b"])))) == ["float", "str"]


def test_browser_lease(cfg):
    with pytest.raises(rl.Refused, match="do not hold"):
        rl.acquire(cfg, "site", "a")
    rl.acquire(cfg, "browser", "a")
    rl.acquire(cfg, "browser", "a")                                  # again by its holder: fine
    with pytest.raises(rl.Busy):
        rl.acquire(cfg, "browser", "b")
    with pytest.raises(rl.Refused, match="do not hold"):
        rl.acquire(cfg, "site", "b")
    assert not rl.release_browser(cfg, "b")                          # cannot release another's
    rl.acquire(cfg, "site", "a")
    assert rl.release_browser(cfg, "a")
    rl.acquire(cfg, "browser", "b")


def test_expired_lease_can_be_taken(cfg, monkeypatch):
    rl.acquire(cfg, "browser", "a")
    real = time.time
    monkeypatch.setattr(rl.time, "time", lambda: real() + 601)
    rl.acquire(cfg, "browser", "b")
    with pytest.raises(rl.Refused):
        rl.acquire(cfg, "site", "a")


def test_session_limit_counts_all_threads_and_resets(cfg):
    for t in ("a", "b", "a"):
        rl.acquire(cfg, "browser", t)
        rl.acquire(cfg, "site", t)
        rl.release_browser(cfg, t)
    rl.acquire(cfg, "browser", "b")
    with pytest.raises(rl.Refused, match="limit"):
        rl.acquire(cfg, "site", "b")
    rl.start_session()
    rl.acquire(cfg, "site", "b")


def test_long_wait_is_not_booked_and_done_moves_the_gap(cfg):
    rl.acquire(cfg, "slow")
    before = json.loads((rl.state_dir() / "ratelimit.json").read_text())
    with pytest.raises(rl.Busy, match="nothing booked"):
        rl.acquire(cfg, "slow")
    assert json.loads((rl.state_dir() / "ratelimit.json").read_text()) == before
    rl.done("slow")
    assert json.loads((rl.state_dir() / "ratelimit.json").read_text())["services"]["slow"] > before["services"]["slow"]


def test_refusals_and_fail_closed(cfg, monkeypatch, tmp_path):
    for service in ("no", "unknown.example"):
        with pytest.raises(rl.Refused):
            rl.acquire(cfg, service)
    (rl.state_dir()).mkdir(exist_ok=True, parents=True)
    (rl.state_dir() / "ratelimit.json").write_text("{broken")
    with pytest.raises(rl.Refused, match="damaged"):
        rl.acquire(cfg, "api")
    (tmp_path / "file").touch()
    monkeypatch.setenv("FT_STATE_DIR", str(tmp_path / "file" / "x"))
    with pytest.raises(rl.Refused, match="cannot write"):
        rl.acquire(cfg, "api")


def test_state_holds_only_timestamps(cfg):
    rl.start_session()
    rl.acquire(cfg, "browser", "a")
    rl.acquire(cfg, "site", "a")
    def leaves(x):
        return [y for v in (x.values() if isinstance(x, dict) else x) for y in leaves(v)] \
            if isinstance(x, (dict, list)) else [x]
    assert all(isinstance(x, float) for x in leaves(json.loads((rl.state_dir() / "ratelimit.json").read_text())))


def test_shipped_configuration():
    s = rl.config()
    assert s["limits"]["browser"] == 40 and s["limits"]["external"] == 60
    assert s["services"]["geneteka"]["gap"] == 120
    assert all(v["gap"] >= 10 for v in s["services"].values() if v.get("browser"))
    assert "refused" in s["services"]["familysearch"]
