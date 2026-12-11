"""Mock back-office data. Dates are relative to today so policy windows stay
meaningful whenever the demo or tests run.

Scenarios built in:
- CUST-001 has several orders (so "my order" is ambiguous), a return inside the
  window, one outside it, a high-value item, an undelivered order, a duplicate
  $499 charge, and an invoice too old to dispute.
- CUST-002 is suspended after a chargeback and has a final-sale order.
"""
from datetime import date, timedelta


def days_ago(n: int) -> str:
    return (date.today() - timedelta(days=n)).isoformat()


MOCK_ACCOUNTS = {
    "CUST-001": {
        "customerId": "CUST-001",
        "status": "active",
        "plan": "Professional",
        "tier": "standard",
        "renewalDate": "2027-08-15",
        "accountOwner": "Jane Smith",
        "email": "jane.smith@example.com",
        "createdAt": "2023-03-10",
        "suspensionReason": None,
    },
    "CUST-002": {
        "customerId": "CUST-002",
        "status": "suspended",
        "plan": "Starter",
        "tier": "basic",
        "renewalDate": "2027-06-01",
        "accountOwner": "Bob Johnson",
        "email": "bob.johnson@example.com",
        "createdAt": "2024-01-22",
        "suspensionReason": "Chargeback filed with card issuer on INV-2024-003",
    },
    "CUST-003": {
        "customerId": "CUST-003",
        "status": "active",
        "plan": "Starter",
        "tier": "basic",
        "renewalDate": "2027-02-03",
        "accountOwner": "Priya Patel",
        "email": "priya.patel@example.com",
        "createdAt": "2025-02-03",
        "suspensionReason": None,
    },
    "CUST-004": {
        "customerId": "CUST-004",
        "status": "active",
        "plan": "Professional (cancelled, ends at period end)",
        "tier": "standard",
        "renewalDate": None,
        "subscriptionCancelledAt": days_ago(20),
        "accountOwner": "Marcus Lee",
        "email": "marcus.lee@example.com",
        "createdAt": "2024-06-11",
        "suspensionReason": None,
    },
    "CUST-005": {
        "customerId": "CUST-005",
        "status": "active",
        "plan": "Enterprise",
        "tier": "premium",
        "renewalDate": "2027-05-20",
        "accountOwner": "Elena Garcia",
        "email": "elena.garcia@example.com",
        "createdAt": "2022-05-20",
        "suspensionReason": None,
    },
}

MOCK_BILLING = {
    "CUST-001": {
        "customerId": "CUST-001",
        "outstandingBalance": 245.50,
        "currency": "USD",
        "invoices": [
            {"invoiceId": "INV-2024-001", "amount": 499.00, "status": "paid", "date": days_ago(40),
             "description": "Professional plan - annual"},
            {"invoiceId": "INV-2024-004", "amount": 499.00, "status": "paid", "date": days_ago(40),
             "description": "Professional plan - annual"},
            {"invoiceId": "INV-2024-002", "amount": 245.50, "status": "unpaid", "date": days_ago(10),
             "description": "Usage overage"},
            {"invoiceId": "INV-2023-009", "amount": 150.00, "status": "paid", "date": days_ago(200),
             "description": "Add-on seats"},
        ],
        "paymentMethod": {"type": "credit_card", "last4": "4242", "brand": "Visa"},
        "disputes": [],
    },
    "CUST-002": {
        "customerId": "CUST-002",
        "outstandingBalance": 0.00,
        "currency": "USD",
        "invoices": [
            {"invoiceId": "INV-2024-003", "amount": 99.00, "status": "paid", "date": days_ago(90),
             "description": "Starter plan - quarterly"},
        ],
        "paymentMethod": {"type": "bank_transfer", "last4": "7890", "brand": "ACH"},
        "disputes": [
            {"disputeId": "DISP-001", "invoiceId": "INV-2024-003", "amount": 99.00,
             "status": "open", "date": days_ago(20)},
        ],
    },
    "CUST-003": {
        "customerId": "CUST-003",
        "outstandingBalance": 0.00,
        "currency": "USD",
        "invoices": [
            {"invoiceId": "INV-3001", "amount": 29.00, "status": "paid", "date": days_ago(35),
             "description": "Starter plan - monthly"},
            {"invoiceId": "INV-3002", "amount": 29.00, "status": "paid", "date": days_ago(5),
             "description": "Starter plan - monthly"},
            {"invoiceId": "INV-3003", "amount": 29.00, "status": "paid", "date": days_ago(5),
             "description": "Starter plan - monthly"},
        ],
        "paymentMethod": {"type": "credit_card", "last4": "1881", "brand": "Mastercard"},
        "disputes": [],
    },
    "CUST-004": {
        "customerId": "CUST-004",
        "outstandingBalance": 0.00,
        "currency": "USD",
        "invoices": [
            {"invoiceId": "INV-4000", "amount": 49.00, "status": "paid", "date": days_ago(40),
             "description": "Professional plan - monthly"},
            {"invoiceId": "INV-4001", "amount": 49.00, "status": "paid", "date": days_ago(10),
             "description": "Professional plan - monthly"},
        ],
        "paymentMethod": {"type": "credit_card", "last4": "5005", "brand": "Amex"},
        "disputes": [],
    },
    "CUST-005": {
        "customerId": "CUST-005",
        "outstandingBalance": 0.00,
        "currency": "USD",
        "invoices": [
            {"invoiceId": "INV-5001", "amount": 1200.00, "status": "paid", "date": days_ago(15),
             "description": "Enterprise plan - monthly"},
        ],
        "paymentMethod": {"type": "bank_transfer", "last4": "3141", "brand": "ACH"},
        "disputes": [],
    },
}

