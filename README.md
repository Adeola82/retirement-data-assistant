# Retirement data warehouse

A small, fully tested data warehouse for retirement plans, built with Python, dbt and DuckDB. It covers 5,000 participants, 20 plans and 15 funds over three years (2023 to 2025).

**All data is invented.** The code generates it, and it describes no real person or company.

This is the first part of a larger project. An AI assistant that answers questions from these tables will be added later.

## What it shows

- **History that stays correct.** When someone gets a raise, moves home or changes plan, the old details are kept. A 2023 contribution still links to the 2023 salary.
- **Bad data is caught and explained.** 61 faulty rows are planted in the source files. The pipeline finds exactly those rows and stores each one with a reason.
- **Every cent is accounted for.** The sender's totals match bronze, and bronze matches gold plus quarantine.
- **Failures are visible.** Every run is logged, including runs that fail or are killed partway through.

## Run it

You need [git](https://git-scm.com) and [uv](https://docs.astral.sh/uv/), which installs Python and everything else. Run these commands from the project folder:

```bash
uv sync
uv run python run_pipeline.py
```

This creates the source files, builds `data/warehouse.duckdb` and runs every data check. The same seed always creates the same data.

Run the Python tests, which take a few minutes:

```bash
uv run pytest
```

Build a browsable guide to every table and column, then open `dbt/target/static_index.html`:

```bash
cd dbt && uv run dbt docs generate --static --profiles-dir .
```

## How data flows

```mermaid
flowchart LR
    files[Source files] --> bronze[Bronze<br/>exact copy, all text]
    bronze --> checks{Checks}
    checks -->|valid| silver[Silver<br/>real dates and numbers]
    checks -->|faulty| quarantine[Quarantine<br/>row and reason]
    silver --> gold[Gold<br/>star schema]
```

| Schema | Purpose |
|---|---|
| `bronze` | The files exactly as received, so a bad value cannot stop the load |
| `silver` | Valid rows with exact types. The `checked_` tables are working tables that also hold faulty rows |
| `quarantine` | Rejected rows, with the reason and the original content |
| `gold` | The tables to use for analysis |
| `ops` | One row for each run, and for each step of a run |

## Gold tables

```mermaid
erDiagram
    dim_participant ||--o{ fact_contribution : "who"
    dim_plan ||--o{ fact_contribution : "which plan"
    dim_fund ||--o{ fact_contribution : "which fund"
    dim_date ||--o{ fact_contribution : "when"
    dim_participant ||--o{ fact_balance_monthly : "who"
    dim_plan ||--o{ fact_balance_monthly : "which plan"
    dim_fund ||--o{ fact_balance_monthly : "which fund"
    dim_date ||--o{ fact_balance_monthly : "when"
    dim_participant ||--o{ fact_loan_transaction : "who"
    dim_plan ||--o{ fact_loan_transaction : "which plan"
    dim_date ||--o{ fact_loan_transaction : "when"
```

| Table | One row means | Rows |
|---|---|---|
| `dim_participant` | One participant's details during one period (Type 2) | 17,041 |
| `dim_plan` | One plan's rules during one period (Type 2) | 35 |
| `dim_fund` | One fund | 15 |
| `dim_date` | One calendar day | 1,096 |
| `fact_contribution` | One contribution for a participant, plan, pay date, fund and source | 899,843 |
| `fact_balance_monthly` | One participant's holding in one plan and fund for one month | 441,487 |
| `fact_loan_transaction` | One loan payout or repayment | 10,886 |

Every column is described in the `.yml` files in [`dbt/models`](dbt/models), and a test fails if one is missing.

### Using the tables correctly

- **Check the latest run first.** Use gold only if the newest row in `ops.pipeline_run` says `SUCCESS`.
- **To count people or plans, filter on `is_current`.** Otherwise every past version is counted too.
- **Never add `closing_balance` across months.** Pick one month, or the same money is counted repeatedly.
- **For amounts by plan, use the fact's `plan_key`**, not `plan_id` in `dim_participant`.

Example: contributions by employer in 2024.

```sql
select sponsor_name, sum(contribution_amount) as total
from gold.fact_contribution
join gold.dim_plan using (plan_key)
join gold.dim_date on pay_date_key = date_key
where year_number = 2024
group by sponsor_name
order by total desc;
```

## How it is checked

| Check | What it proves |
|---|---|
| Keys and relationships | Every key is unique, and every fact links to a real dimension row |
| History | No gaps or overlaps, and one current version per participant and plan |
| Correct version | Every fact links to the version in force on its date |
| Quarantine | The rejected rows match a separate answer key exactly. The pipeline never reads that key |
| Totals | Row counts and money match from the sender's totals to gold, to the cent |
| Balances | Each month opens where the last one closed, and agrees with contributions and loans |
| Damage | On copies of the warehouse, rows are deleted, repeated, moved and changed. The matching check must fail each time |

A run also fails if more than 1% of a file is rejected, or 10% for files with fewer than 1,000 rows.

## Design choices

| Choice | Reason |
|---|---|
| History is built from the source's own change dates | dbt snapshots would record when dbt noticed a change, not when it happened |
| `valid_from` is included and `valid_to` is not | Each version ends on the day the next one starts, so any date matches exactly one |
| Everything is rebuilt on each run | Simple and repeatable, and it takes seconds at this size |
| Money uses exact decimals | Ordinary floating-point numbers introduce small errors |
| Facts use left joins to dimensions | An unmatched row fails a test instead of silently disappearing |
| The first *valid* copy of a duplicate is kept | A corrected row that is sent again is accepted |

## Simplifications

- Each person is in one plan at a time and has at most one loan.
- There are no withdrawals, fees or loan defaults, and a loan is repaid in full when someone leaves.
- Contributions are monthly and start 30 days after hire.
- All three years load at once. A real system would load new files as they arrive.

## Project layout

```
run_pipeline.py           runs everything
src/retirement_data/      creates the data, loads bronze, runs dbt, writes the log
dbt/models/               silver, quarantine and gold tables, with descriptions
dbt/macros/               shared SQL, including the row checks
dbt/tests/                data checks, including the totals in reconciliation/
tests/                    Python tests
data/                     generated files and the warehouse (not in git)
```
