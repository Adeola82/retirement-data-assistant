"""Plant known bad records among the good ones, with an answer key.

Bad rows are always extra. No good row is changed or removed, so the correct
result is known: quarantine must catch exactly the planted rows.

A row that breaks several rules is listed under the first one it breaks, in
the order of REASON_CODES.
"""

from datetime import timedelta
from decimal import Decimal, InvalidOperation

from retirement_data.activity import BALANCE_COLUMNS, CONTRIBUTION_COLUMNS, LOAN_COLUMNS
from retirement_data.common import SEED, make_rng
from retirement_data.reference_data import FUND_COLUMNS, PARTICIPANT_COLUMNS, PLAN_COLUMNS, other_plan_of_sponsor

REASON_CODES = [
    "MISSING_REQUIRED_VALUE",
    "INVALID_DATE",
    "INVALID_AMOUNT",
    "DUPLICATE_RECORD",
    "INVALID_BIRTH_DATE",
    "UNKNOWN_PARTICIPANT",
    "UNKNOWN_PLAN",
    "UNKNOWN_FUND",
    "UNKNOWN_LOAN",
    "PLAN_MISMATCH",
    "BALANCE_DOES_NOT_ADD_UP",
]
ANSWER_KEY_COLUMNS = ["source_file", "source_row_number", "reason_code", "description"]
CONTROL_COLUMNS = ["file_name", "row_count", "total_amount"]

# The money column that is added up for each file's control total.
AMOUNT_COLUMNS = {
    "contributions.csv": (CONTRIBUTION_COLUMNS, "contribution_amount"),
    "balances_monthly.csv": (BALANCE_COLUMNS, "closing_balance"),
    "loan_transactions.csv": (LOAN_COLUMNS, "transaction_amount"),
}

# Each case is (how many, reason code, values to change, description).
# A good row is copied and only these values are changed.
FUND_CASES = [
    (1, "DUPLICATE_RECORD", {"fund_name": "Veldoran Renamed Fund"}, "Fund ID sent twice with a different name"),
]
PLAN_CASES = [
    (1, "INVALID_AMOUNT", {"effective_date": "2025-10-01", "employer_match_rate": "abc"}, "Match rate is not a number"),
    (1, "DUPLICATE_RECORD", {"match_limit_rate": "0.0900"}, "Two versions of a plan on one date"),
]
PARTICIPANT_CASES = [
    (1, "MISSING_REQUIRED_VALUE", {"annual_salary": ""}, "Salary is empty"),
    (1, "MISSING_REQUIRED_VALUE", {"plan_id": ""}, "Plan ID is empty"),
    (1, "INVALID_DATE", {"effective_date": "2024-02-30"}, "Effective date does not exist"),
    (1, "INVALID_DATE", {"birth_date": "1985-13-01"}, "Birth date has month 13"),
    (1, "INVALID_AMOUNT", {"annual_salary": "0.00"}, "Salary is zero"),
    (1, "INVALID_AMOUNT", {"annual_salary": "-52000.00"}, "Salary is negative"),
    (2, "DUPLICATE_RECORD", {"annual_salary": "99900.00"}, "Two versions of a participant on one date"),
    (1, "UNKNOWN_PLAN", {"plan_id": "PL99"}, "Plan does not exist"),
]
CONTRIBUTION_CASES = [
    (3, "MISSING_REQUIRED_VALUE", {"participant_id": ""}, "Participant ID is empty"),
    (1, "MISSING_REQUIRED_VALUE", {"contribution_amount": ""}, "Amount is empty"),
    (2, "INVALID_DATE", {"pay_date": "2024-02-30"}, "Pay date does not exist"),
    (1, "INVALID_DATE", {"pay_date": "31/12/2024"}, "Pay date is in the wrong format"),
    (1, "INVALID_DATE", {"pay_date": "2022-06-30"}, "Pay date is before the data starts"),
    (1, "INVALID_DATE", {"pay_date": "2026-01-30"}, "Pay date is after the data ends"),
    (2, "INVALID_AMOUNT", {"contribution_amount": "abc"}, "Amount is not a number"),
    (2, "INVALID_AMOUNT", {"contribution_amount": "-150.00"}, "Amount is negative"),
    (1, "INVALID_AMOUNT", {"contribution_amount": "0.00"}, "Amount is zero"),
    (1, "INVALID_AMOUNT", {"contribution_amount": "-25.00", "fund_id": "F99"}, "Two faults: negative amount and unknown fund"),
    (4, "DUPLICATE_RECORD", {}, "Contribution sent twice"),
    (2, "UNKNOWN_PARTICIPANT", {"participant_id": "P99999"}, "Participant does not exist"),
    (1, "UNKNOWN_PARTICIPANT", {"participant_id": "P05001"}, "Participant's only record is itself rejected"),
    (1, "UNKNOWN_PLAN", {"plan_id": "PL99"}, "Plan does not exist"),
    (2, "UNKNOWN_FUND", {"fund_id": "F99"}, "Fund does not exist"),
    (3, "PLAN_MISMATCH", {"plan_id": other_plan_of_sponsor}, "Participant was not in this plan on the pay date"),
]
BALANCE_CASES = [
    (1, "MISSING_REQUIRED_VALUE", {"fund_id": ""}, "Fund ID is empty"),
    (1, "INVALID_DATE", {"month_end_date": "2024-04-31"}, "Month-end date does not exist"),
    (1, "INVALID_DATE", {"month_end_date": "2024-05-15"}, "Date is not the end of a month"),
    (1, "INVALID_AMOUNT", {"closing_balance": "N/A"}, "Closing balance is not a number"),
    (2, "DUPLICATE_RECORD", {}, "Balance sent twice"),
    (1, "UNKNOWN_PARTICIPANT", {"participant_id": "P99999"}, "Participant does not exist"),
    (1, "UNKNOWN_FUND", {"fund_id": "F99"}, "Fund does not exist"),
    (3, "BALANCE_DOES_NOT_ADD_UP", {"closing_balance": "1234567.89"}, "Closing balance does not match the movements"),
]
LOAN_CASES = [
    (1, "MISSING_REQUIRED_VALUE", {"loan_id": ""}, "Loan ID is empty"),
    (1, "INVALID_DATE", {"transaction_date": "2025-06-31"}, "Transaction date does not exist"),
    (1, "INVALID_AMOUNT", {"transaction_amount": "-300.00"}, "Amount is negative"),
    (2, "DUPLICATE_RECORD", {}, "Loan transaction sent twice"),
    (1, "UNKNOWN_PARTICIPANT", {"participant_id": "P99999"}, "Participant does not exist"),
    (2, "UNKNOWN_LOAN", {"loan_id": "LN9999"}, "Repayment for a loan that was never paid out"),
]


