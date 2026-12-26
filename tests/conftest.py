"""Shared test data. Files go to a temporary folder, never to data/."""

from concurrent.futures import ProcessPoolExecutor

import pytest

from retirement_data.generate import generate_all


@pytest.fixture(scope="session")
def generated(tmp_path_factory):
    """Generate three sets at the same time: seed 42 twice, and seed 43."""
    folders = {name: tmp_path_factory.mktemp(name) for name in ("first", "repeat", "other_seed")}
    with ProcessPoolExecutor(max_workers=3) as pool:
        jobs = [
            pool.submit(generate_all, folders["first"], 42),
            pool.submit(generate_all, folders["repeat"], 42),
            pool.submit(generate_all, folders["other_seed"], 43),
        ]
        for job in jobs:
            job.result()
    return folders


@pytest.fixture(scope="session")
def folder(generated):
    return generated["first"]
