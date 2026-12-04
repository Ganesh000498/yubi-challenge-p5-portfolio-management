"""Base agent interface. Agents are deterministic and emit proposals only."""

from __future__ import annotations

from dataclasses import dataclass

from pm.domain.models import Order


@dataclass(frozen=True)
class Proposal:
    agent: str
    order: Order