def change_row(columns, row, changes):
    """Copy a row with some values changed. A change may be a function."""
    values = dict(zip(columns, row))
    for column, new_value in changes.items():
        values[column] = new_value(values[column]) if callable(new_value) else new_value
    return tuple(values[column] for column in columns)


def choose_rows(rng, rows, cases, allowed=lambda row: True):
    """Pick a different good row to copy for each bad record.

    Yields (position of the good row, good row, reason, changes, description).
    """
    used = set()
    for count, reason, changes, description in cases:
        for _ in range(count):
            position = int(rng.integers(len(rows)))
            while position in used or not allowed(rows[position]):
                position = int(rng.integers(len(rows)))
            used.add(position)
            yield position, rows[position], reason, changes, description


def plant(rng, file_name, rows, planted):
    """Mix planted rows into the good ones and record where each one landed.

    A bad row always goes somewhere after the row it was copied from, so a
    duplicate is always the later of the two.
    """
    placed = [(int(rng.integers(position, len(rows))), *rest) for position, *rest in planted]
    placed.sort(key=lambda item: item[0])

    mixed, answer_key, start = [], [], 0
    for after, bad_row, reason, description in placed:
        mixed += rows[start:after + 1]
        start = after + 1
        mixed.append(bad_row)
        answer_key.append((file_name, len(mixed), reason, description))
    mixed += rows[start:]
    return mixed, answer_key


