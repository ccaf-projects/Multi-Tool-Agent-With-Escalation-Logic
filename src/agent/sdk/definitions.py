"""Tool definitions for the backend MCP server.

Descriptions tell Claude when to use each tool and when not to; the
PreToolUse hook enforces ordering and policy regardless.
"""

GET_CUSTOMER = {
    "name": "get_customer",
    "description": (
        "Identify the customer and fetch their record: profile (status, plan, owner, email, "
        "suspension reason) and billing summary (balance, payment method, invoices with dates and "
        "amounts, disputes). Look up by customer_id, email, or both; when both are given they must "
        "belong to the same customer. Call this first in every conversation: lookup_order and "
        "process_refund are refused for a customer until get_customer has returned their record. "
        "Use the billing summary to find the invoice a customer means by 'the double charge' or "
        "'last month's bill'."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "customer_id": {"type": "string", "description": "e.g. CUST-001"},
            "email": {"type": "string", "description": "The email on the account"},
        },
    },
}

LOOKUP_ORDER = {
    "name": "lookup_order",
    "description": (
        "Fetch a customer's product orders: items (SKU, name, price, final-sale flag), order and "
        "delivery dates, shipping status, and each item's return status. Omit order_id to list all "
        "orders, newest first; use that to find which order the customer means. Requires a "
        "customer_id that get_customer has returned. Not for subscription invoices: those are in "
        "get_customer's billing summary."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "customer_id": {"type": "string"},
            "order_id": {"type": "string", "description": "Optional. One specific order."},
        },
        "required": ["customer_id"],
    },
}

PROCESS_REFUND = {
    "name": "process_refund",
    "description": (
        "Refund money to the customer's original payment method. Two kinds:\n"
        "- Product refund: give order_id and sku (from lookup_order). Issues a return label; the "
        "refund completes when the item comes back. amount is optional and defaults to the item "
        "price; give it only for a partial refund the customer agreed to.\n"
        "- Charge refund: give invoice_id and amount (from get_customer's billing summary) for a "
        "wrong, duplicate or unwanted subscription charge.\n"
        "Call it only when the customer has asked for their money back and the order and item, or "
        "the invoice and amount, are each either stated by the customer or the only match in the "
        "records. If several could match, ask; do not guess. "
        "Policy is enforced before the refund runs, and the result says what happened: final-sale "
        "items, items delivered over 30 days ago and invoices over 120 days old are refused; "
        "product refunds over $500 and charge refunds over $100 are escalated to a specialist; "
        "reason 'unrecognized_charge' goes to the security team. Use 'unrecognized_charge' only "
        "when the customer says they did not authorise the charge."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "customer_id": {"type": "string"},
            "order_id": {"type": "string", "description": "Product refund: the order"},
            "sku": {"type": "string", "description": "Product refund: the item in that order"},
            "invoice_id": {"type": "string", "description": "Charge refund: the invoice"},
            "amount": {"type": "number", "minimum": 0.01,
                       "description": "Required for charge refunds; optional for product refunds"},
            "reason": {
                "type": "string",
                "enum": [
                    "damaged", "defective", "wrong_item", "not_as_described", "no_longer_needed",
                    "duplicate_charge", "incorrect_amount", "unrecognized_charge",
                    "service_not_received", "cancelled_but_charged", "other",
                ],
                "description": ("Product refunds: damaged .. no_longer_needed, or other. "
                                "Charge refunds: duplicate_charge .. cancelled_but_charged, or other."),
            },
            "description": {"type": "string", "description": "The customer's account of the problem"},
        },
        "required": ["customer_id", "reason", "description"],
    },
}

ESCALATE_TO_HUMAN = {
    "name": "escalate_to_human",
    "description": (
        "Hand the case to a human specialist and get a ticket ID. Use when the customer asks for a "
        "person; wants an exception to a policy refusal; needs something no tool can do "
        "(reactivating, closing or transferring an account, changing account details or plans, "
        "replacements instead of refunds, chasing a late delivery); when the records contradict the "
        "customer and you cannot resolve it; when the customer cannot be identified; or on signs of "
        "fraud, account compromise, legal threats or chargebacks. Not for refunds that "
        "process_refund already escalated: that result already has a ticket. "
        "Write reason and context so the specialist can act without asking the customer again: "
        "what the customer wants, what you checked and found, relevant IDs and amounts, and your "
        "recommendation."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "customer_id": {"type": "string", "description": "Omit if the customer could not be identified"},
            "category": {
                "type": "string",
                "enum": ["payment", "return", "billing_dispute", "account", "account_security",
                         "policy_exception", "customer_request", "other"],
                "description": "account_security for suspected compromise or fraud (CRITICAL priority)",
            },
            "reason": {"type": "string", "description": "Why a human is needed, in one or two sentences"},
            "requested_action": {"type": "string", "description": "What the customer wants done"},
            "context": {
                "type": "object",
                "description": ('Facts for the specialist, e.g. {"checked": [...], "findings": "...", '
                                '"order_id": "...", "amount": 0, "recommendation": "..."}'),
            },
        },
        "required": ["category", "reason", "requested_action", "context"],
    },
}

BACKEND_TOOL_DEFINITIONS = [GET_CUSTOMER, LOOKUP_ORDER, PROCESS_REFUND, ESCALATE_TO_HUMAN]
