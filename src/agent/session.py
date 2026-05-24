from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import TYPE_CHECKING
import uuid

if TYPE_CHECKING:
    from .models.tool_outputs import EscalationTicket


@dataclass
class SessionContext:
    session_id: str
    messages: list
    escalations: list
    step: int = 0
    total_tool_calls: int = 0
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    @classmethod
    def create(cls) -> "SessionContext":
        return cls(
            session_id=str(uuid.uuid4()),
            messages=[],
            escalations=[],
        )
