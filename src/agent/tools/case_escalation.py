from ..models.tool_inputs import CaseEscalationInput
from ..models.tool_outputs import EscalationTicket


async def execute(input_data: CaseEscalationInput) -> dict:
    amount = input_data.context.get("amount", 0)
    priority = "CRITICAL" if amount and float(amount) >= 10_000 else "HIGH"

    ticket = EscalationTicket.create(
        customer_id=input_data.customerId,
        reason=input_data.reason,
        requested_action=input_data.requestedAction,
        context=input_data.context,
        priority=priority,
    )
    return {
        "success": True,
        "ticket": ticket.to_dict(),
        "message": (
            f"Escalation case created: {ticket.ticket_id}. "
            f"Priority: {ticket.priority}. A specialist will review within 24 hours."
        ),
    }
