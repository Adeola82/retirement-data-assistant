"""Check what happens on a computer that has never run the project."""

import shutil

import pytest

from retirement_data import dbt_runner


@pytest.fixture
def new_dbt_folder(tmp_path, monkeypatch):
    """A copy of the dbt folder as git holds it, without downloaded packages."""
    folder = tmp_path / "dbt"
    shutil.copytree(dbt_runner.DBT_DIR, folder, ignore=shutil.ignore_patterns("dbt_packages", "target", "logs"))
    monkeypatch.setattr(dbt_runner, "DBT_DIR", folder)
    return folder


def test_packages_are_downloaded_on_first_use(new_dbt_folder, tmp_path):
    """This needs an internet connection, as does a real first run."""
    dbt_runner.install_packages(tmp_path)
    assert (new_dbt_folder / "dbt_packages" / "dbt_utils" / "dbt_project.yml").exists()


def test_a_failed_download_explains_why(new_dbt_folder, tmp_path):
    (new_dbt_folder / "packages.yml").write_text("packages:\n  - package: dbt-labs/no_such_package\n    version: 1.0.0\n")
    (new_dbt_folder / "package-lock.yml").unlink()
    with pytest.raises(dbt_runner.DbtError, match="no_such_package"):
        dbt_runner.install_packages(tmp_path)
