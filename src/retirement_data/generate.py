"""Generate the fake source files.

Everything here is invented. The same seed always produces identical files.

Run with: uv run python src/retirement_data/generate.py
"""

import argparse
import csv
from datetime import date, timedelta
from pathlib import Path

import numpy as np

SEED = 42
START = date(2023, 1, 1)
END = date(2025, 12, 31)
PARTICIPANT_COUNT = 5_000
PROJECT_ROOT = Path(__file__).resolve().parents[2]
SOURCE_DIR = PROJECT_ROOT / "data" / "source"

# --- Invented word lists ----------------------------------------------------

FIRST_NAME_STARTS = ["Bel", "Cor", "Dav", "El", "Fen", "Jor", "Kel", "Lor", "Mar", "Nev", "Or", "Tam", "Vel", "Zan"]
FIRST_NAME_ENDS = ["ador", "amy", "bryn", "elle", "ick", "ima", "iven", "ola", "oric", "una", "wyn", "yra"]
LAST_NAME_STARTS = ["Amber", "Bramble", "Cinder", "Dapple", "Ember", "Fallow", "Glimmer", "Hollin", "Juniper", "Lantern", "Mossy", "Nettle", "Pebble", "Quill", "Russet", "Thistle"]
LAST_NAME_ENDS = ["bourne", "cott", "dane", "fell", "garth", "holt", "mere", "quist", "row", "stead", "vane", "wick"]
STREET_NAMES = ["Acornshade", "Bellwhistle", "Copperleaf", "Dovetail", "Fiddlefern", "Goosefeather", "Honeybriar", "Inkberry", "Larkhollow", "Moonpenny", "Puddlestone", "Thimblewood"]
STREET_TYPES = ["Avenue", "Court", "Drive", "Lane", "Road", "Street"]
CITY_STARTS = ["Brindle", "Clover", "Dusk", "Fable", "Gossamer", "Marrow", "Tinder", "Whistle"]
CITY_ENDS = ["barrow", "combe", "hollow", "moor", "reach"]
STATES = ["AZ", "CO", "GA", "IL", "MN", "NC", "OH", "OR", "PA", "TX"]

# Each sponsor has two plans. People only move between their own sponsor's plans.
SPONSORS = [
    ("Brindlewick Foods", "401K"),
    ("Cobbleforth Freight", "401K"),
    ("Dapplemoor School Network", "403B"),
    ("Emberquist Tools", "401K"),
    ("Fablecott Hospital Group", "403B"),
    ("Gossamere Textiles", "401K"),
    ("Hollinvane Energy", "401K"),
    ("Junipergarth Software", "401K"),
    ("Nettlestead Paper", "401K"),
    ("Thistlebourne Insurance", "401K"),
]

# fund_id, fund_name, asset_class, risk_level, expense_ratio
FUNDS = [
    ("F01", "Veldoran Large Company Stock Fund", "STOCK", 4, "0.0004"),
    ("F02", "Veldoran Small Company Stock Fund", "STOCK", 5, "0.0009"),
    ("F03", "Veldoran International Stock Fund", "STOCK", 5, "0.0011"),
    ("F04", "Veldoran Growth Stock Fund", "STOCK", 5, "0.0062"),
    ("F05", "Veldoran Dividend Stock Fund", "STOCK", 4, "0.0048"),
    ("F06", "Veldoran Total Bond Fund", "BOND", 2, "0.0005"),
    ("F07", "Veldoran Short Term Bond Fund", "BOND", 2, "0.0007"),
    ("F08", "Veldoran High Income Bond Fund", "BOND", 3, "0.0055"),
    ("F09", "Veldoran Target 2030 Fund", "TARGET_DATE", 2, "0.0032"),
    ("F10", "Veldoran Target 2040 Fund", "TARGET_DATE", 3, "0.0034"),
    ("F11", "Veldoran Target 2050 Fund", "TARGET_DATE", 4, "0.0035"),
    ("F12", "Veldoran Target 2060 Fund", "TARGET_DATE", 4, "0.0036"),
    ("F13", "Veldoran Target Income Fund", "TARGET_DATE", 2, "0.0030"),
    ("F14", "Veldoran Stable Value Fund", "STABLE_VALUE", 1, "0.0028"),
    ("F15", "Veldoran Capital Reserve Fund", "STABLE_VALUE", 1, "0.0021"),
]

