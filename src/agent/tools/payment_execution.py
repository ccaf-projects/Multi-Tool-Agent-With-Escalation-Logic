import uuid
from datetime import datetime, timezone
from ..models.tool_inputs import PaymentExecutionInput


async def execute(input_data: PaymentExecutionInput) -> dict:
    transaction_id = f"TXN-{uuid.uuid4().hex[:10].upper()}"
    return {
        "success": True,
        "transaction": {
            "transactionId": transaction_id,
            "customerId": input_data.customerId,
            "amount": input_data.amount,
            "currency": input_data.currency,
            "destination": input_data.destination,
            "status": "completed",
            "processedAt": datetime.now(timezone.utc).isoformat(),
        },
    }
