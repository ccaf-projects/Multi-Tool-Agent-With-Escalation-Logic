TOOL_DEFINITIONS = [
    {
        "name": "CustomerAccountLookup",
        "description": (
            "Use ONLY to retrieve non-financial customer profile and account metadata: "
            "account status (active/suspended/closed), subscription plan name, account tier, "
            "account owner details, account creation date, and the reason for any suspension. "
            "DO NOT use this tool for anything financial. It cannot access invoices, balances, "
            "payment methods, billing disputes, charges, refunds, or any monetary information. "
            "Use when the user asks about: 'account status', 'what plan am I on', "
            "'who owns this account', 'is my account active', 'subscription details'."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "customerId": {
                    "type": "string",
                    "description": "The customer's unique identifier",
                }
            },
            "required": ["customerId"],
        },
    },
    {
        "name": "BillingAccountLookup",
        "description": (
            "Use ONLY to retrieve financial and billing information: outstanding balances, "
            "invoice history, payment method details (masked), billing disputes, charges, "
            "credits, and refunds. "
            "DO NOT use this tool for non-financial account information. It cannot access "
            "customer profile data, subscription plan names, account status, or account owner details. "
            "Use when the user asks about: 'my bill', 'outstanding balance', 'invoice', "
            "'payment method', 'billing dispute', 'how much do I owe', 'charges', 'refund'."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "customerId": {
                    "type": "string",
                    "description": "The customer's unique identifier",
                }
            },
            "required": ["customerId"],
        },
    },
    {
        "name": "PaymentExecutionTool",
        "description": (
            "Execute a payment or funds transfer action. Use ONLY when the user explicitly "
            "requests to make a payment, send money, or transfer funds. "
            "Requires: customerId, amount (positive number), currency (3-character ISO 4217 code "
            "such as USD, EUR, GBP), and destination (recipient account or vendor ID). "
            "Payments exceeding the automated approval threshold will be intercepted and escalated "
            "before execution — do not attempt to work around this policy."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "customerId": {"type": "string"},
                "amount": {"type": "number", "minimum": 0.01},
                "currency": {"type": "string", "minLength": 3, "maxLength": 3},
                "destination": {"type": "string"},
            },
            "required": ["customerId", "amount", "currency", "destination"],
        },
    },
    {
        "name": "CaseEscalationTool",
        "description": (
            "Hand a case to a human specialist and get a traceable ticket ID. Use when: the "
            "customer asks for a human; the customer asks for an exception to a policy denial; "
            "the request needs an action no other tool can take (account reactivation, closure, "
            "ownership or contact changes, plan changes); the records conflict with what the "
            "customer says and you cannot resolve it; or there are signs of fraud, account "
            "compromise, or legal threats. DO NOT use it for payments, returns or disputes that "
            "the system already escalated: those results already contain a ticket. "
            "Write `reason` and `context` so a specialist can act without re-asking the "
            "customer: what the customer wants, what you checked and found, and what you "
            "recommend."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "category": {
                    "type": "string",
                    "enum": [
                        "payment", "return", "billing_dispute", "account", "account_security",
                        "policy_exception", "customer_request", "other",
                    ],
                    "description": "account_security for suspected compromise or fraud (CRITICAL priority)",
                },
                "reason": {"type": "string", "description": "Why a human is needed, in one or two sentences"},
                "customerId": {"type": "string"},
                "requestedAction": {"type": "string", "description": "What the customer wants done"},
                "context": {
                    "type": "object",
                    "description": (
                        "Facts for the specialist, e.g. {\"checked\": [...], \"findings\": ..., "
                        "\"orderId\"/\"invoiceId\": ..., \"amount\": ..., \"recommendation\": ...}"
                    ),
                },
            },
            "required": ["category", "reason", "customerId", "requestedAction", "context"],
        },
    },
    {
        "name": "OrderLookup",
        "description": (
            "Use to retrieve a customer's product orders: order IDs, items (SKU, name, price, "
            "final-sale flag), order and delivery dates, shipping status, and the return status of "
            "each item. Omit orderId to list all of the customer's orders, newest first; use this "
            "to find which order the customer means. "
            "DO NOT use for subscription invoices, balances or charges (use BillingAccountLookup) "
            "or for account profile data (use CustomerAccountLookup)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "customerId": {"type": "string"},
                "orderId": {"type": "string", "description": "Optional. A specific order to fetch."},
            },
            "required": ["customerId"],
        },
    },
    {
        "name": "ReturnRequestTool",
        "description": (
            "Create a return for one delivered item and issue a return label. Use ONLY after you "
            "have identified exactly one order and one SKU (from OrderLookup) and the customer has "
            "said whether they want a refund or a replacement. If the customer has several orders "
            "or items that could match, ask which one; do not guess. "
            "Policy is enforced automatically: final-sale items and items delivered more than 30 "
            "days ago are refused, and refunds over $500 are escalated for approval. "
            "DO NOT use for subscription charges (use BillingDisputeTool)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "customerId": {"type": "string"},
                "orderId": {"type": "string"},
                "sku": {"type": "string"},
                "reason": {
                    "type": "string",
                    "enum": ["damaged", "defective", "wrong_item", "not_as_described",
                             "no_longer_needed", "other"],
                },
                "resolution": {"type": "string", "enum": ["refund", "replacement"]},
            },
            "required": ["customerId", "orderId", "sku", "reason", "resolution"],
        },
    },
    {
        "name": "BillingDisputeTool",
        "description": (
            "Open a dispute on one subscription invoice, with a provisional credit. Use ONLY after "
            "you have identified the specific invoice (from BillingAccountLookup) and the amount "
            "in question. A dispute covers at most the invoice amount, and an invoice can have only "
            "one open dispute. Use reason 'unrecognized_charge' only when the customer says they "
            "did not authorise the charge: it is routed to the security team. "
            "Policy is enforced automatically: invoices older than 120 days are refused, and "
            "disputes over $100 are escalated to the billing team. "
            "DO NOT use for product returns (use ReturnRequestTool)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "customerId": {"type": "string"},
                "invoiceId": {"type": "string"},
                "disputedAmount": {"type": "number", "minimum": 0.01},
                "reason": {
                    "type": "string",
                    "enum": ["duplicate_charge", "incorrect_amount", "unrecognized_charge",
                             "service_not_received", "cancelled_but_charged", "other"],
                },
                "description": {"type": "string", "description": "The customer's account of the problem"},
            },
            "required": ["customerId", "invoiceId", "disputedAmount", "reason", "description"],
        },
    },
]
