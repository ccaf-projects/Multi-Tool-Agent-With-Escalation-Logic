from ..models.tool_inputs import CustomerAccountLookupInput

MOCK_ACCOUNTS = {
    "CUST-001": {
        "customerId": "CUST-001",
        "status": "active",
        "plan": "Professional",
        "tier": "standard",
        "renewalDate": "2026-08-15",
        "accountOwner": "Jane Smith",
        "createdAt": "2023-03-10",
    },
    "CUST-002": {
        "customerId": "CUST-002",
        "status": "suspended",
        "plan": "Starter",
        "tier": "basic",
        "renewalDate": "2026-06-01",
        "accountOwner": "Bob Johnson",
        "createdAt": "2024-01-22",
    },
}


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
