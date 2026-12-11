"""Agent SDK agent: the backend MCP server (get_customer, lookup_order,
process_refund, escalate_to_human), the PreToolUse guard hook, and options.

Handlers and the hook are called directly, so no Claude Code CLI or API
credentials are needed.
"""
import json
from unittest.mock import AsyncMock, patch

import pytest

pytest.importorskip("claude_agent_sdk")

from src.agent.error_handler import TransientError
from src.agent.sdk import build_options
from src.agent.sdk.hooks import GUARDED_MATCHER, make_guard_hook
from src.agent.sdk.tools import ALLOWED_TOOLS, build_backend_tools, mcp_tool_name
from src.agent.session import SessionContext
from src.agent.tools import mock_data


def _tools(session, telemetry=None):
    return {t.name: t for t in build_backend_tools(session, telemetry if telemetry is not None else [])}


def _payload(result):
    return json.loads(result["content"][0]["text"])


def _verified(*customer_ids):
    session = SessionContext.create()
    session.verified_customers.update(customer_ids)
    return session


async def _guard(session, tool, tool_input, telemetry=None):
    hook = make_guard_hook(session, telemetry if telemetry is not None else [])
    return await hook({"hook_event_name": "PreToolUse", "tool_name": mcp_tool_name(tool),
                       "tool_input": tool_input, "tool_use_id": "tu_1"}, "tu_1", None)


def _denial(out):
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"
    return json.loads(out["hookSpecificOutput"]["permissionDecisionReason"])


def _order_refund(order="ORD-1001", sku="SKU-HEADPHONES", **extra):
    return {"customer_id": "CUST-001", "order_id": order, "sku": sku, "reason": "defective",
            "description": "Stopped working", **extra}


def _charge_refund(invoice="INV-2024-002", amount=45.50, reason="incorrect_amount", **extra):
    return {"customer_id": "CUST-001", "invoice_id": invoice, "amount": amount, "reason": reason,
            "description": "Charged more than expected", **extra}


# --- options -----------------------------------------------------------------

def test_options_expose_exactly_the_four_backend_tools():
    opts = build_options(SessionContext.create(), [])
    assert opts.allowed_tools == ALLOWED_TOOLS == [
        "mcp__backend__get_customer", "mcp__backend__lookup_order",
        "mcp__backend__process_refund", "mcp__backend__escalate_to_human",
    ]
    assert opts.tools == []
    assert list(opts.mcp_servers) == ["backend"]
    assert opts.strict_mcp_config is True
    assert opts.setting_sources == []
    assert opts.max_turns == 10
    assert opts.hooks["PreToolUse"][0].matcher == GUARDED_MATCHER
    assert opts.hooks["PreToolUse"][0].on_failure == "block"


def test_tools_carry_annotations():
    tools = _tools(SessionContext.create())
    assert tools["get_customer"].annotations.read_only_hint is True
    assert tools["process_refund"].annotations.destructive_hint is True


# --- get_customer ------------------------------------------------------------

@pytest.mark.asyncio
async def test_get_customer_by_id_returns_profile_and_billing_and_verifies():
    session = SessionContext.create()
    result = await _tools(session)["get_customer"].handler({"customer_id": "CUST-001"})
    body = _payload(result)
    assert body["customer"]["plan"] == "Professional"
    assert {i["invoiceId"] for i in body["billing"]["invoices"]} >= {"INV-2024-001", "INV-2024-004"}
    assert session.verified_customers == {"CUST-001"}


@pytest.mark.asyncio
async def test_get_customer_by_email_is_case_insensitive():
    session = SessionContext.create()
    result = await _tools(session)["get_customer"].handler({"email": "Bob.Johnson@Example.com"})
    assert _payload(result)["customer"]["customerId"] == "CUST-002"
    assert "CUST-002" in session.verified_customers


@pytest.mark.asyncio
async def test_get_customer_with_mismatched_id_and_email_reveals_nothing():
    session = SessionContext.create()
    result = await _tools(session)["get_customer"].handler(
        {"customer_id": "CUST-001", "email": "bob.johnson@example.com"}
    )
    body = _payload(result)
    assert result["is_error"] is True
    assert body["error"]["errorCategory"] == "permission"
    assert "customer" not in body
    assert session.verified_customers == set()


