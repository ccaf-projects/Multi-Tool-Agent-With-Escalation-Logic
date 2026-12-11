import uuid
from datetime import datetime, timezone

from ..models.tool_inputs import ReturnRequestInput
from .mock_data import MOCK_ORDERS, RETURNS, find_item


def _error(category: str, description: str) -> dict:
    return {"success": False, "error": {"errorCategory": category, "isRetryable": False,
                                        "description": description}}


async def execute(input_data: ReturnRequestInput) -> dict:
    """Create a return (RMA). Policy limits are enforced before this runs, by the interceptor."""
    order = MOCK_ORDERS.get(input_data.orderId)
    if not order:
        return _error("validation", f"No order found with orderId: {input_data.orderId}")
    if order["customerId"] != input_data.customerId:
        return _error("permission",
                      f"Order {input_data.orderId} does not belong to customer {input_data.customerId}")
    item = find_item(order, input_data.sku)
    if not item:
        skus = ", ".join(i["sku"] for i in order["items"])
        return _error("validation", f"SKU {input_data.sku} is not in order {input_data.orderId}. "
                                    f"Items in this order: {skus}")
    if order["status"] != "delivered":
        return _error("validation", f"Order {input_data.orderId} is {order['status']}; "
                                    "only delivered orders can be returned")
    if (input_data.orderId, input_data.sku) in RETURNS:
        existing = RETURNS[(input_data.orderId, input_data.sku)]
        return _error("validation", f"A return already exists for this item: {existing['returnId']}")

    record = {
        "returnId": f"RMA-{uuid.uuid4().hex[:8].upper()}",
        "orderId": input_data.orderId,
        "sku": input_data.sku,
        "reason": input_data.reason,
        "resolution": input_data.resolution,
        "refundAmount": item["price"] if input_data.resolution == "refund" else 0.0,
        "refundTo": "original payment method" if input_data.resolution == "refund" else None,
        "status": "label_issued",
        "createdAt": datetime.now(timezone.utc).isoformat(),
    }
    RETURNS[(input_data.orderId, input_data.sku)] = record
    return {"success": True, "return": record}
