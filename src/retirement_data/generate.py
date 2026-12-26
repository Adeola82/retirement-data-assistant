"""Create every fake source file. The same seed gives identical files."""

from pathlib import Path

from retirement_data import activity, reference_data
from retirement_data.common import SEED, SOURCE_DIR, write_csv


def generate_all(output_dir=SOURCE_DIR, seed=SEED):
    """Write every source file and return the number of rows in each."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    funds = reference_data.generate_funds()
    plans = reference_data.generate_plan_history(seed)
    people = reference_data.generate_participant_history(seed)
    contributions, balances, loans = activity.generate_activity(funds, plans, people, seed)

    def as_tuples(columns, rows):
        return [tuple(row[column] for column in columns) for row in rows]

    files = {
        "funds.csv": (reference_data.FUND_COLUMNS, as_tuples(reference_data.FUND_COLUMNS, funds)),
        "plan_history.csv": (reference_data.PLAN_COLUMNS, as_tuples(reference_data.PLAN_COLUMNS, plans)),
        "participant_history.csv": (
            reference_data.PARTICIPANT_COLUMNS,
            as_tuples(reference_data.PARTICIPANT_COLUMNS, people),
        ),
        "contributions.csv": (activity.CONTRIBUTION_COLUMNS, contributions),
        "balances_monthly.csv": (activity.BALANCE_COLUMNS, balances),
        "loan_transactions.csv": (activity.LOAN_COLUMNS, loans),
    }
    for name, (columns, rows) in files.items():
        write_csv(output_dir / name, columns, rows)
    return {name: len(rows) for name, (_, rows) in files.items()}
