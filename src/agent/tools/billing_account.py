from ..models.tool_inputs import BillingAccountLookupInput
from .mock_data import MOCK_BILLING, NEW_DISPUTES


async def execute(input_data: BillingAccountLookupInput) -> dict:
    billing = MOCK_BILLING.get(input_data.customerId)
    if not billing:
        return {
            "success": False,
            "error": {
                "errorCategory": "validation",
                "isRetryable": False,
                "description": f"No billing record found for customerId: {input_data.customerId}",
            },
        }
    new = [d for d in NEW_DISPUTES.values() if d["customerId"] == input_data.customerId]
    return {"success": True, "billing": {**billing, "disputes": billing["disputes"] + new}}
