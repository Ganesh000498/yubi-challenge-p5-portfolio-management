"""Serialized per-client execution gate. Concurrent proposals are queued and validated
against the running post-trade state. Multi-trade batches are all-or-nothing.
This is the ONLY path to the ledger.
"""