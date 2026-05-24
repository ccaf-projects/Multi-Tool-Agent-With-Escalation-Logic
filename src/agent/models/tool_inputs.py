from pydantic import BaseModel, Field


class CustomerAccountLookupInput(BaseModel):
    customerId: str = Field(min_length=1, description="The customer's unique identifier")


class BillingAccountLookupInput(BaseModel):
    customerId: str = Field(min_length=1, description="The customer's unique identifier")


class PaymentExecutionInput(BaseModel):
    customerId: str = Field(min_length=1)
    amount: float = Field(gt=0, description="Payment amount, must be positive")
    currency: str = Field(min_length=3, max_length=3, description="ISO 4217 3-char currency code")
    destination: str = Field(min_length=1, description="Payment destination account or vendor")


class CaseEscalationInput(BaseModel):
    reason: str = Field(min_length=1)
    customerId: str = Field(min_length=1)
    requestedAction: str = Field(min_length=1)
    context: dict = Field(default_factory=dict)


INPUT_MODELS = {
    "CustomerAccountLookup": CustomerAccountLookupInput,
    "BillingAccountLookup": BillingAccountLookupInput,
    "PaymentExecutionTool": PaymentExecutionInput,
    "CaseEscalationTool": CaseEscalationInput,
}


def validate_tool_input(tool_name: str, raw_input: dict):
    model_class = INPUT_MODELS.get(tool_name)
    if model_class is None:
        raise ValueError(f"Unknown tool: {tool_name}")
    return model_class(**raw_input)
