"""
On-disk sentinel datasets.

Layout: SENTINEL_DIR/data/<name>/
    episodes.parquet          one row per episode: the drawn faults
    ticks/ep_XXXX.parquet     simulator output
    messages/ep_XXXX.parquet  supervisor messages (once supervised)
    windows.parquet           cached feature table, rebuilt when any shard is newer
"""

from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd

from swarm_squad import config
from swarm_squad.scripts.sentinel.features import windows
from swarm_squad.scripts.sentinel.sim import EpisodeConfig, simulate
from swarm_squad.scripts.sentinel.supervisor import supervise

DIR = config.path_setting(
    "SENTINEL_DIR", config.HOME / "sentinel"
)  # holds data/ and results/


def root(name) -> Path:
    return DIR / "data" / name


def datasets() -> list[str]:
    return sorted(
        p.name for p in (DIR / "data").glob("*") if (p / "episodes.parquet").exists()
    )


def generate(name, n, seed=0, **cfg):
    """Simulate `n` episodes into dataset `name`, replacing what was there."""
    r = root(name)
    for old in [
        *r.glob("ticks/*.parquet"),
        *r.glob("messages/*.parquet"),
        r / "windows.parquet",
    ]:
        old.unlink(missing_ok=True)
    cfg = EpisodeConfig(**cfg)
    metas = []
    for eid, ep_seed in enumerate(np.random.SeedSequence(seed).generate_state(n)):
        meta, ticks = simulate(cfg, int(ep_seed))
        ticks.insert(0, "episode", np.int32(eid))
        _write(ticks, _shard(r, "ticks", eid))
        metas.append({"episode": eid, **meta})
    _write(pd.DataFrame(metas), r / "episodes.parquet")


def supervise_all(name, llm, workers=4, limit=None, progress=print):
    """Supervise every episode without messages yet (the first `limit` if given)."""
    r = root(name)
    episodes = pd.read_parquet(r / "episodes.parquet")["episode"].tolist()[:limit]
    todo = [e for e in episodes if not _shard(r, "messages", e).exists()]

    def one(eid):
        ticks = pd.read_parquet(_shard(r, "ticks", eid))
        _write(supervise(windows(ticks), llm), _shard(r, "messages", eid))
        return eid

    progress(f"{name}: {len(episodes) - len(todo)} done, {len(todo)} to supervise")
    with ThreadPoolExecutor(workers) as pool:
        for i, future in enumerate(
            as_completed([pool.submit(one, e) for e in todo]), 1
        ):
            progress(f"{name}: episode {future.result()} supervised ({i}/{len(todo)})")


def episodes(name):
    """The dataset's episode table plus a `supervised` flag."""
    r = root(name)
    eps = pd.read_parquet(r / "episodes.parquet")
    return eps.assign(
        supervised=[_shard(r, "messages", e).exists() for e in eps["episode"]]
    )


def episode(name, eid):
    """(meta, ticks, messages) of one episode; messages is None if unsupervised."""
    r = root(name)
    meta = (
        pd.read_parquet(r / "episodes.parquet").set_index("episode").loc[eid].to_dict()
    )
    msgs = _shard(r, "messages", eid)
    return (
        meta,
        pd.read_parquet(_shard(r, "ticks", eid)),
        pd.read_parquet(msgs) if msgs.exists() else None,
    )


def load(name):
    """(episodes, windows) of a dataset; language features where messages exist."""
    r = root(name)
    cache = r / "windows.parquet"
    newest = max(s.stat().st_mtime for s in r.glob("*/*.parquet"))
    if not cache.exists() or cache.stat().st_mtime < newest:
        messages = r / "messages"
        supervised = (
            pd.read_parquet(messages) if any(messages.glob("*.parquet")) else None
        )
        _write(windows(pd.read_parquet(r / "ticks"), supervised), cache)
    return episodes(name), pd.read_parquet(cache)


def _shard(r, kind, eid):
    return r / kind / f"ep_{eid:04d}.parquet"


def _write(df, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}")  # parquet directory readers skip dotfiles
    df.to_parquet(tmp, index=False)
    tmp.replace(path)
