TOOL_DEFINITIONS = [
    {
        "name": "CustomerAccountLookup",
        "description": (
            "Use ONLY to retrieve non-financial customer profile and account metadata: "
            "account status (active/suspended/closed), subscription plan name, account tier, "
            "account owner details, and account creation date. "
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
            "Escalate a blocked, high-risk, or manual-review operation to the support team. "
            "This tool is called automatically by the system when business rules are violated "
            "(e.g., payment exceeds $10,000). Also use when permission restrictions prevent "
            "completing an operation and human review is required. "
            "Returns a traceable escalation ticket with a unique ticket ID."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "reason": {"type": "string", "description": "Why escalation is required"},
                "customerId": {"type": "string"},
                "requestedAction": {"type": "string", "description": "The action being escalated"},
                "context": {
                    "type": "object",
                    "description": "Additional context (amounts, errors, relevant data)",
                },
            },
            "required": ["reason", "customerId", "requestedAction", "context"],
        },
    },
]