def bad_participants(rng, rows):
    """Bad versions of real people, plus two people whose only record is bad."""
    status, effective = PARTICIPANT_COLUMNS.index("employment_status"), PARTICIPANT_COLUMNS.index("effective_date")
    person, last_position = PARTICIPANT_COLUMNS.index("participant_id"), {}
    for position, row in enumerate(rows):
        last_position[row[person]] = position

    def is_latest_active(row):
        latest = rows[last_position[row[person]]]
        return row is latest and row[status] == "ACTIVE" and row[effective].isoformat() < "2025-12-01"

    planted = []
    for position, row, reason, changes, description in choose_rows(rng, rows, PARTICIPANT_CASES, is_latest_active):
        if reason != "DUPLICATE_RECORD":
            changes = {"effective_date": "2025-12-15", **changes}
        planted.append((position, change_row(PARTICIPANT_COLUMNS, row, changes), reason, description))

    hired = PARTICIPANT_COLUMNS.index("hire_date")
    case = [(1, "INVALID_BIRTH_DATE", {}, "Born after being hired")]
    for new_id in ("P05001", "P05002"):
        for position, row, reason, _, description in choose_rows(rng, rows, case, is_latest_active):
            changes = {"participant_id": new_id, "birth_date": row[hired] + timedelta(days=400)}
            planted.append((position, change_row(PARTICIPANT_COLUMNS, row, changes), reason, description))
    return planted


def bad_transactions(rng, columns, rows, cases, id_column, id_format, allowed=lambda row: True):
    """Bad contributions or loan transactions. Each gets a new ID, except duplicates."""
    planted = []
    for number, (position, row, reason, changes, description) in enumerate(choose_rows(rng, rows, cases, allowed), 1):
        if reason != "DUPLICATE_RECORD":
            changes = {id_column: id_format.format(number), **changes}
        planted.append((position, change_row(columns, row, changes), reason, description))
    return planted


def bad_balances(rng, rows, fund_ids):
    """Bad balances. All but duplicates use a fund the person never held.

    This keeps them from also counting as duplicates of a good balance.
    """
    held = {}
    for participant_id, _, fund_id, *_ in rows:
        held.setdefault(participant_id, set()).add(fund_id)
    planted = []
    for position, row, reason, changes, description in choose_rows(rng, rows, BALANCE_CASES):
        if reason != "DUPLICATE_RECORD":
            unused_fund = next(fund_id for fund_id in fund_ids if fund_id not in held[row[0]])
            changes = {"fund_id": unused_fund, **changes}
        planted.append((position, change_row(BALANCE_COLUMNS, row, changes), reason, description))
    return planted


def simple_cases(rng, columns, rows, cases):
    return [
        (position, change_row(columns, row, changes), reason, description)
        for position, row, reason, changes, description in choose_rows(rng, rows, cases)
    ]


def add_bad_records(files, seed=SEED):
    """Return the files with bad rows mixed in, and the answer key.

    `files` maps each file name to (columns, rows).
    """
    rng = make_rng(seed, 5)
    rows = {name: content[1] for name, content in files.items()}
    fund_ids = [row[0] for row in rows["funds.csv"]]
    loan_kind = LOAN_COLUMNS.index("transaction_type")
    planted = {
        "funds.csv": simple_cases(rng, FUND_COLUMNS, rows["funds.csv"], FUND_CASES),
        "plan_history.csv": simple_cases(rng, PLAN_COLUMNS, rows["plan_history.csv"], PLAN_CASES),
        "participant_history.csv": bad_participants(rng, rows["participant_history.csv"]),
        "contributions.csv": bad_transactions(
            rng, CONTRIBUTION_COLUMNS, rows["contributions.csv"], CONTRIBUTION_CASES, "contribution_id", "C9{:06d}",
        ),
        "balances_monthly.csv": bad_balances(rng, rows["balances_monthly.csv"], fund_ids),
        "loan_transactions.csv": bad_transactions(
            rng, LOAN_COLUMNS, rows["loan_transactions.csv"], LOAN_CASES, "loan_transaction_id", "LT9{:05d}",
            allowed=lambda row: row[loan_kind] == "REPAYMENT",
        ),
    }
    answer_key = []
    for name, (columns, good_rows) in files.items():
        mixed, entries = plant(rng, name, good_rows, planted[name])
        files = {**files, name: (columns, mixed)}
        answer_key += entries
    return files, answer_key


def readable_amount(text):
    """Return the amount, or zero if the text is not a number."""
    try:
        return Decimal(text)
    except InvalidOperation:
        return Decimal(0)


def make_control_totals(files):
    """One row = the sender's stated row count and amount for one file.

    Totals cover every row sent, good and bad, because a sender does not know
    which rows will be rejected.
    """
    totals = []
    for name, (_, rows) in files.items():
        total = ""
        if name in AMOUNT_COLUMNS:
            columns, amount_column = AMOUNT_COLUMNS[name]
            index = columns.index(amount_column)
            total = sum(readable_amount(row[index]) for row in rows)
        totals.append((name, len(rows), total))
    return totals
