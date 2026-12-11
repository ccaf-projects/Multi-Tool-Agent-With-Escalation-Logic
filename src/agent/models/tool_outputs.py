from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Literal, Optional
import uuid


@dataclass
class EscalationTicket:
    ticket_id: str
    created_at: str
    customer_id: str
    reason: str
    requested_action: str
    status: Literal["OPEN", "PENDING_REVIEW"]
    priority: Literal["HIGH", "CRITICAL"]
    context: dict

    def to_dict(self) -> dict:
        return {
            "ticket_id": self.ticket_id,
            "created_at": self.created_at,
            "customer_id": self.customer_id,
            "reason": self.reason,
            "requested_action": self.requested_action,
            "status": self.status,
            "priority": self.priority,
            "context": self.context,
        }

    @classmethod
    def create(cls, customer_id: str, reason: str, requested_action: str,
               context: dict, priority: Literal["HIGH", "CRITICAL"] = "HIGH") -> "EscalationTicket":
        return cls(
            ticket_id=f"ESC-{uuid.uuid4().hex[:8].upper()}",
            created_at=datetime.now(timezone.utc).isoformat(),
            customer_id=customer_id,
            reason=reason,
            requested_action=requested_action,
            status="OPEN",
            priority=priority,
            context=context,
        )


@dataclass
class BlockedOperationResult:
    reason: str
    escalation_ticket: EscalationTicket
    blocked: bool = True

    def to_dict(self) -> dict:
        return {
            "success": False,
            "blocked": self.blocked,
            "error": {
                "errorCategory": "business_rule",
                "isRetryable": False,
                "description": self.reason,
            },
            "escalation": self.escalation_ticket.to_dict(),
        }


@dataclass
class PolicyDenialResult:
    """A request refused by policy without escalation. The customer can still
    ask for a human exception review, which the agent escalates on request."""
    reason: str
    policy: str
    blocked: bool = True

    def to_dict(self) -> dict:
        return {
            "success": False,
            "blocked": self.blocked,
            "error": {
                "errorCategory": "business_rule",
                "isRetryable": False,
                "description": self.reason,
            },
            "policy": self.policy,
            "exceptionReviewAvailable": True,
        }


@dataclass
class InterceptionResult:
    allowed: bool
    blocked_result: Optional["BlockedOperationResult | PolicyDenialResult"] = None

    @property
    def escalated(self) -> bool:
        return isinstance(self.blocked_result, BlockedOperationResult)


@dataclass
class StructuredError:
    error_category: str
    is_retryable: bool
    description: str

    def to_dict(self) -> dict:
        return {
            "success": False,
            "error": {
                "errorCategory": self.error_category,
                "isRetryable": self.is_retryable,
                "description": self.description,
            },
        }
