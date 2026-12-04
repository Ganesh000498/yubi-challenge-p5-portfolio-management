"""Pure compliance engine.

check(portfolio_state, proposed_trades, client, rules) -> Decision(ALLOW | REJECT, reasons[])
- No dependency on agents.
- Never mutates its input.
- Always evaluates the POST-TRADE state (apply trades to a copy, then check every rule).
"""