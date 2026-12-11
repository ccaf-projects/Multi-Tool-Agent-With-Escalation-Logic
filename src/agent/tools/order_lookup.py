from ..models.tool_inputs import OrderLookupInput
from .mock_data import MOCK_ORDERS, RETURNS


def _with_returns(order: dict) -> dict:
    items = [
        {**item, "returnStatus": (RETURNS.get((order["orderId"], item["sku"])) or {}).get("status")}
        for item in order["items"]
    ]
    return {**order, "items": items}


def _error(category: str, description: str) -> dict:
    return {"success": False, "error": {"errorCategory": category, "isRetryable": False,
                                        "description": description}}


async def execute(input_data: OrderLookupInput) -> dict:
    if input_data.orderId:
        order = MOCK_ORDERS.get(input_data.orderId)
        if not order:
            return _error("validation", f"No order found with orderId: {input_data.orderId}")
        if order["customerId"] != input_data.customerId:
            return _error("permission",
                          f"Order {input_data.orderId} does not belong to customer {input_data.customerId}")
        return {"success": True, "orders": [_with_returns(order)]}

    orders = [_with_returns(o) for o in MOCK_ORDERS.values() if o["customerId"] == input_data.customerId]
    orders.sort(key=lambda o: o["orderedAt"], reverse=True)
    return {"success": True, "orders": orders}