# --- File layouts -----------------------------------------------------------

FUND_COLUMNS = ["fund_id", "fund_name", "asset_class", "risk_level", "expense_ratio"]
PLAN_COLUMNS = [
    "plan_id", "effective_date", "plan_name", "sponsor_name", "plan_type",
    "employer_match_rate", "match_limit_rate",
]
PARTICIPANT_COLUMNS = [
    "participant_id", "effective_date", "first_name", "last_name", "birth_date",
    "hire_date", "termination_date", "employment_status", "street_address",
    "city", "state_code", "postal_code", "annual_salary", "plan_id",
]


# --- Small helpers ----------------------------------------------------------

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


def write_csv(path, columns, rows):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


# --- Funds and plans --------------------------------------------------------

def generate_funds():
    return [dict(zip(FUND_COLUMNS, fund)) for fund in FUNDS]


def generate_plan_history(seed=SEED):
    """One row = one plan's details from one effective date."""
    rng = make_rng(seed, 1)
    plan_ids = [f"PL{number:02d}" for number in range(1, 2 * len(SPONSORS) + 1)]

    # Nine plans change their match once and three change it twice.
    changing = [str(plan_id) for plan_id in rng.permutation(plan_ids)[:12]]
    change_dates = {plan_id: [pick(rng, [date(2024, 1, 1), date(2025, 1, 1)])] for plan_id in changing[:9]}
    change_dates |= {plan_id: [date(2024, 1, 1), date(2025, 7, 1)] for plan_id in changing[9:]}

    rows = []
    for index, plan_id in enumerate(plan_ids):
        sponsor_name, plan_type = SPONSORS[index // 2]
        group = ["Salaried", "Hourly"][index % 2]
        match_rate, match_limit = pick(rng, [0.50, 0.75, 1.00]), pick(rng, [0.03, 0.04, 0.05])
        for effective_date in [START, *change_dates.get(plan_id, [])]:
            if effective_date != START:
                if rng.random() < 0.5:
                    match_limit += 0.01
                else:
                    match_rate += pick(rng, [-0.25, 0.25])
            rows.append({
                "plan_id": plan_id,
                "effective_date": effective_date,
                "plan_name": f"{sponsor_name} {group} Savings Plan",
                "sponsor_name": sponsor_name,
                "plan_type": plan_type,
                "employer_match_rate": f"{match_rate:.4f}",
                "match_limit_rate": f"{match_limit:.4f}",
            })
    return rows


def other_plan_of_sponsor(plan_id):
    """PL01 and PL02 share a sponsor, as do PL03 and PL04, and so on."""
    number = int(plan_id[2:])
    return f"PL{number + 1 if number % 2 else number - 1:02d}"


# --- Participants -----------------------------------------------------------

def make_cities():
    """Build 40 invented cities, each with a fixed state and postal code.

    US postal codes starting with 000 are not assigned to any real place.
    """
    names = [start + end for start in CITY_STARTS for end in CITY_ENDS]
    return [
        {"city": name, "state_code": STATES[index % len(STATES)], "postal_code": f"{index + 10:05d}"}
        for index, name in enumerate(names)
    ]


CITIES = make_cities()


def random_address(rng):
    street = f"{int(rng.integers(100, 9999))} {pick(rng, STREET_NAMES)} {pick(rng, STREET_TYPES)}"
    return {"street_address": street, **pick(rng, CITIES)}


def random_hire_and_birth(rng):
    """About 75% were hired before the data starts; the rest join during it."""
    if rng.random() < 0.75:
        hire_date = random_date(rng, date(2003, 1, 1), START - timedelta(days=1))
    else:
        hire_date = random_date(rng, START, date(2025, 9, 30))
    oldest_at_hire = min(60, 67 - (END.year - hire_date.year))
    age_in_days = int(rng.integers(20 * 366, oldest_at_hire * 365))
    return hire_date, hire_date - timedelta(days=age_in_days)


def generate_participant(rng, participant_id, plan_ids):
    """Return one participant's full history, oldest version first.

    Each change is stored under its date, so two changes on the same day
    become one version instead of two conflicting ones.
    """
    hire_date, birth_date = random_hire_and_birth(rng)
    first_day = max(hire_date, START)
    starting_salary = int(np.clip(rng.lognormal(np.log(68_000), 0.40), 30_000, 350_000)) // 100 * 100
    plan_id = pick(rng, plan_ids)
    changes = {}

    # Leaving: about 6% a year, at least 90 days after the first day.
    termination_date = None
    earliest_exit = first_day + timedelta(days=90)
    years_observed = (END - first_day).days / 365
    if earliest_exit < END and rng.random() < 0.06 * years_observed:
        termination_date = random_date(rng, earliest_exit, END)
        changes[termination_date] = {"employment_status": "TERMINATED", "termination_date": termination_date}
    last_working_day = termination_date - timedelta(days=1) if termination_date else END

    # Raises: 85% chance each year, once the person has worked for 180 days.
    salary = starting_salary
    raise_month = pick(rng, [3, 4, 7])
    for year in range(START.year, END.year + 1):
        raise_date = date(year, raise_month, 1)
        gets_raise = rng.random() < 0.85
        percent = rng.uniform(0.02, 0.06)
        if gets_raise and raise_date >= hire_date + timedelta(days=180) and first_day < raise_date <= last_working_day:
            salary = round(salary * (1 + percent) / 100) * 100
            changes.setdefault(raise_date, {})["annual_salary"] = salary

    # Moving home: 8% chance each year. This can also happen after leaving.
    for year in range(START.year, END.year + 1):
        moves = rng.random() < 0.08
        move_date = random_date(rng, date(year, 1, 1), date(year, 12, 31))
        if moves and move_date > first_day:
            changes.setdefault(move_date, {}).update(random_address(rng))

    # Changing plan: about 5% of people, once, on the first day of a month.
    if rng.random() < 0.05:
        month_starts = [date(year, month, 1) for year in range(START.year, END.year + 1) for month in range(1, 13)]
        possible = [day for day in month_starts if first_day + timedelta(days=60) < day <= last_working_day]
        if possible:
            changes.setdefault(pick(rng, possible), {})["plan_id"] = other_plan_of_sponsor(plan_id)

    details = {
        "participant_id": participant_id,
        "effective_date": first_day,
        "first_name": pick(rng, FIRST_NAME_STARTS) + pick(rng, FIRST_NAME_ENDS),
        "last_name": pick(rng, LAST_NAME_STARTS) + pick(rng, LAST_NAME_ENDS),
        "birth_date": birth_date,
        "hire_date": hire_date,
        "termination_date": "",
        "employment_status": "ACTIVE",
        **random_address(rng),
        "annual_salary": starting_salary,
        "plan_id": plan_id,
    }
    versions = [details]
    for change_date in sorted(changes):
        versions.append({**versions[-1], **changes[change_date], "effective_date": change_date})
    return versions


def generate_participant_history(seed=SEED):
    """One row = one participant's full details from one effective date."""
    rng = make_rng(seed, 2)
    plan_ids = [f"PL{number:02d}" for number in range(1, 2 * len(SPONSORS) + 1)]
    rows = []
    for number in range(1, PARTICIPANT_COUNT + 1):
        rows.extend(generate_participant(rng, f"P{number:05d}", plan_ids))
    for row in rows:
        row["annual_salary"] = f"{row['annual_salary']}.00"
    return rows


# --- Entry point ------------------------------------------------------------

def generate_all(output_dir=SOURCE_DIR, seed=SEED):
    """Write every source file and return the number of rows in each."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    files = {
        "funds.csv": (FUND_COLUMNS, generate_funds()),
        "plan_history.csv": (PLAN_COLUMNS, generate_plan_history(seed)),
        "participant_history.csv": (PARTICIPANT_COLUMNS, generate_participant_history(seed)),
    }
    for name, (columns, rows) in files.items():
        write_csv(output_dir / name, columns, rows)
    return {name: len(rows) for name, (_, rows) in files.items()}


def main():
    parser = argparse.ArgumentParser(description="Generate the fake source files.")
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--output-dir", type=Path, default=SOURCE_DIR)
    args = parser.parse_args()
    for name, count in generate_all(args.output_dir, args.seed).items():
        print(f"{name:<28}{count:>10,} rows")


if __name__ == "__main__":
    main()
