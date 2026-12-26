"""Small functions shared by the tests."""

import shutil
from pathlib import Path

import duckdb

PROJECT = Path(__file__).resolve().parents[1]


def query(data_dir, sql):
    with duckdb.connect(str(data_dir / "warehouse.duckdb"), read_only=True) as connection:
        return connection.sql(sql).fetchall()


def copy_source(generated, target):
    """Copy the generated source files into a new data folder."""
    shutil.copytree(generated["first"] / "source", target / "source")
    return target
