"""Shared pace for every external query and browser action, safe across parallel processes.

`acquire` books the next free slot of a service under a file lock, then waits for it outside the
lock, so N processes asking at once get N slots at least `gap` seconds apart. The browser is
also exclusive: one holder at a time (a lease that expires when its holder disappears).

State: ~/.config/family-tree/ratelimit.json (env FT_STATE_DIR). It holds timestamps only. The
holder of the browser lease is recognised by the time the lease began, kept in its thread folder.
Anything unreadable or unwritable means refusal: no state, no query.
"""

from __future__ import annotations

import fcntl
import json
import os
import time
import tomllib
from contextlib import contextmanager
from pathlib import Path

CONFIG = Path(__file__).with_name("ratelimit.toml")
MAX_WAIT = 100  # seconds; below the 120 s default timeout of Claude Code's Bash tool


class Refused(ValueError):
    """Not now and not later in this session."""


class Busy(ValueError):
    """Try again later, or do something else meanwhile."""


def config() -> dict:
    return tomllib.loads(CONFIG.read_text(encoding="utf-8"))


def state_dir() -> Path:
    return Path(os.environ.get("FT_STATE_DIR") or Path.home() / ".config" / "family-tree")


@contextmanager
def _state():
    """The state under an exclusive lock; written back only if the block succeeds."""
    d = state_dir()
    try:
        d.mkdir(parents=True, exist_ok=True)
        lock = (d / "ratelimit.lock").open("a")
    except OSError as e:
        raise Refused(f"cannot write the rate-limit state in {d} ({e.strerror}): no external query without it. In a "
                      "sandboxed shell allow writes to this folder (README, Sessions and threads)") from e
    with lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        p = d / "ratelimit.json"
        try:
            state = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        except ValueError as e:
            raise Refused(f"{p} is damaged ({e}); look at it, then delete it") from e
        for key, empty in (("services", dict), ("browser", list), ("external", list)):
            state.setdefault(key, empty())
        yield state
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, indent=1) + "\n", encoding="utf-8")
        os.replace(tmp, p)


def lease_file(root: Path, thread: str = "") -> Path:
    base = Path(root) / "research"
    return (base / "threads" / thread if thread else base) / ".browser-lease"


def _token(f: Path) -> float | None:
    return float(f.read_text()) if f.exists() else None


def acquire(root: Path, service: str, thread: str = "", max_wait: float = MAX_WAIT) -> str:
    if service == "browser":
        return _acquire_browser(root, thread)
    cfg = config()
    svc = cfg["services"].get(service)
    if svc is None:
        raise Refused(f"unknown service {service!r}; known: browser, {', '.join(cfg['services'])}. A new one needs its "
                      "terms read first (DECISIONS.md #36)")
    if svc.get("refused"):
        raise Refused(f"{service}: {svc['refused']}")
    kind = "browser" if svc.get("browser") else "external"
    cap = cfg["limits"][kind]
    with _state() as st:
        now = time.time()
        if len(st[kind]) >= cap:
            raise Refused(f"{kind} limit of this session reached ({cap}, all threads together): stop and file requests")
        if kind == "browser" and _token(lease_file(root, thread)) != st.get("lease", {}).get("since", 0):
            raise Refused("you do not hold the browser: run `ft ratelimit acquire browser` first")
        slot = max(now, st["services"].get(service, 0) + svc["gap"])
        if slot - now > max_wait:
            raise Busy(f"{service} is free in {slot - now:.0f} s; nothing booked. Do other work, then ask again")
        st["services"][service] = slot
        st[kind].append(slot)
        used = len(st[kind])
        if kind == "browser":
            st["lease"]["until"] = slot + cfg["limits"]["lease_seconds"]
    time.sleep(max(0.0, slot - time.time()))
    return f"ok {service}; {kind} {used}/{cap} this session"


def _acquire_browser(root: Path, thread: str) -> str:
    f = lease_file(root, thread)
    if not f.parent.is_dir():
        raise Refused(f"no thread folder {f.parent}")
    seconds = config()["limits"]["lease_seconds"]
    with _state() as st:
        now, lease = time.time(), st.get("lease") or {}
        mine = lease and _token(f) == lease["since"]
        if lease and not mine and lease["until"] > now:
            raise Busy(f"the browser is in use by another thread (lease ends in at most {lease['until'] - now:.0f} s); "
                       "use API/fetch or offline work meanwhile")
        since = lease["since"] if mine else now
        st["lease"] = {"since": since, "until": now + seconds}
        f.write_text(repr(since))
    return f"ok browser; yours until released or {seconds} s without an action"


def release_browser(root: Path, thread: str = "") -> bool:
    f = lease_file(root, thread)
    with _state() as st:
        mine = _token(f) is not None and _token(f) == st.get("lease", {}).get("since")
        if mine:
            del st["lease"]
    f.unlink(missing_ok=True)
    return mine


def done(service: str) -> None:
    """The action has finished: the next gap counts from now, not from when it was allowed."""
    if service not in config()["services"]:
        raise Refused(f"unknown service {service!r}")
    with _state() as st:
        st["services"][service] = max(time.time(), st["services"].get(service, 0))


def start_session() -> None:
    """Reset the session counters (gaps and a running browser lease stay)."""
    with _state() as st:
        st["session"], st["browser"], st["external"] = time.time(), [], []


def describe() -> str:
    cfg = config()
    with _state() as st:
        now = time.time()
        lease = st.get("lease") or {}
        waits = [f"{s} {t + cfg['services'][s]['gap'] - now:.0f} s" for s, t in st["services"].items()
                 if s in cfg["services"] and t + cfg["services"][s]["gap"] > now]
        return (f"browser actions {len(st['browser'])}/{cfg['limits']['browser']}, external queries "
                f"{len(st['external'])}/{cfg['limits']['external']} this session; browser "
                f"{'in use' if lease.get('until', 0) > now else 'free'}; wait: {', '.join(waits) or 'none'}")
