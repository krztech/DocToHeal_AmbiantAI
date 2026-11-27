"""Per-stage wall-clock timers, same idea as scribe_core.stage()."""
import contextlib
import time

STAGES = {}


def reset():
    STAGES.clear()


@contextlib.contextmanager
def stage(name):
    t = time.perf_counter()
    try:
        yield
    finally:
        dt = time.perf_counter() - t
        STAGES[name] = STAGES.get(name, 0.0) + dt
        print(f"[time] {name}: {dt:.1f}s", flush=True)


def add(name, seconds):
    """Add time measured inside a stage to a sub-item (shown indented in the report, not part of the total)."""
    STAGES[name] = STAGES.get(name, 0.0) + seconds


def snapshot():
    return {k: round(v, 3) for k, v in STAGES.items()}
