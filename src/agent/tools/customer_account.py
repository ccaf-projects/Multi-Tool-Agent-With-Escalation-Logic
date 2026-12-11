from ..models.tool_inputs import CustomerAccountLookupInput
from .mock_data import MOCK_ACCOUNTS


async def execute(input_data: CustomerAccountLookupInput) -> dict:
    account = MOCK_ACCOUNTS.get(input_data.customerId)
    if not account:
        return {
            "success": False,
            "error": {
                "errorCategory": "validation",
                "isRetryable": False,
                "description": f"No account found for customerId: {input_data.customerId}",
            },
        }
    return {"success": True, "account": account}