@pytest.mark.asyncio
async def test_get_customer_needs_an_identifier():
    result = await _tools(SessionContext.create())["get_customer"].handler({})
    assert _payload(result)["error"]["errorCategory"] == "validation"


@pytest.mark.asyncio
async def test_transient_backend_failure_is_retried():
    ok = {"success": True, "customer": {"customerId": "CUST-001"}}
    mock = AsyncMock(side_effect=[TransientError("CRM timeout"), ok])
    with patch("src.agent.backend.get_customer", mock), \
         patch("src.agent.error_handler.asyncio.sleep", AsyncMock()):
        telemetry = []
        result = await _tools(SessionContext.create(), telemetry)["get_customer"].handler(
            {"customer_id": "CUST-001"}
        )
    assert "is_error" not in result
    assert telemetry[-1].retry_count == 1


# --- prerequisite: get_customer before lookup_order / process_refund ----------

@pytest.mark.asyncio
async def test_lookup_order_is_denied_until_customer_identified():
    denial = _denial(await _guard(SessionContext.create(), "lookup_order", {"customer_id": "CUST-001"}))
    assert denial["error"]["errorCategory"] == "permission"
    assert "get_customer" in denial["error"]["description"]


@pytest.mark.asyncio
async def test_refund_is_denied_until_customer_identified_and_opens_no_ticket():
    session = SessionContext.create()
    # Would otherwise escalate (laptop refund > $500): the prerequisite must win.
    _denial(await _guard(session, "process_refund", _order_refund("ORD-1003", "SKU-LAPTOP")))
    assert session.escalations == []


@pytest.mark.asyncio
async def test_identifying_one_customer_does_not_unlock_another():
    session = _verified("CUST-002")
    _denial(await _guard(session, "lookup_order", {"customer_id": "CUST-001"}))


@pytest.mark.asyncio
async def test_full_flow_get_customer_then_lookup_order_is_allowed():
    session = SessionContext.create()
    tools = _tools(session)
    await tools["get_customer"].handler({"email": "jane.smith@example.com"})
    assert await _guard(session, "lookup_order", {"customer_id": "CUST-001"}) == {}
    orders = _payload(await tools["lookup_order"].handler({"customer_id": "CUST-001"}))["orders"]
    assert len(orders) == 4


@pytest.mark.asyncio
async def test_get_customer_and_escalation_are_never_gated():
    session = SessionContext.create()
    assert await _guard(session, "get_customer", {"customer_id": "CUST-001"}) == {}
    assert await _guard(session, "escalate_to_human", {"category": "other"}) == {}


# --- process_refund: product refunds -----------------------------------------

@pytest.mark.asyncio
async def test_order_refund_inside_window_issues_refund_and_return_label():
    session = _verified("CUST-001")
    assert await _guard(session, "process_refund", _order_refund()) == {}
    body = _payload(await _tools(session)["process_refund"].handler(_order_refund()))
    assert body["refund"]["amount"] == 129.99
    assert body["refund"]["returnId"].startswith("RMA-")
    assert body["refund"]["status"] == "awaiting_return"


@pytest.mark.asyncio
async def test_partial_order_refund_uses_given_amount_and_rejects_above_price():
    tools = _tools(_verified("CUST-001"))
    body = _payload(await tools["process_refund"].handler(_order_refund(amount=50)))
    assert body["refund"]["amount"] == 50
    mock_data.reset()
    too_much = await tools["process_refund"].handler(_order_refund(amount=500))
    assert too_much["is_error"] is True


@pytest.mark.asyncio
async def test_order_refund_outside_window_is_refused_without_ticket():
    session = _verified("CUST-001")
    denial = _denial(await _guard(session, "process_refund", _order_refund("ORD-1002", "SKU-KEYBOARD")))
    assert denial["policy"] == "return_window"
    assert denial["exceptionReviewAvailable"] is True
    assert session.escalations == []


@pytest.mark.asyncio
async def test_high_value_order_refund_is_escalated_with_ticket():
    session = _verified("CUST-001")
    telemetry = []
    denial = _denial(await _guard(session, "process_refund", _order_refund("ORD-1003", "SKU-LAPTOP"),
                                  telemetry))
    assert denial["escalation"]["ticket_id"].startswith("ESC-")
    assert session.escalations[0].context["category"] == "return"
    assert telemetry[-1].escalation_triggered is True


