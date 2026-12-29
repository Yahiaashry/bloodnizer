#!/usr/bin/env python3
"""Expense & Budget Ledger Engine — Bloodnizer Python -> Blood Porting Benchmark.

Exercises real-world constructs that must be faithfully ported to Blood:
  - Enums, value structs, and custom typed errors
  - Strict text parsing with comments, blank lines, and validation
  - Hash-map aggregation, multi-key deterministic sorting, and top-N slicing
  - Exact integer-cent currency formatting (no float precision bugs)
  - Host capability boundaries (Env, Fs, Stdio) + exit codes
"""

from __future__ import annotations

import os
import sys
import tempfile
from dataclasses import dataclass
from enum import Enum
from pathlib import Path


class EntryKind(Enum):
    CREDIT = "credit"
    DEBIT = "debit"


@dataclass(frozen=True)
class Transaction:
    category: str
    kind: EntryKind
    cents: int
    note: str = ""


@dataclass(frozen=True)
class CategorySummary:
    category: str
    spent_cents: int
    count: int


@dataclass(frozen=True)
class LedgerReport:
    net_cents: int
    total_credits: int
    total_debits: int
    top_categories: list[CategorySummary]
    over_budget: list[str]


class LedgerParseError(Exception):
    def __init__(self, line: int, reason: str) -> None:
        super().__init__(f"line {line}: {reason}")
        self.line = line
        self.reason = reason


def format_cents(cents: int) -> str:
    """Format integer cents as signed dollars without floating-point rounding."""
    sign = "-" if cents < 0 else "+"
    mag = abs(cents)
    dollars = mag // 100
    rem = mag % 100
    rem_str = f"0{rem}" if rem < 10 else str(rem)
    return f"{sign}${dollars}.{rem_str}"


def parse_ledger(text: str) -> list[Transaction]:
    """Parse `kind|category|cents|note` lines. Skips blank lines and `#` comments."""
    txs: list[Transaction] = []
    for idx, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("|")
        if len(parts) < 3 or len(parts) > 4:
            raise LedgerParseError(idx, "expected 3 or 4 pipe-separated fields")

        kind_raw = parts[0].strip().lower()
        if kind_raw == "credit":
            kind = EntryKind.CREDIT
        elif kind_raw == "debit":
            kind = EntryKind.DEBIT
        else:
            raise LedgerParseError(idx, f"unknown entry kind: {kind_raw}")

        category = parts[1].strip()
        if not category:
            raise LedgerParseError(idx, "empty category")

        cents_raw = parts[2].strip()
        try:
            cents = int(cents_raw)
        except ValueError as exc:
            raise LedgerParseError(idx, f"invalid cents: {cents_raw}") from exc

        if cents <= 0:
            raise LedgerParseError(idx, "cents must be positive")

        note = parts[3].strip() if len(parts) == 4 else ""
        txs.append(Transaction(category=category, kind=kind, cents=cents, note=note))
    return txs


def summarize(txs: list[Transaction], budget_cents: int, top_n: int) -> LedgerReport:
    """Compute net totals, top-N debit categories, and over-budget categories."""
    total_credits = 0
    total_debits = 0
    spent_by_cat: dict[str, int] = {}
    count_by_cat: dict[str, int] = {}

    for tx in txs:
        if tx.kind == EntryKind.CREDIT:
            total_credits += tx.cents
        else:
            total_debits += tx.cents
            spent_by_cat[tx.category] = spent_by_cat.get(tx.category, 0) + tx.cents
            count_by_cat[tx.category] = count_by_cat.get(tx.category, 0) + 1

    summaries = [
        CategorySummary(
            category=cat,
            spent_cents=spent,
            count=count_by_cat[cat],
        )
        for cat, spent in spent_by_cat.items()
    ]
    # Sort by highest spending descending, then category name ascending
    summaries.sort(key=lambda s: (-s.spent_cents, s.category))

    over_budget = [s.category for s in summaries if s.spent_cents > budget_cents]
    top_categories = summaries[:top_n]

    return LedgerReport(
        net_cents=total_credits - total_debits,
        total_credits=total_credits,
        total_debits=total_debits,
        top_categories=top_categories,
        over_budget=over_budget,
    )


def render_report(report: LedgerReport) -> str:
    """Render a deterministic human-readable report."""
    lines = [
        f"NET {format_cents(report.net_cents)}",
        f"CREDITS {format_cents(report.total_credits)}",
        f"DEBITS {format_cents(-report.total_debits)}",
    ]
    for item in report.top_categories:
        lines.append(
            f"CAT {item.category} {format_cents(-item.spent_cents)} ({item.count})"
        )
    if report.over_budget:
        lines.append("OVER_BUDGET " + ",".join(report.over_budget))
    else:
        lines.append("OVER_BUDGET none")
    return "\n".join(lines) + "\n"


