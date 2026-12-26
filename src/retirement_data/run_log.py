"""Record every pipeline run in the ops schema of the warehouse.

A row is written when a run or step starts and updated when it ends. A run
that is killed therefore stays RUNNING with no end time, instead of leaving
no trace.

Each write opens and closes its own connection, so the log never blocks other
programs, such as dbt, from using the database file.
"""

import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from types import SimpleNamespace

import duckdb

CREATE_TABLES = """
    create schema if not exists ops;
    create table if not exists ops.pipeline_run (
        run_id varchar primary key,
        started_at timestamp not null,
        ended_at timestamp,
        status varchar not null check (status in ('RUNNING', 'SUCCESS', 'FAILED')),
        random_seed integer,
        source_row_count bigint,
        gold_row_count bigint,
        quarantined_row_count bigint,
        error_message varchar
    );
    create table if not exists ops.pipeline_step (
        run_id varchar not null,
        step_name varchar not null,
        layer varchar not null check (layer in ('source', 'bronze', 'silver', 'quarantine', 'gold', 'test')),
        started_at timestamp not null,
        ended_at timestamp,
        status varchar not null check (status in ('RUNNING', 'SUCCESS', 'FAILED')),
        row_count bigint,
        error_message varchar,
        primary key (run_id, step_name)
    );
"""


def utc_now():
    return datetime.now(UTC).replace(tzinfo=None)


def describe(error):
    return f"{type(error).__name__}: {error}"[:2_000]


class RunLog:
    """The log for one run. Create it with start_run."""

    def __init__(self, warehouse_path, run_id):
        self.warehouse_path = str(warehouse_path)
        self.run_id = run_id

    def write(self, sql, values=()):
        with duckdb.connect(self.warehouse_path) as connection:
            connection.execute(sql, values)

    def finish(self, status, error=None, **row_counts):
        self.write(
            """
            update ops.pipeline_run
            set ended_at = ?, status = ?, error_message = ?,
                source_row_count = ?, gold_row_count = ?, quarantined_row_count = ?
            where run_id = ?
            """,
            [
                utc_now(), status, describe(error) if error else None,
                row_counts.get("source"), row_counts.get("gold"), row_counts.get("quarantined"), self.run_id,
            ],
        )

    @contextmanager
    def step(self, step_name, layer):
        """Log one step. Set row_count on the yielded object when it is known."""
        self.write(
            "insert into ops.pipeline_step (run_id, step_name, layer, started_at, status) values (?, ?, ?, ?, 'RUNNING')",
            [self.run_id, step_name, layer, utc_now()],
        )
        result = SimpleNamespace(row_count=None)
        try:
            yield result
        except BaseException as error:
            self._finish_step(step_name, "FAILED", None, describe(error))
            raise
        self._finish_step(step_name, "SUCCESS", result.row_count, None)

    def add_finished_step(self, step_name, layer, started_at, ended_at, row_count=None, error_message=None):
        """Log a step that another program, such as dbt, has already run."""
        self.write(
            "insert into ops.pipeline_step values (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                self.run_id, step_name, layer, started_at, ended_at,
                "FAILED" if error_message else "SUCCESS", row_count, error_message,
            ],
        )

    def _finish_step(self, step_name, status, row_count, error_message):
        self.write(
            """
            update ops.pipeline_step set ended_at = ?, status = ?, row_count = ?, error_message = ?
            where run_id = ? and step_name = ?
            """,
            [utc_now(), status, row_count, error_message, self.run_id, step_name],
        )


def start_run(warehouse_path, seed):
    """Create the log tables if needed and record that a run has started."""
    started_at = utc_now()
    log = RunLog(warehouse_path, f"{started_at:%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:6]}")
    log.write(CREATE_TABLES)
    log.write(
        "insert into ops.pipeline_run (run_id, started_at, status, random_seed) values (?, ?, 'RUNNING', ?)",
        [log.run_id, started_at, seed],
    )
    return log
