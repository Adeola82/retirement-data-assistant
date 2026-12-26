"""Create the fake contributions, loans and monthly balances.

All money is held as whole cents, so nothing is lost to rounding and every
balance adds up exactly:

    opening + contributions + loan repayments - loan payouts
            + transfers + investment gain = closing

Simplifications: no withdrawals, fees or loan defaults, and each person has
at most one loan.
"""

import calendar
from collections import defaultdict
from datetime import date, timedelta
from itertools import groupby

from retirement_data.common import END, SEED, START, make_rng, money, pick

CONTRIBUTION_COLUMNS = [
    "contribution_id", "participant_id", "plan_id", "fund_id", "pay_date",
    "contribution_source", "contribution_amount",
]
BALANCE_COLUMNS = [
    "participant_id", "plan_id", "fund_id", "month_end_date", "opening_balance",
    "contribution_amount", "loan_repayment_amount", "loan_disbursement_amount",
    "net_transfer_amount", "investment_gain_loss", "closing_balance",
]
LOAN_COLUMNS = [
    "loan_transaction_id", "loan_id", "participant_id", "plan_id", "transaction_date",
    "transaction_type", "transaction_amount", "principal_amount", "interest_amount",
    "outstanding_principal", "annual_interest_rate", "loan_term_months",
]

# Yearly limit on what an employee may save, in cents.
EMPLOYEE_LIMIT = {2023: 22_500_00, 2024: 23_000_00, 2025: 23_500_00}
LARGEST_LOAN = 50_000_00
SMALLEST_LOAN = 1_000_00

# How strongly a fund follows the overall market, by risk level.
MARKET_SHARE = {1: 0.0, 2: 0.3, 3: 0.6, 4: 1.0, 5: 1.2}