def run_cli() -> int:
    """Host boundary: reads LEDGER_PATH and BUDGET_CENTS env vars, prints report."""
    path = os.environ.get("LEDGER_PATH", "ledger.txt")
    budget_raw = os.environ.get("BUDGET_CENTS", "5000")
    try:
        budget_cents = int(budget_raw.strip())
    except ValueError:
        sys.stderr.write(f"invalid BUDGET_CENTS: {budget_raw}\n")
        return 2

    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        sys.stderr.write(f"I/O error: {path} ({exc})\n")
        return 1

    try:
        txs = parse_ledger(text)
    except LedgerParseError as exc:
        sys.stderr.write(f"parse error: {exc}\n")
        return 2

    report = summarize(txs, budget_cents=budget_cents, top_n=3)
    sys.stdout.write(render_report(report))
    return 0


def run_self_tests() -> None:
    # 1. Exact cent formatting
    assert format_cents(0) == "+$0.00"
    assert format_cents(5) == "+$0.05"
    assert format_cents(1250) == "+$12.50"
    assert format_cents(-405) == "-$4.05"
    assert format_cents(-10000) == "-$100.00"

    # 2. Full parse, aggregation, tie-break sorting, top-N, and over-budget
    sample = """
    # Monthly ledger
    credit | salary | 250000 | Paycheck
    debit  | food   | 3500   | Groceries
    DEBIT  | travel | 6000   | Train pass
    debit  | food   | 2500   | Dinner
    debit  | books  | 1999
    debit  | coffee | 450    | Espresso
    """
    txs = parse_ledger(sample)
    assert len(txs) == 6
    report = summarize(txs, budget_cents=5000, top_n=3)
    assert report.net_cents == 235551
    assert report.total_credits == 250000
    assert report.total_debits == 14449
    # food (6000) and travel (6000) tie -> alphabetical tie-break puts food first!
    assert [c.category for c in report.top_categories] == ["food", "travel", "books"]
    assert report.top_categories[0].count == 2
    assert report.over_budget == ["food", "travel"]

    expected_output = (
        "NET +$2355.51\n"
        "CREDITS +$2500.00\n"
        "DEBITS -$144.49\n"
        "CAT food -$60.00 (2)\n"
        "CAT travel -$60.00 (1)\n"
        "CAT books -$19.99 (1)\n"
        "OVER_BUDGET food,travel\n"
    )
    assert render_report(report) == expected_output

    # 3. Empty ledger
    empty_report = summarize(parse_ledger("# just a comment\n\n"), budget_cents=100, top_n=3)
    assert render_report(empty_report) == (
        "NET +$0.00\n"
        "CREDITS +$0.00\n"
        "DEBITS +$0.00\n"
        "OVER_BUDGET none\n"
    )

    # 4. Error handling
    for bad_input, expected_line in [
        ("debit|food", 1),
        ("transfer|food|100", 1),
        ("debit||100", 1),
        ("debit|food|abc", 1),
        ("credit|salary|100\ndebit|food|0", 2),
        ("debit|food|-50", 1),
    ]:
        try:
            parse_ledger(bad_input)
            raise AssertionError(f"expected LedgerParseError for {bad_input!r}")
        except LedgerParseError as err:
            assert err.line == expected_line, f"expected line {expected_line}, got {err.line}"

    # 5. End-to-end CLI test via temp file and env vars
    with tempfile.TemporaryDirectory() as tmp:
        ledger_file = Path(tmp) / "sample.txt"
        ledger_file.write_text(sample, encoding="utf-8")
        old_path = os.environ.get("LEDGER_PATH")
        old_budget = os.environ.get("BUDGET_CENTS")
        old_stdout = sys.stdout
        try:
            os.environ["LEDGER_PATH"] = str(ledger_file)
            os.environ["BUDGET_CENTS"] = "5000"
            from io import StringIO

            buf = StringIO()
            sys.stdout = buf
            code = run_cli()
            assert code == 0
            assert buf.getvalue() == expected_output
        finally:
            sys.stdout = old_stdout
            if old_path is None:
                os.environ.pop("LEDGER_PATH", None)
            else:
                os.environ["LEDGER_PATH"] = old_path
            if old_budget is None:
                os.environ.pop("BUDGET_CENTS", None)
            else:
                os.environ["BUDGET_CENTS"] = old_budget

    print("Python ledger self-tests passed (5/5 suites).")


if __name__ == "__main__":
    if "--test" in sys.argv:
        run_self_tests()
    else:
        raise SystemExit(run_cli())
