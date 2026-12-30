"""
SQLite store shared by simulations (writers) and the web app (readers).

Snapshot tables hold the current frame and are swapped atomically on every
write. Log tables accumulate rows until `reset()`. Columns follow the first
write, so each simulation can publish whatever fields it has.
"""

import sqlite3
from contextlib import closing, contextmanager

import pandas as pd

from swarm_squad import config

SNAPSHOTS = ("agent", "mission", "telemetry", "system")
LOGS = ("message", "event", "metric")


def begin(scenario, **info):
    """Start a run: drop what the previous scenario published and record who owns the store."""
    reset()
    write("mission", [{"scenario": scenario, **info}])


def init():
    """Create the database file and switch it to WAL so readers never block writers."""
    with _connection() as con:
        con.execute("PRAGMA journal_mode=WAL")


def write(table, rows):
    """Replace a snapshot table or append to a log table. `rows` is a DataFrame or a dict of columns."""
    df = pd.DataFrame(rows)
    if df.empty:
        return
    quoted = _ident(table)
    cols = ", ".join(_ident(c) for c in df.columns)
    marks = ", ".join("?" * len(df.columns))
    with _transaction() as con:
        if table in SNAPSHOTS:
            con.execute(f"DROP TABLE IF EXISTS {quoted}")
        con.execute(f"CREATE TABLE IF NOT EXISTS {quoted} ({cols})")
        con.executemany(
            f"INSERT INTO {quoted} ({cols}) VALUES ({marks})",
            df.astype(object).where(df.notna(), None).itertuples(index=False),
        )


def read(table):
    """The table as a DataFrame; empty if nothing has been written yet."""
    with _connection() as con:
        try:
            return pd.read_sql_query(f"SELECT * FROM {_ident(table)}", con)
        except pd.errors.DatabaseError:
            return pd.DataFrame()


def reset():
    """Drop every table, e.g. before a new episode starts publishing."""
    with _transaction() as con:
        for table in SNAPSHOTS + LOGS:
            con.execute(f"DROP TABLE IF EXISTS {_ident(table)}")


def _ident(name):
    """Quote a SQLite identifier so table and column names cannot change the statement."""
    return '"' + str(name).replace('"', '""') + '"'


def _connection():
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    return closing(sqlite3.connect(config.DB_PATH, timeout=5, isolation_level=None))


@contextmanager
def _transaction():
    with _connection() as con:
        con.execute("BEGIN IMMEDIATE")
        try:
            yield con
            con.execute("COMMIT")
        except BaseException:
            con.execute("ROLLBACK")
            raise