def split_cents(total, weights):
    """Split cents in proportion to weights so the parts add up exactly.

    Parts are rounded down, then leftover cents go to the largest remainders.
    """
    weight_sum = sum(weights)
    parts = [total * weight // weight_sum for weight in weights]
    by_remainder = sorted(range(len(weights)), key=lambda i: (-(total * weights[i] % weight_sum), i))
    for index in by_remainder[: total - sum(parts)]:
        parts[index] += 1
    return parts


def make_months():
    """Return (first day, pay date, last day) for each month.

    Pay date is the last weekday of the month.
    """
    months = []
    for year in range(START.year, END.year + 1):
        for month in range(1, 13):
            last = date(year, month, calendar.monthrange(year, month)[1])
            pay_date = last - timedelta(days=max(0, last.weekday() - 4))
            months.append((date(year, month, 1), pay_date, last))
    return months


def make_fund_returns(funds, months, seed):
    """Return {(fund_id, month number): monthly gain}, where 0.01 means 1%."""
    rng = make_rng(seed, 3)
    returns = {}
    for number in range(len(months)):
        market = rng.normal(0.007, 0.035)
        for fund in funds:
            risk = fund["risk_level"]
            own_movement = rng.normal(0.0, 0.003 * risk)
            is_stable = fund["asset_class"] == "STABLE_VALUE"
            returns[fund["fund_id"], number] = 0.0025 if is_stable else 0.001 + MARKET_SHARE[risk] * market + own_movement
    return returns


def version_on(versions, day):
    """Return the version in force on a day, or None if history starts later."""
    current = None
    for version in versions:
        if version["effective_date"] > day:
            break
        current = version
    return current


def choose_savings(rng):
    """Choose how much a person saves, which type, and in which funds."""
    fund_count = pick(rng, [2, 3, 3, 4])
    weights = {2: [60, 40], 3: [50, 30, 20], 4: [40, 30, 20, 10]}[fund_count]
    fund_numbers = [int(number) for number in rng.permutation(15)[:fund_count]]
    roth_percent = pick(rng, [0, 0, 0, 0, 0, 0, 0, 100, 50, 30])
    return {
        "saves": rng.random() < 0.92,
        "rate_percent": int(rng.integers(3, 13)),
        "roth_percent": roth_percent,
        "fund_numbers": fund_numbers,
        "weights": weights,
    }


def choose_loan(rng):
    """Choose whether and when a person borrows, and on what terms."""
    return {
        "wanted": rng.random() < 0.20,
        "month_number": int(rng.integers(1, 34)),
        "day": int(rng.integers(5, 21)),
        "share_of_limit": rng.uniform(0.2, 1.0),
        "term": pick(rng, [12, 24, 36, 48, 60]),
        "rate_basis_points": pick(rng, [750, 800, 850, 900, 950]),
    }


def monthly_payment(principal, rate_basis_points, term):
    """Return the level monthly payment that clears a loan over its term."""
    monthly_rate = rate_basis_points / 10_000 / 12
    return round(principal * monthly_rate / (1 - (1 + monthly_rate) ** -term))


def simulate_person(rng, versions, fund_ids, plan_versions, months, returns):
    """Play one person's account forward, month by month."""
    contributions, balances, loan_rows = [], [], []
    person_id = versions[0]["participant_id"]
    first_day, hire_date = versions[0]["effective_date"], versions[0]["hire_date"]
    leaving_date = versions[-1]["termination_date"] or None
    last_working_day = leaving_date - timedelta(days=1) if leaving_date else END

    savings, loan = choose_savings(rng), choose_loan(rng)
    funds = [fund_ids[number] for number in savings["fund_numbers"]]
    weights = savings["weights"]
    opening_factor = rng.uniform(0.05, 0.15)

    # People hired before 2023 arrive with money already saved.
    holdings = [0] * len(funds)
    if hire_date < START and savings["saves"]:
        years_worked = (START - hire_date).days / 365.25
        starting_salary = int(float(versions[0]["annual_salary"]) * 100)
        holdings = split_cents(round(starting_salary * years_worked * opening_factor), weights)

    changes_plan = len({version["plan_id"] for version in versions}) > 1
    plan_id = versions[0]["plan_id"]
    saved_this_year = 0
    owed, payment, borrowed_on = 0, 0, None

    def add_loan_row(day, kind, principal, interest):
        loan_rows.append((
            person_id, plan_id, day, kind, money(principal + interest), money(principal),
            money(interest), money(owed), f"{loan['rate_basis_points'] / 10_000:.4f}", loan["term"],
        ))

    for number, (month_start, pay_date, month_end) in enumerate(months):
        if month_end < first_day:
            continue
        if month_start.month == 1:
            saved_this_year = 0

        opening = holdings
        transfer_in = [0] * len(funds)

        # 1. Plan change on the 1st: the old plan's balance moves to the new one.
        current_plan = version_on(versions, month_end)["plan_id"]
        if current_plan != plan_id:
            for fund_id, amount in zip(funds, holdings):
                if amount:
                    balances.append((
                        person_id, plan_id, fund_id, month_end, money(amount), money(0),
                        money(0), money(0), money(-amount), money(0), money(0),
                    ))
            plan_id, transfer_in, opening = current_plan, holdings, [0] * len(funds)
        available = holdings

        # 2. New loan: at most $50,000 or half the balance, whichever is lower.
        loan_out = [0] * len(funds)
        loan_day = month_start.replace(day=loan["day"])
        if (
            loan["wanted"] and not changes_plan and number == loan["month_number"]
            and first_day <= loan_day <= last_working_day
        ):
            limit = min(LARGEST_LOAN, sum(available) // 2)
            amount = int(limit * loan["share_of_limit"]) // 100_00 * 100_00
            if amount >= SMALLEST_LOAN:
                owed, borrowed_on = amount, loan_day
                payment = monthly_payment(amount, loan["rate_basis_points"], loan["term"])
                payments_left = loan["term"]
                loan_out = split_cents(amount, available)
                add_loan_row(loan_day, "DISBURSEMENT", amount, 0)

        # 3. Loan repayment on pay day, starting the month after the loan.
        repaid = 0
        works_on_pay_date = first_day <= pay_date <= last_working_day
        repays_from = borrowed_on.replace(day=1) if borrowed_on else None
        interest = 0
        if owed and repays_from < month_start:
            interest = round(owed * loan["rate_basis_points"] / 120_000)
        if owed and repays_from < month_start and works_on_pay_date:
            payments_left -= 1
            principal = owed if payments_left == 0 else min(owed, payment - interest)
            owed -= principal
            repaid += principal + interest
            add_loan_row(pay_date, "REPAYMENT", principal, interest)
            interest = 0

        # 4. Leaving: whatever is still owed is repaid on the last working day.
        if owed and leaving_date and month_start <= last_working_day <= month_end:
            principal, owed = owed, 0
            repaid += principal + interest
            add_loan_row(last_working_day, "REPAYMENT", principal, interest)
        loan_in = split_cents(repaid, weights)

        # 5. Contributions on pay day, starting 30 days after being hired.
        paid_in = [0] * len(funds)
        if savings["saves"] and works_on_pay_date and pay_date >= hire_date + timedelta(days=30):
            salary = int(float(version_on(versions, pay_date)["annual_salary"]) * 100)
            plan = version_on(plan_versions[plan_id], pay_date)
            room = EMPLOYEE_LIMIT[pay_date.year] - saved_this_year
            employee = min(room, round(salary * savings["rate_percent"] / 1_200))
            saved_this_year += employee
            matched = min(employee, round(salary * float(plan["match_limit_rate"]) / 12))
            roth = employee * savings["roth_percent"] // 100
            sources = {
                "EMPLOYEE_PRETAX": employee - roth,
                "EMPLOYEE_ROTH": roth,
                "EMPLOYER_MATCH": round(matched * float(plan["employer_match_rate"])),
            }
            for source, total in sources.items():
                for index, amount in enumerate(split_cents(total, weights)):
                    if amount:
                        paid_in[index] += amount
                        contributions.append((person_id, plan_id, funds[index], pay_date, source, money(amount)))

        # 6. Investment gain on the money that was in the account all month.
        closing = []
        for index, fund_id in enumerate(funds):
            invested = available[index] - loan_out[index]
            gain = round(invested * returns[fund_id, number])
            end_value = invested + loan_in[index] + paid_in[index] + gain
            closing.append(end_value)
            if available[index] or end_value or paid_in[index] or loan_in[index]:
                balances.append((
                    person_id, plan_id, fund_id, month_end, money(opening[index]), money(paid_in[index]),
                    money(loan_in[index]), money(loan_out[index]), money(transfer_in[index]),
                    money(gain), money(end_value),
                ))
        holdings = closing

    return contributions, balances, loan_rows


def generate_activity(funds, plan_history, participant_history, seed=SEED):
    """Return rows for the contribution, balance and loan files."""
    months = make_months()
    returns = make_fund_returns(funds, months, seed)
    fund_ids = [fund["fund_id"] for fund in funds]
    plan_versions = defaultdict(list)
    for row in plan_history:
        plan_versions[row["plan_id"]].append(row)

    contributions, balances, loans = [], [], []
    rng = make_rng(seed, 4)
    for _, versions in groupby(participant_history, key=lambda row: row["participant_id"]):
        paid, held, borrowed = simulate_person(rng, list(versions), fund_ids, plan_versions, months, returns)
        contributions += paid
        balances += held
        if borrowed:
            loan_id = f"LN{len(loans) + 1:04d}"
            loans.append([(loan_id, *row) for row in borrowed])

    # Sort by date, as a real file would arrive, then number the rows.
    contributions.sort(key=lambda row: (row[3], row[0], row[2], row[4]))
    balances.sort(key=lambda row: (row[3], row[0], row[1], row[2]))
    loan_rows = sorted((row for rows in loans for row in rows), key=lambda row: (row[3], row[0]))
    return (
        [(f"C{number:07d}", *row) for number, row in enumerate(contributions, 1)],
        balances,
        [(f"LT{number:06d}", *row) for number, row in enumerate(loan_rows, 1)],
    )
