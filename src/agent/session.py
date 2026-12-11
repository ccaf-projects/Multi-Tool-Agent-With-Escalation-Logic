from __future__ import annotations
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import TYPE_CHECKING
import uuid

if TYPE_CHECKING:
    from .models.tool_outputs import EscalationTicket


def _payment_key(customer_id: str, destination: str, currency: str) -> tuple[str, str, str]:
    return (customer_id, destination.strip().upper(), currency.upper())


@dataclass
class SessionContext:
    session_id: str
    messages: list
    escalations: list
    step: int = 0
    total_tool_calls: int = 0
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    # Amounts approved (or in flight) per (customer, destination, currency) in
    # this session. Used to stop a large transfer being split into small ones.
    payment_totals: dict = field(default_factory=lambda: defaultdict(float))
    # Customers whose record get_customer returned in this session. Order and
    # refund tools are refused for anyone else.
    verified_customers: set = field(default_factory=set)

    @classmethod
    def create(cls) -> "SessionContext":
        return cls(
            session_id=str(uuid.uuid4()),
            messages=[],
            escalations=[],
        )

    def payment_total(self, customer_id: str, destination: str, currency: str) -> float:
        return self.payment_totals[_payment_key(customer_id, destination, currency)]

    def reserve_payment(self, customer_id: str, destination: str, currency: str, amount: float) -> None:
        self.payment_totals[_payment_key(customer_id, destination, currency)] += amount

    def release_payment(self, customer_id: str, destination: str, currency: str, amount: float) -> None:
        self.payment_totals[_payment_key(customer_id, destination, currency)] -= amount

    def record_escalation(self, ticket: "EscalationTicket | dict") -> None:
        from .models.tool_outputs import EscalationTicket

        if isinstance(ticket, dict):
            ticket = EscalationTicket(
                ticket_id=ticket["ticket_id"],
                created_at=ticket["created_at"],
                customer_id=ticket["customer_id"],
                reason=ticket["reason"],
                requested_action=ticket["requested_action"],
                status=ticket["status"],
                priority=ticket["priority"],
                context=ticket["context"],
            )
        self.escalations.append(ticket)
