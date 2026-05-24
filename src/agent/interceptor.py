from .config import PAYMENT_ESCALATION_LIMIT
from .models.tool_inputs import CaseEscalationInput, PaymentExecutionInput
from .models.tool_outputs import BlockedOperationResult, EscalationTicket, InterceptionResult
from .tools.case_escalation import execute as execute_case_escalation


async def intercept_tool_call(
    tool_name: str,
    validated_input,
    session,
) -> InterceptionResult:
    if tool_name == "PaymentExecutionTool":
        input_data: PaymentExecutionInput = validated_input
        if input_data.amount > PAYMENT_ESCALATION_LIMIT:
            escalation_input = CaseEscalationInput(
                reason=(
                    f"Payment of {input_data.amount} {input_data.currency} exceeds "
                    f"automated approval threshold of ${PAYMENT_ESCALATION_LIMIT:,.0f}"
                ),
                customerId=input_data.customerId,
                requestedAction=(
                    f"Transfer {input_data.currency} {input_data.amount:,.2f} "
                    f"to {input_data.destination}"
                ),
                context={
                    "amount": input_data.amount,
                    "currency": input_data.currency,
                    "destination": input_data.destination,
                    "threshold": PAYMENT_ESCALATION_LIMIT,
                },
            )
            escalation_result = await execute_case_escalation(escalation_input)
            ticket_data = escalation_result["ticket"]
            ticket = EscalationTicket(
                ticket_id=ticket_data["ticket_id"],
                created_at=ticket_data["created_at"],
                customer_id=ticket_data["customer_id"],
                reason=ticket_data["reason"],
                requested_action=ticket_data["requested_action"],
                status=ticket_data["status"],
                priority=ticket_data["priority"],
                context=ticket_data["context"],
            )
            session.escalations.append(ticket)
            blocked = BlockedOperationResult(
                reason=(
                    f"Transfer of {input_data.currency} {input_data.amount:,.2f} exceeds the "
                    f"${PAYMENT_ESCALATION_LIMIT:,.0f} automated approval limit. "
                    f"Escalation ticket {ticket.ticket_id} has been created."
                ),
                escalation_ticket=ticket,
            )
            return InterceptionResult(allowed=False, blocked_result=blocked)

    return InterceptionResult(allowed=True)
