from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator


class CustomerAccountLookupInput(BaseModel):
    customerId: str = Field(min_length=1, description="The customer's unique identifier")


class BillingAccountLookupInput(BaseModel):
    customerId: str = Field(min_length=1, description="The customer's unique identifier")


class PaymentExecutionInput(BaseModel):
    customerId: str = Field(min_length=1)
    amount: float = Field(gt=0, description="Payment amount, must be positive")
    currency: str = Field(min_length=3, max_length=3, description="ISO 4217 3-char currency code")
    destination: str = Field(min_length=1, description="Payment destination account or vendor")


EscalationCategory = Literal[
    "payment", "return", "billing_dispute", "account", "account_security",
    "policy_exception", "customer_request", "other",
]


class CaseEscalationInput(BaseModel):
    reason: str = Field(min_length=1)
    customerId: str = Field(min_length=1)
    requestedAction: str = Field(min_length=1)
    context: dict = Field(default_factory=dict)
    category: EscalationCategory = "other"


class OrderLookupInput(BaseModel):
    customerId: str = Field(min_length=1)
    orderId: Optional[str] = Field(default=None, min_length=1)


ReturnReason = Literal[
    "damaged", "defective", "wrong_item", "not_as_described", "no_longer_needed", "other",
]


class ReturnRequestInput(BaseModel):
    customerId: str = Field(min_length=1)
    orderId: str = Field(min_length=1)
    sku: str = Field(min_length=1)
    reason: ReturnReason
    resolution: Literal["refund", "replacement"]


DisputeReason = Literal[
    "duplicate_charge", "incorrect_amount", "unrecognized_charge",
    "service_not_received", "cancelled_but_charged", "other",
]


class BillingDisputeInput(BaseModel):
    customerId: str = Field(min_length=1)
    invoiceId: str = Field(min_length=1)
    disputedAmount: float = Field(gt=0)
    reason: DisputeReason
    description: str = Field(min_length=1)


# --- Backend MCP tools (Agent SDK agent) ------------------------------------

class GetCustomerInput(BaseModel):
    customer_id: Optional[str] = Field(default=None, min_length=1)
    email: Optional[str] = Field(default=None, min_length=3)

    @model_validator(mode="after")
    def _one_identifier(self):
        if not self.customer_id and not self.email:
            raise ValueError("Provide customer_id or email")
        return self


class LookupOrderInput(BaseModel):
    customer_id: str = Field(min_length=1)
    order_id: Optional[str] = Field(default=None, min_length=1)


_ORDER_REASONS = set(ReturnReason.__args__)
_CHARGE_REASONS = set(DisputeReason.__args__)


class ProcessRefundInput(BaseModel):
    customer_id: str = Field(min_length=1)
    order_id: Optional[str] = Field(default=None, min_length=1)
    sku: Optional[str] = Field(default=None, min_length=1)
    invoice_id: Optional[str] = Field(default=None, min_length=1)
    amount: Optional[float] = Field(default=None, gt=0)
    reason: Literal[ReturnReason, DisputeReason]
    description: str = Field(min_length=1)

    @model_validator(mode="after")
    def _one_target(self):
        if bool(self.order_id) == bool(self.invoice_id):
            raise ValueError("Provide exactly one of order_id (product refund) or invoice_id (charge refund)")
        if self.order_id:
            if not self.sku:
                raise ValueError("sku is required with order_id")
            if self.reason not in _ORDER_REASONS:
                raise ValueError(f"reason for an order refund must be one of {sorted(_ORDER_REASONS)}")
        else:
            if self.amount is None:
                raise ValueError("amount is required with invoice_id")
            if self.reason not in _CHARGE_REASONS:
                raise ValueError(f"reason for a charge refund must be one of {sorted(_CHARGE_REASONS)}")
        return self

    @property
    def target(self) -> str:
        return "order" if self.order_id else "invoice"


class EscalateToHumanInput(BaseModel):
    customer_id: Optional[str] = Field(default=None, min_length=1)
    category: EscalationCategory
    reason: str = Field(min_length=1)
    requested_action: str = Field(min_length=1)
    context: dict = Field(default_factory=dict)


INPUT_MODELS = {
    "CustomerAccountLookup": CustomerAccountLookupInput,
    "BillingAccountLookup": BillingAccountLookupInput,
    "PaymentExecutionTool": PaymentExecutionInput,
    "CaseEscalationTool": CaseEscalationInput,
    "OrderLookup": OrderLookupInput,
    "ReturnRequestTool": ReturnRequestInput,
    "BillingDisputeTool": BillingDisputeInput,
    "get_customer": GetCustomerInput,
    "lookup_order": LookupOrderInput,
    "process_refund": ProcessRefundInput,
    "escalate_to_human": EscalateToHumanInput,
}


def validate_tool_input(tool_name: str, raw_input: dict):
    model_class = INPUT_MODELS.get(tool_name)
    if model_class is None:
        raise ValueError(f"Unknown tool: {tool_name}")
    return model_class(**raw_input)
