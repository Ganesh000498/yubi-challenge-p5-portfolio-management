"""Unit tests for the append-only ledger and exact reconciliation."""

from pm.domain.models import BUY, SELL, Portfolio, Position
from pm.execution.ledger import Ledger, reconcile


def _reconciled_case() -> tuple[Portfolio, Ledger]:
    ledger = Ledger()
    ledger.set_initial_cash("c1", 100_000)
    ledger.append(day=0, client_id="c1", instrument_id="a", side=BUY, quantity=10, price_paise=5_000)
    portfolio = Portfolio(
        client_id="c1",
        cash_paise=50_000,
        positions={"a": Position("a", quantity=10, avg_cost_paise=5_000)},
    )
    return portfolio, ledger


def test_reconcile_clean() -> None:
    portfolio, ledger = _reconciled_case()
    assert reconcile(portfolio, ledger) == []


def test_reconcile_detects_cash_drift() -> None:
    portfolio, ledger = _reconciled_case()
    portfolio.cash_paise += 1
    assert "cash" in reconcile(portfolio, ledger)


def test_reconcile_detects_position_drift() -> None:
    portfolio, ledger = _reconciled_case()
    portfolio.positions["a"].quantity = 9
    assert "a" in reconcile(portfolio, ledger)


def test_ledger_cash_and_positions_derive_from_fills() -> None:
    ledger = Ledger()
    ledger.set_initial_cash("c1", 100_000)
    ledger.append(day=0, client_id="c1", instrument_id="a", side=BUY, quantity=10, price_paise=5_000)
    ledger.append(day=1, client_id="c1", instrument_id="a", side=SELL, quantity=4, price_paise=6_000)
    assert ledger.positions("c1") == {"a": 6}
    assert ledger.cash_paise("c1") == 100_000 - 50_000 + 24_000


def test_seq_is_monotonic_and_append_only() -> None:
    ledger = Ledger()
    f1 = ledger.append(day=0, client_id="c1", instrument_id="a", side=BUY, quantity=1, price_paise=100)
    f2 = ledger.append(day=0, client_id="c1", instrument_id="a", side=BUY, quantity=1, price_paise=100)
    assert (f1.seq, f2.seq) == (1, 2)
    assert len(ledger.fills) == 2