@pytest.mark.asyncio
async def test_partial_refund_under_limit_on_expensive_item_is_allowed():
    session = _verified("CUST-001")
    assert await _guard(session, "process_refund", _order_refund("ORD-1003", "SKU-LAPTOP", amount=200)) == {}


# --- process_refund: charge refunds ------------------------------------------

@pytest.mark.asyncio
async def test_small_charge_refund_is_issued_and_shown_on_customer():
    session = _verified("CUST-001")
    tools = _tools(session)
    assert await _guard(session, "process_refund", _charge_refund()) == {}
    body = _payload(await tools["process_refund"].handler(_charge_refund()))
    assert body["refund"]["status"] == "issued"

    customer = _payload(await tools["get_customer"].handler({"customer_id": "CUST-001"}))
    inv = next(i for i in customer["billing"]["invoices"] if i["invoiceId"] == "INV-2024-002")
    assert inv["refunded"] is True

    again = await tools["process_refund"].handler(_charge_refund())
    assert "already refunded" in _payload(again)["error"]["description"]


@pytest.mark.asyncio
async def test_duplicate_charge_refund_over_limit_is_escalated():
    session = _verified("CUST-001")
    denial = _denial(await _guard(session, "process_refund",
                                  _charge_refund("INV-2024-004", 499.00, "duplicate_charge")))
    assert denial["escalation"]["context"]["category"] == "billing_dispute"


@pytest.mark.asyncio
async def test_unrecognized_charge_goes_to_security():
    session = _verified("CUST-001")
    _denial(await _guard(session, "process_refund", _charge_refund(amount=20, reason="unrecognized_charge")))
    assert session.escalations[0].priority == "CRITICAL"


@pytest.mark.asyncio
async def test_old_invoice_refund_is_refused():
    denial = _denial(await _guard(_verified("CUST-001"), "process_refund",
                                  _charge_refund("INV-2023-009", 50)))
    assert denial["policy"] == "dispute_window"


@pytest.mark.asyncio
async def test_invoice_with_open_dispute_cannot_be_refunded():
    tools = _tools(_verified("CUST-002"))
    result = await tools["process_refund"].handler(
        {**_charge_refund("INV-2024-003", 20), "customer_id": "CUST-002"}
    )
    assert "DISP-001" in _payload(result)["error"]["description"]


@pytest.mark.asyncio
@pytest.mark.parametrize("bad", [
    {"customer_id": "CUST-001", "reason": "defective", "description": "x"},                    # no target
    {**_order_refund(), "invoice_id": "INV-2024-002"},                                          # both targets
    {**_order_refund(), "reason": "duplicate_charge"},                                          # wrong reason kind
    {k: v for k, v in _charge_refund().items() if k != "amount"},                               # charge w/o amount
])
async def test_malformed_refund_is_validation_error_not_exception(bad):
    session = _verified("CUST-001")
    assert await _guard(session, "process_refund", bad) == {}  # hook lets the handler report it
    result = await _tools(session)["process_refund"].handler(bad)
    assert _payload(result)["error"]["errorCategory"] == "validation"


# --- escalate_to_human -------------------------------------------------------

@pytest.mark.asyncio
async def test_escalation_records_ticket_and_verification_status():
    session = _verified("CUST-002")
    result = await _tools(session)["escalate_to_human"].handler({
        "customer_id": "CUST-002", "category": "account",
        "reason": "Customer wants suspended account reactivated",
        "requested_action": "Reactivate account",
        "context": {"findings": "Suspended after chargeback on INV-2024-003",
                    "recommendation": "Billing to confirm chargeback outcome"},
    })
    ticket = _payload(result)["ticket"]
    assert ticket["context"]["customerVerified"] is True
    assert ticket["context"]["category"] == "account"
    assert len(session.escalations) == 1


@pytest.mark.asyncio
async def test_escalation_without_identified_customer():
    result = await _tools(SessionContext.create())["escalate_to_human"].handler({
        "category": "customer_request", "reason": "Cannot identify customer",
        "requested_action": "Call back", "context": {},
    })
    ticket = _payload(result)["ticket"]
    assert ticket["customer_id"] == "UNIDENTIFIED"
    assert ticket["context"]["customerVerified"] is False
