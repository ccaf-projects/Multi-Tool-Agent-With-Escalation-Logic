from ..models.tool_inputs import BillingAccountLookupInput

MOCK_BILLING = {
    "CUST-001": {
        "customerId": "CUST-001",
        "outstandingBalance": 245.50,
        "currency": "USD",
        "invoices": [
            {"invoiceId": "INV-2024-001", "amount": 499.00, "status": "paid", "date": "2025-04-01"},
            {"invoiceId": "INV-2024-002", "amount": 245.50, "status": "unpaid", "date": "2025-05-01"},
        ],
        "paymentMethod": {"type": "credit_card", "last4": "4242", "brand": "Visa"},
        "disputes": [],
    },
    "CUST-002": {
        "customerId": "CUST-002",
        "outstandingBalance": 0.00,
        "currency": "USD",
        "invoices": [
            {"invoiceId": "INV-2024-003", "amount": 99.00, "status": "paid", "date": "2025-03-01"},
        ],
        "paymentMethod": {"type": "bank_transfer", "last4": "7890", "brand": "ACH"},
        "disputes": [
            {"disputeId": "DISP-001", "amount": 99.00, "status": "resolved", "date": "2025-02-15"},
        ],
    },
}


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
    return {"success": True, "billing": billing}