MOCK_ORDERS = {
    "ORD-1001": {
        "orderId": "ORD-1001", "customerId": "CUST-001", "status": "delivered",
        "orderedAt": days_ago(14), "deliveredAt": days_ago(10),
        "items": [{"sku": "SKU-HEADPHONES", "name": "Wireless Headphones", "price": 129.99,
                   "quantity": 1, "finalSale": False}],
    },
    "ORD-1002": {
        "orderId": "ORD-1002", "customerId": "CUST-001", "status": "delivered",
        "orderedAt": days_ago(50), "deliveredAt": days_ago(45),
        "items": [{"sku": "SKU-KEYBOARD", "name": "Mechanical Keyboard", "price": 89.00,
                   "quantity": 1, "finalSale": False}],
    },
    "ORD-1003": {
        "orderId": "ORD-1003", "customerId": "CUST-001", "status": "delivered",
        "orderedAt": days_ago(8), "deliveredAt": days_ago(5),
        "items": [
            {"sku": "SKU-LAPTOP", "name": "Laptop Pro 16", "price": 2399.00,
             "quantity": 1, "finalSale": False},
            {"sku": "SKU-SLEEVE", "name": "Laptop Sleeve", "price": 39.00,
             "quantity": 1, "finalSale": False},
        ],
    },
    "ORD-1004": {
        "orderId": "ORD-1004", "customerId": "CUST-001", "status": "in_transit",
        "orderedAt": days_ago(2), "deliveredAt": None,
        "items": [{"sku": "SKU-MONITOR", "name": "27in Monitor", "price": 349.00,
                   "quantity": 1, "finalSale": False}],
    },
    "ORD-2001": {
        "orderId": "ORD-2001", "customerId": "CUST-002", "status": "delivered",
        "orderedAt": days_ago(6), "deliveredAt": days_ago(3),
        "items": [{"sku": "SKU-GIFTCARD", "name": "Gift Card", "price": 50.00,
                   "quantity": 1, "finalSale": True}],
    },
    "ORD-3001": {
        "orderId": "ORD-3001", "customerId": "CUST-003", "status": "delivered",
        "orderedAt": days_ago(15), "deliveredAt": days_ago(12),
        "items": [{"sku": "SKU-LAMP", "name": "Desk Lamp", "price": 45.00,
                   "quantity": 1, "finalSale": False}],
    },
    "ORD-3002": {
        "orderId": "ORD-3002", "customerId": "CUST-003", "status": "delivered",
        "orderedAt": days_ago(24), "deliveredAt": days_ago(20),
        "items": [
            {"sku": "SKU-HUB", "name": "USB-C Hub", "price": 59.00, "quantity": 1, "finalSale": False},
            {"sku": "SKU-HDMI", "name": "HDMI Cable", "price": 15.00, "quantity": 1, "finalSale": False},
        ],
    },
    "ORD-4001": {
        "orderId": "ORD-4001", "customerId": "CUST-004", "status": "delivered",
        "orderedAt": days_ago(28), "deliveredAt": days_ago(25),
        "items": [{"sku": "SKU-SHOES", "name": "Running Shoes", "price": 120.00,
                   "quantity": 1, "finalSale": False}],
    },
    "ORD-4002": {
        "orderId": "ORD-4002", "customerId": "CUST-004", "status": "delivered",
        "orderedAt": days_ago(4), "deliveredAt": days_ago(2),
        "items": [{"sku": "SKU-BOTTLE", "name": "Water Bottle (blue)", "price": 18.00,
                   "quantity": 1, "finalSale": False}],
    },
    "ORD-5001": {
        "orderId": "ORD-5001", "customerId": "CUST-005", "status": "delivered",
        "orderedAt": days_ago(10), "deliveredAt": days_ago(7),
        "items": [{"sku": "SKU-CHAIR", "name": "Ergonomic Office Chair", "price": 640.00,
                   "quantity": 1, "finalSale": False}],
    },
    "ORD-5002": {
        "orderId": "ORD-5002", "customerId": "CUST-005", "status": "delivered",
        "orderedAt": days_ago(43), "deliveredAt": days_ago(40),
        "items": [{"sku": "SKU-MOUSE", "name": "Wireless Mouse", "price": 35.00,
                   "quantity": 1, "finalSale": False}],
    },
}

# Created during runs; cleared by reset() (tests do this between cases).
RETURNS: dict = {}           # (orderId, sku) -> return record
NEW_DISPUTES: dict = {}      # invoiceId -> dispute record
INVOICE_REFUNDS: dict = {}   # invoiceId -> refund record


def reset() -> None:
    RETURNS.clear()
    NEW_DISPUTES.clear()
    INVOICE_REFUNDS.clear()


def find_customer_by_email(email: str):
    email = email.strip().lower()
    return next((a for a in MOCK_ACCOUNTS.values() if a["email"] == email), None)


def find_invoice(customer_id: str, invoice_id: str):
    billing = MOCK_BILLING.get(customer_id)
    if not billing:
        return None
    return next((i for i in billing["invoices"] if i["invoiceId"] == invoice_id), None)


def find_item(order: dict, sku: str):
    return next((i for i in order["items"] if i["sku"] == sku), None)


def open_dispute_for(customer_id: str, invoice_id: str):
    if invoice_id in NEW_DISPUTES:
        return NEW_DISPUTES[invoice_id]
    billing = MOCK_BILLING.get(customer_id) or {}
    return next(
        (d for d in billing.get("disputes", [])
         if d.get("invoiceId") == invoice_id and d["status"] == "open"),
        None,
    )
