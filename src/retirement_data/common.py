"""Settings and small helpers shared by the generators."""

import csv
from datetime import date, timedelta
from pathlib import Path

import numpy as np

SEED = 42
START = date(2023, 1, 1)
END = date(2025, 12, 31)
PROJECT_ROOT = Path(__file__).resolve().parents[2]
SOURCE_DIR = PROJECT_ROOT / "data" / "source"


def make_rng(seed, stream):
    """Return a separate random stream per subject.

    Separate streams mean a change to one file's logic cannot alter another's.
    """
    return np.random.default_rng([seed, stream])


def pick(rng, options):
    return options[int(rng.integers(len(options)))]


def random_date(rng, first, last):
    """Return a random date between first and last, both included."""
    return first + timedelta(days=int(rng.integers((last - first).days + 1)))


def money(cents):
    """Write whole cents as dollars: 123456 becomes 1234.56."""
    sign = "-" if cents < 0 else ""
    return f"{sign}{abs(cents) // 100}.{abs(cents) % 100:02d}"


def write_csv(path, columns, rows):
    """Write rows, given as tuples in column order."""
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(columns)
        writer.writerows(rows)
