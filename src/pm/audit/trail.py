"""Append-only audit trail.

Records every proposal, decision (with rule ids and reasons), and fill. The trail is
append-only and replayable: replay() returns the events in original order.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Final

PROPOSAL: Final[str] = "proposal"
DECISION: Final[str] = "decision"
FILL: Final[str] = "fill"


@dataclass(frozen=True)
class AuditEvent:
    seq: int
    day: int
    client_id: str
    kind: str
    payload: dict[str, Any] = field(default_factory=dict)


class AuditTrail:
    """Append-only, replayable log of decisions and fills."""

    def __init__(self) -> None:
        self._events: list[AuditEvent] = []

    def log(self, day: int, client_id: str, kind: str, payload: dict[str, Any]) -> AuditEvent:
        event = AuditEvent(seq=len(self._events) + 1, day=day, client_id=client_id, kind=kind, payload=payload)
        self._events.append(event)
        return event

    @property
    def events(self) -> tuple[AuditEvent, ...]:
        return tuple(self._events)

    def replay(self) -> tuple[AuditEvent, ...]:
        """Return all events in original order (replay of the run)."""
        return tuple(self._events)