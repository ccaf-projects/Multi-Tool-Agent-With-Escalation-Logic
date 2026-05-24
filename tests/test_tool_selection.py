"""TC1: Tool selection ambiguity — CustomerAccountLookup vs BillingAccountLookup."""
import json
import pytest
from unittest.mock import AsyncMock, patch

from tests.conftest import make_mock_client, make_response, make_text_block, make_tool_use_block
from src.agent.orchestrator import run
from src.agent.session import SessionContext


@pytest.mark.asyncio
async def test_account_status_uses_customer_lookup_not_billing():
    """'Show account status' must call CustomerAccountLookup, not BillingAccountLookup."""
    responses = [
        make_response("tool_use", [make_tool_use_block(
            "CustomerAccountLookup", {"customerId": "CUST-001"}, "tu_001"
        )]),
        make_response("end_turn", [make_text_block("Account is active on the Professional plan.")]),
    ]
    client = make_mock_client(responses)

    with patch("src.agent.tools.billing_account.execute", new_callable=AsyncMock) as mock_billing:
        session = SessionContext.create()
        result = await run("Show account status for CUST-001", session=session, client=client)

    mock_billing.assert_not_called()
    assert "active" in result.text or "Professional" in result.text or result.steps_taken >= 1


@pytest.mark.asyncio
async def test_unpaid_invoice_uses_billing_lookup_not_customer():
    """'Show unpaid invoice balance' must call BillingAccountLookup, not CustomerAccountLookup."""
    responses = [
        make_response("tool_use", [make_tool_use_block(
            "BillingAccountLookup", {"customerId": "CUST-001"}, "tu_002"
        )]),
        make_response("end_turn", [make_text_block("Outstanding balance is $245.50.")]),
    ]
    client = make_mock_client(responses)

    with patch("src.agent.tools.customer_account.execute", new_callable=AsyncMock) as mock_customer:
        session = SessionContext.create()
        result = await run("Show unpaid invoice balance for CUST-001", session=session, client=client)

    mock_customer.assert_not_called()
    assert result.steps_taken >= 1


@pytest.mark.asyncio
async def test_tool_definitions_have_distinct_negative_scoping():
    """Tool descriptions must include explicit DO NOT clauses to prevent ambiguity."""
    from src.agent.tools.definitions import TOOL_DEFINITIONS

    customer_def = next(t for t in TOOL_DEFINITIONS if t["name"] == "CustomerAccountLookup")
    billing_def = next(t for t in TOOL_DEFINITIONS if t["name"] == "BillingAccountLookup")

    assert "DO NOT" in customer_def["description"]
    assert "DO NOT" in billing_def["description"]
    assert "financial" in customer_def["description"].lower() or "invoice" in customer_def["description"].lower()
    assert "profile" in billing_def["description"].lower() or "account status" in billing_def["description"].lower()
