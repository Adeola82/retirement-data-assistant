"""Checks on the generated funds, plans and participants."""

import csv
from collections import defaultdict
from datetime import date

import pytest


def read(path):
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def group(rows, key):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row[key]].append(row)
    return grouped


@pytest.fixture(scope="module")
def plans(folder):
    return group(read(folder / "plan_history.csv"), "plan_id")


@pytest.fixture(scope="module")
def people(folder):
    return group(read(folder / "participant_history.csv"), "participant_id")


def changed(before, after, column):
    return before[column] != after[column]


def pairs(history):
    """Yield each version with the one that follows it."""
    for versions in history.values():
        yield from zip(versions, versions[1:])


def test_exact_counts(folder, plans, people):
    funds = read(folder / "funds.csv")
    assert len({fund["fund_id"] for fund in funds}) == len(funds) == 15
    assert len(plans) == 20
    assert len(people) == 5_000


def test_same_seed_gives_identical_files(generated, generated_again):
    def contents(folder):
        return {path.relative_to(folder): path.read_bytes() for path in folder.rglob("*.csv")}

    first, repeat = contents(generated), contents(generated_again["repeat"])
    assert len(first) == 8
    assert first.keys() == repeat.keys()
    for name in first:
        assert first[name] == repeat[name], name


def test_different_seed_gives_different_data(generated, generated_again):
    for name in ("participant_history.csv", "contributions.csv"):
        first, other = generated / "source" / name, generated_again["other_seed"] / "source" / name
        assert first.read_bytes() != other.read_bytes()


def test_versions_are_in_date_order_without_repeats(plans, people):
    for history in (plans, people):
        for before, after in pairs(history):
            assert before["effective_date"] < after["effective_date"]


def test_every_new_version_changes_something(plans, people):
    for history in (plans, people):
        for before, after in pairs(history):
            assert {**before, "effective_date": ""} != {**after, "effective_date": ""}


def test_history_starts_on_the_first_day_of_the_data_or_the_hire_date(plans, people):
    assert all(versions[0]["effective_date"] == "2023-01-01" for versions in plans.values())
    for versions in people.values():
        assert versions[0]["effective_date"] == max(versions[0]["hire_date"], "2023-01-01")
        assert versions[-1]["effective_date"] <= "2025-12-31"


def test_address_salary_and_plan_all_change_over_time(people):
    for column in ("street_address", "annual_salary", "plan_id"):
        assert any(changed(before, after, column) for before, after in pairs(people)), column


def test_about_five_percent_of_people_change_plan(people):
    movers = sum(len({row["plan_id"] for row in versions}) > 1 for versions in people.values())
    assert 0.04 <= movers / len(people) <= 0.06


def test_plan_changes_stay_with_the_sponsor_and_start_on_the_first(plans, people):
    for before, after in pairs(people):
        if changed(before, after, "plan_id"):
            assert plans[before["plan_id"]][0]["sponsor_name"] == plans[after["plan_id"]][0]["sponsor_name"]
            assert after["effective_date"].endswith("-01")


def test_every_participant_plan_exists(plans, people):
    assert {row["plan_id"] for versions in people.values() for row in versions} == set(plans)


def test_permanent_details_never_change(people):
    for before, after in pairs(people):
        for column in ("first_name", "last_name", "birth_date", "hire_date"):
            assert not changed(before, after, column)


def test_dates_and_salaries_are_sensible(people):
    for versions in people.values():
        for row in versions:
            born, hired = date.fromisoformat(row["birth_date"]), date.fromisoformat(row["hire_date"])
            assert 20 <= (hired - born).days / 365.25 <= 61
            assert 30_000 <= float(row["annual_salary"]) < 500_000
            assert len(row["postal_code"]) == 5 and row["postal_code"].startswith("000")


def test_leaving_is_recorded_once_and_stops_raises_and_plan_changes(people):
    for before, after in pairs(people):
        if before["employment_status"] == "TERMINATED":
            for column in ("employment_status", "termination_date", "annual_salary", "plan_id"):
                assert not changed(before, after, column)
        elif after["employment_status"] == "TERMINATED":
            assert after["termination_date"] == after["effective_date"]
    for versions in people.values():
        for row in versions:
            assert (row["employment_status"] == "TERMINATED") == bool(row["termination_date"])


def test_plan_match_values_are_sensible(plans):
    for versions in plans.values():
        for row in versions:
            assert 0.25 <= float(row["employer_match_rate"]) <= 1.25
            assert 0.03 <= float(row["match_limit_rate"]) <= 0.07
