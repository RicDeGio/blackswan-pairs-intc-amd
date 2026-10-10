"""Append-only experiment registry backed by SQLite.

Every configuration that gets evaluated is written here, automatically, at the
moment it runs. The point is that the trial count reported in the writeup is a
query against this file rather than a number recalled at the end of the day.

The database is deliberately a plain serverless SQLite file so it can be opened
and inspected by a reviewer with no setup::

    sqlite3 outputs/experiments.sqlite "select * from trials"

Notes
-----
Two tables, both append-only by convention (nothing in this module issues
``UPDATE`` or ``DELETE``):

``trials``
    One row per parameter configuration evaluated, on whichever sample it was
    evaluated. Writing a row is a side effect of running a backtest, not an
    opt-in call the caller can forget.
``events``
    One row per irreversible decision in the research workflow, currently the
    out-of-sample unlock. Used to evidence *when* the OOS period was first
    touched relative to when the in-sample configuration was frozen.
"""
from __future__ import annotations

import logging
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .config import OUTPUT_DIR

logger = logging.getLogger(__name__)

DB_PATH: Path = OUTPUT_DIR / "experiments.sqlite"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS trials (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_utc      TEXT    NOT NULL,
    phase       TEXT    NOT NULL,
    sample      TEXT    NOT NULL,
    entry_z     REAL,
    exit_z      REAL,
    window      INTEGER,
    cost_bps    REAL,
    sharpe_net  REAL,
    sharpe_gross REAL,
    total_return REAL,
    max_dd      REAL,
    n_trades    INTEGER,
    note        TEXT
);

CREATE TABLE IF NOT EXISTS events (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_utc   TEXT NOT NULL,
    kind     TEXT NOT NULL,
    detail   TEXT
);
"""


def _connect() -> sqlite3.Connection:
    """Open the registry, creating the file and schema on first use.

    Returns
    -------
    sqlite3.Connection
        Connection with the schema guaranteed to exist.
    """
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.executescript(_SCHEMA)
    return conn


def _utc_now() -> str:
    """Return the current UTC timestamp as an ISO-8601 string, to the second."""
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def log_trial(
    phase: str,
    sample: str,
    params: dict[str, Any],
    metrics: dict[str, Any],
    note: str = "",
) -> int:
    """Record one evaluated configuration.

    Parameters
    ----------
    phase
        Which phase of the brief this run belongs to, e.g. ``"2"`` or ``"5"``.
    sample
        Which slice it was evaluated on: ``"IS"``, ``"OOS"``, ``"full"``, or a
        bootstrap path identifier such as ``"boot_0007"``.
    params
        Configuration. Recognised keys ``entry_z``, ``exit_z``, ``window`` and
        ``cost_bps`` land in their own columns; anything else is appended to
        ``note`` so it is never silently dropped.
    metrics
        Results. Recognised keys ``sharpe_net``, ``sharpe_gross``,
        ``total_return``, ``max_dd``, ``n_trades``.
    note
        Free-text context, e.g. why this run happened.

    Returns
    -------
    int
        Row id of the inserted trial.

    Notes
    -----
    Unrecognised ``params`` keys are folded into the note rather than rejected,
    because a trial that fails to log is worse than a trial logged untidily:
    the count is what matters.
    """
    known = {"entry_z", "exit_z", "window", "cost_bps"}
    extra = {k: v for k, v in params.items() if k not in known}
    full_note = note if not extra else f"{note} | extra={extra}".strip(" |")

    with _connect() as conn:
        cur = conn.execute(
            "INSERT INTO trials (ts_utc, phase, sample, entry_z, exit_z, window,"
            " cost_bps, sharpe_net, sharpe_gross, total_return, max_dd, n_trades, note)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                _utc_now(),
                str(phase),
                str(sample),
                params.get("entry_z"),
                params.get("exit_z"),
                params.get("window"),
                params.get("cost_bps"),
                metrics.get("sharpe_net"),
                metrics.get("sharpe_gross"),
                metrics.get("total_return"),
                metrics.get("max_dd"),
                metrics.get("n_trades"),
                full_note,
            ),
        )
    # lastrowid is Optional on the DB-API; a successful INSERT always sets it,
    # but asserting that is cheaper than a crash in a logging path.
    assert cur.lastrowid is not None, "INSERT into trials returned no row id"
    return int(cur.lastrowid)


def log_event(kind: str, detail: str = "") -> int:
    """Record an irreversible workflow decision.

    Parameters
    ----------
    kind
        Short machine-readable tag, e.g. ``"oos_unlock"`` or ``"is_freeze"``.
    detail
        Human-readable context, e.g. the frozen configuration.

    Returns
    -------
    int
        Row id of the inserted event.
    """
    with _connect() as conn:
        cur = conn.execute(
            "INSERT INTO events (ts_utc, kind, detail) VALUES (?,?,?)",
            (_utc_now(), str(kind), str(detail)),
        )
    logger.info("event logged: %s | %s", kind, detail)
    assert cur.lastrowid is not None, "INSERT into events returned no row id"
    return int(cur.lastrowid)


def trial_count(phase: str | None = None, sample: str | None = None) -> int:
    """Count logged trials, optionally filtered.

    Parameters
    ----------
    phase
        Restrict to one phase. ``None`` counts every phase.
    sample
        Restrict to one sample slice. ``None`` counts every slice.

    Returns
    -------
    int
        Number of matching rows in ``trials``.

    Notes
    -----
    This is the number that feeds ``deflated_sharpe(r, n_trials=...)``. Reading
    it from the database rather than hardcoding it is the whole point: it cannot
    drift away from what actually ran.
    """
    sql = "SELECT COUNT(*) FROM trials WHERE 1=1"
    args: list[str] = []
    if phase is not None:
        sql += " AND phase = ?"
        args.append(str(phase))
    if sample is not None:
        sql += " AND sample = ?"
        args.append(str(sample))
    with _connect() as conn:
        (n,) = conn.execute(sql, args).fetchone()
    return int(n)


def events(kind: str | None = None) -> list[tuple[int, str, str, str]]:
    """Return logged events, oldest first.

    Parameters
    ----------
    kind
        Restrict to one event kind. ``None`` returns all.

    Returns
    -------
    list of tuple
        Rows of ``(id, ts_utc, kind, detail)``.
    """
    sql = "SELECT id, ts_utc, kind, detail FROM events"
    args: list[str] = []
    if kind is not None:
        sql += " WHERE kind = ?"
        args.append(str(kind))
    sql += " ORDER BY id"
    with _connect() as conn:
        return list(conn.execute(sql, args).fetchall())
