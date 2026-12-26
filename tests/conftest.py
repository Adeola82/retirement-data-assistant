"""Shared test data. Files go to a temporary folder, never to data/."""

import csv
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

import pytest
from helpers import copy_source

from retirement_data import pipeline
from retirement_data.generate import generate_all


@pytest.fixture(scope="session")
def generated(tmp_path_factory):
    """One full set of files, made with seed 42."""
    folder = tmp_path_factory.mktemp("first")
    generate_all(folder, 42)
    return folder


@pytest.fixture(scope="session")
def generated_again(tmp_path_factory):
    """Two more sets, made at the same time: seed 42 again, and seed 43."""
    folders = {name: tmp_path_factory.mktemp(name) for name in ("repeat", "other_seed")}
    with ProcessPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(generate_all, folders["repeat"], 42), pool.submit(generate_all, folders["other_seed"], 43)]
        for job in jobs:
            job.result()
    return folders


@pytest.fixture(scope="session")
def answer_key(generated):
    """The planted bad records, as {file name: {row number: reason code}}."""
    with (generated / "planted_bad_records.csv").open(newline="", encoding="utf-8") as handle:
        key = defaultdict(dict)
        for row in csv.DictReader(handle):
            key[row["source_file"]][int(row["source_row_number"])] = row["reason_code"]
    return key


@pytest.fixture(scope="session")
def folder(generated, answer_key, tmp_path_factory):
    """The source files with the planted rows taken out, leaving good data."""
    clean = tmp_path_factory.mktemp("clean")
    for path in (generated / "source").iterdir():
        bad_rows = answer_key[path.name]
        with path.open(encoding="utf-8") as source, (clean / path.name).open("w", encoding="utf-8") as target:
            # Line 0 is the header, so line numbers match source row numbers.
            target.writelines(line for number, line in enumerate(source) if number not in bad_rows)
    return clean


@pytest.fixture(scope="session")
def built(generated, tmp_path_factory):
    """A data folder after one full run. Tests must not change it."""
    data_dir = copy_source(generated, tmp_path_factory.mktemp("built"))
    pipeline.run(data_dir, generate=False)
    return data_dir
