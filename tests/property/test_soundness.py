"""Property tests for the compliance engine (invariants 1, 3, 10, 11).

1. SOUNDNESS: engine ALLOW => independent oracle says compliant.
3. A rejected batch never mutates any input state.
10. METAMORPHIC: scaling portfolio + trades by the same constant leaves the decision unchanged.
11. BOUNDARY EXACTNESS: a value exactly on a hard limit is allowed; one step beyond is rejected.
"""

from __future__ import annotations

import copy

from hypothesis import given, strategies as st

from pm.compliance.engine import check
from pm.compliance.rule_config import load_rules
from pm.compliance.rules import SingleIssuerRule
from pm.domain.models import BUY, SELL, Client, Instrument, Portfolio, Position, Trade
from tests.property.oracle import oracle_compliant

RULESET = load_rules()

INSTRUMENTS_LIST = [
    Instrument("eq1", "equity", "tech", "issA", 5, 1),
    Instrument("eq2", "equity", "health", "issB", 4, 1),
    Instrument("b1", "bond", "gov", "gov", 2, 1),
    Instrument("c1", "commodity", "energy", "issC", 6, 1),
]
INSTRUMENTS = {i.instrument_id: i for i in INSTRUMENTS_LIST}
IDS = [i.instrument_id for i in INSTRUMENTS_LIST]

prices_st = st.fixed_dictionaries(
    {iid: st.integers(min_value=100, max_value=200_000) for iid in IDS}
)
cash_st = st.integers(min_value=-50_000, max_value=500_000)
qty_st = st.integers(min_value=-3, max_value=30)
positions_st = st.dictionaries(st.sampled_from(IDS), qty_st)
trade_st = st.tuples(st.sampled_from(IDS), st.sampled_from([BUY, SELL]), st.integers(0, 15))
trades_st = st.lists(trade_st, max_size=3)
profile_st = st.sampled_from(["conservative", "moderate", "aggressive"])


def _portfolio(cash: int, positions: dict[str, int]) -> Portfolio:
    return Portfolio(
        client_id="c",
        cash_paise=cash,
        positions={iid: Position(iid, q, 0) for iid, q in positions.items()},
    )


def _client(profile: str) -> Client:
    return Client(client_id="c", risk_profile=profile, horizon_days=500)


@given(
    cash=cash_st,
    positions=positions_st,
    prices=prices_st,
    trades=trades_st,
    profile=profile_st,
)
def test_soundness_engine_allow_implies_oracle(cash, positions, prices, trades, profile) -> None:
    portfolio = _portfolio(cash, positions)
    client = _client(profile)
    t = tuple(Trade(i, s, q) for i, s, q in trades)
    decision = check(portfolio, t, client, RULESET, prices, INSTRUMENTS)
    if decision.allowed:
        assert oracle_compliant(portfolio, t, client, RULESET, prices, INSTRUMENTS)


@given(
    cash=cash_st,
    positions=positions_st,
    prices=prices_st,
    trades=trades_st,
    profile=profile_st,
)
def test_rejected_batch_does_not_mutate(cash, positions, prices, trades, profile) -> None:
    portfolio = _portfolio(cash, positions)
    client = _client(profile)
    t = tuple(Trade(i, s, q) for i, s, q in trades)
    snapshot = copy.deepcopy(portfolio)
    decision = check(portfolio, t, client, RULESET, prices, INSTRUMENTS)
    if not decision.allowed:
        assert portfolio == snapshot


@given(
    cash=cash_st,
    positions=positions_st,
    prices=prices_st,
    trades=trades_st,
    profile=profile_st,
    k=st.integers(min_value=1, max_value=5),
)
def test_metamorphic_scaling(cash, positions, prices, trades, profile, k) -> None:
    portfolio = _portfolio(cash, positions)
    client = _client(profile)
    t = tuple(Trade(i, s, q) for i, s, q in trades)

    scaled = _portfolio(cash * k, {iid: q * k for iid, q in positions.items()})
    scaled_trades = tuple(Trade(i, s, q * k) for i, s, q in trades)

    d1 = check(portfolio, t, client, RULESET, prices, INSTRUMENTS)
    d2 = check(scaled, scaled_trades, client, RULESET, prices, INSTRUMENTS)
    assert d1.allowed == d2.allowed


def test_boundary_exactness_on_issuer_limit() -> None:
    # Conservative max_single_issuer = 0.10. Isolate the issuer rule.
    rules = [SingleIssuerRule()]
    client = _client("conservative")

    # value 10000, cash 90000 => total 100000, share exactly 0.10 -> ALLOW.
    at_limit = _portfolio(90_000, {"eq1": 1})
    prices = {"eq1": 10_000}
    assert check(at_limit, (), client, RULESET, prices, INSTRUMENTS, rules=rules).allowed

    # One paise more value => share just above 0.10 -> REJECT.
    over = _portfolio(90_000, {"eq1": 1})
    prices_over = {"eq1": 10_001}
    assert not check(over, (), client, RULESET, prices_over, INSTRUMENTS, rules=rules).allowed