"""Independent, deliberately simple oracle compliance checker (TESTS ONLY).

Written separately from the engine: it uses fractions.Fraction and plain loops, a different
structure and arithmetic path, so it can catch engine bugs. It returns True iff the
POST-TRADE portfolio satisfies every rule. Any disagreement with the engine is a bug.
"""
from __future__ import annotations

from fractions import Fraction

from pm.compliance.rule_config import RuleSet
from pm.domain.models import BUY, Client, Instrument, Portfolio, Trade


def oracle_compliant(
    portfolio: Portfolio,
    trades: tuple[Trade, ...],
    client: Client,
    rs: RuleSet,
    prices: dict[str, int],
    instruments: dict[str, Instrument],
) -> bool:
    cash = portfolio.cash_paise
    qty: dict[str, int] = {iid: p.quantity for iid, p in portfolio.positions.items()}

    for t in trades:
        price = prices[t.instrument_id]
        if t.side == BUY:
            cash -= t.quantity * price
            qty[t.instrument_id] = qty.get(t.instrument_id, 0) + t.quantity
        else:
            cash += t.quantity * price
            qty[t.instrument_id] = qty.get(t.instrument_id, 0) - t.quantity

    total = cash + sum(qty[iid] * prices[iid] for iid in qty)
    if total <= 0:
        return False

    if rs.cash_never_negative and cash < 0:
        return False
    if rs.no_short_selling and any(v < 0 for v in qty.values()):
        return False
    if rs.no_leverage and (total - cash) > total:
        return False

    profile = rs.profiles[client.risk_profile]

    ac_value: dict[str, int] = {"cash": cash}
    issuer_value: dict[str, int] = {}
    sector_value: dict[str, int] = {}
    for iid, v in qty.items():
        value = v * prices[iid]
        inst = instruments[iid]
        ac_value[inst.asset_class] = ac_value.get(inst.asset_class, 0) + value
        issuer_value[inst.issuer] = issuer_value.get(inst.issuer, 0) + value
        sector_value[inst.sector] = sector_value.get(inst.sector, 0) + value

    for ac, band in profile.asset_class_bands.items():
        w = Fraction(ac_value.get(ac, 0), total)
        if w < band.min or w > band.max:
            return False

    for value in issuer_value.values():
        if Fraction(value, total) > profile.max_single_issuer:
            return False
    for value in sector_value.values():
        if Fraction(value, total) > profile.max_sector:
            return False

    for iid, v in qty.items():
        if v > 0 and instruments[iid].risk_grade > profile.max_risk_grade:
            return False

    for sector, value in sector_value.items():
        if value > 0 and sector in client.excluded_sectors:
            return False
    for ac, value in ac_value.items():
        if value > 0 and ac in client.excluded_asset_classes:
            return False

    if Fraction(cash, total) < profile.min_cash:
        return False

    liquid = cash + sum(v * prices[iid] for iid, v in qty.items()
                        if instruments[iid].asset_class in rs.liquidity_classes)
    if Fraction(liquid, total) < profile.min_liquidity:
        return False

    turnover = sum(t.quantity * prices[t.instrument_id] for t in trades)
    if Fraction(turnover, total) > profile.turnover_cap_annual:
        return False

    max_trade = max((t.quantity * prices[t.instrument_id] for t in trades), default=0)
    if Fraction(max_trade, total) > profile.max_single_trade:
        return False

    return True