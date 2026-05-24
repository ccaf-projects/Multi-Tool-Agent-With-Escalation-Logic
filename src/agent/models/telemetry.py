from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


@dataclass
class StepTelemetry:
    session_id: str
    step: int
    tool_name: Optional[str] = None
    tool_latency_ms: Optional[float] = None
    agent_latency_ms: Optional[float] = None
    stop_reason: Optional[str] = None
    retry_count: int = 0
    error_category: Optional[str] = None
    escalation_triggered: bool = False
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict:
        return {
            "sessionId": self.session_id,
            "step": self.step,
            "toolName": self.tool_name,
            "toolLatencyMs": self.tool_latency_ms,
            "agentLatencyMs": self.agent_latency_ms,
            "stopReason": self.stop_reason,
            "retryCount": self.retry_count,
            "errorCategory": self.error_category,
            "escalationTriggered": self.escalation_triggered,
            "timestamp": self.timestamp,
        }
