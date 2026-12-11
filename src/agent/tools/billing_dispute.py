import uuid
from datetime import date

from ..models.tool_inputs import BillingDisputeInput
from .mock_data import NEW_DISPUTES, find_invoice, open_dispute_for


def _error(category: str, description: str) -> dict:
    return {"success": False, "error": {"errorCategory": category, "isRetryable": False,
                                        "description": description}}


async def execute(input_data: BillingDisputeInput) -> dict:
    """Open a dispute with a provisional credit. Disputes needing review are
    escalated by the interceptor before this runs."""
    invoice = find_invoice(input_data.customerId, input_data.invoiceId)
    if not invoice:
        return _error("validation", f"Invoice {input_data.invoiceId} not found for customer "
                                    f"{input_data.customerId}")
    if input_data.disputedAmount > invoice["amount"]:
        return _error("validation", f"Disputed amount {input_data.disputedAmount:.2f} exceeds the "
                                    f"invoice amount {invoice['amount']:.2f}")
    existing = open_dispute_for(input_data.customerId, input_data.invoiceId)
    if existing:
        return _error("validation", f"Invoice {input_data.invoiceId} already has an open dispute: "
                                    f"{existing['disputeId']}")

    record = {
        "disputeId": f"DISP-{uuid.uuid4().hex[:6].upper()}",
        "customerId": input_data.customerId,
        "invoiceId": input_data.invoiceId,
        "amount": input_data.disputedAmount,
        "reason": input_data.reason,
        "status": "open",
        "provisionalCredit": input_data.disputedAmount,
        "date": date.today().isoformat(),
    }
    NEW_DISPUTES[input_data.invoiceId] = record
    return {
        "success": True,
        "dispute": record,
        "message": (f"Dispute {record['disputeId']} opened. A provisional credit of "
                    f"{input_data.disputedAmount:.2f} has been applied while it is investigated."),
    }
