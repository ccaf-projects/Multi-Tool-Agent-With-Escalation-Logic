import json
import logging
from typing import Optional

from .models.telemetry import StepTelemetry

_telemetry_logger = logging.getLogger("agent.telemetry")

if not _telemetry_logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(message)s"))
    _telemetry_logger.addHandler(_handler)
    _telemetry_logger.setLevel(logging.INFO)


def emit_step_telemetry(
    session_id: str,
    step: int,
    stop_reason: Optional[str] = None,
    tool_name: Optional[str] = None,
    tool_latency_ms: Optional[float] = None,
    agent_latency_ms: Optional[float] = None,
    retry_count: int = 0,
    error_category: Optional[str] = None,
    escalation_triggered: bool = False,
) -> StepTelemetry:
    record = StepTelemetry(
        session_id=session_id,
        step=step,
        tool_name=tool_name,
        tool_latency_ms=round(tool_latency_ms, 2) if tool_latency_ms is not None else None,
        agent_latency_ms=round(agent_latency_ms, 2) if agent_latency_ms is not None else None,
        stop_reason=stop_reason,
        retry_count=retry_count,
        error_category=error_category,
        escalation_triggered=escalation_triggered,
    )
    _telemetry_logger.info(json.dumps(record.to_dict()))
    return record
