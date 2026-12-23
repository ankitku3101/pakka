import re
from datetime import datetime

from pakka.contracts.order import Order
from pakka.contracts.policy import Decision
from pakka.contracts.tools import (
    DeliveryStatus,
    GetOrderStatusArgs,
    OrderNumberArgs,
    OrderStatus,
)
from pakka.policy.rules import return_eligibility
from pakka.stores.orders import OrderStore

COD_GATEWAY = "Cash on Delivery (COD)"


def find_order(store: OrderStore, number: str) -> Order:
    order = store.get_order(number)
    if order is None:
        raise LookupError(f"order {number} not found")
    return order


def phone_matches(phone: str | None, last4: str) -> bool:
    return phone is not None and re.sub(r"\D", "", phone)[-4:] == last4


def get_order_status(store: OrderStore, args: GetOrderStatusArgs) -> OrderStatus | None:
    """None when there is no such order or the phone doesn't match: never say which."""
    order = store.get_order(args.number)
    if order is None:
        return None
    address = order.shipping_address
    phones = [order.phone, address.phone if address else None]
    if not any(phone_matches(p, args.phone_last4) for p in phones):
        return None
    return OrderStatus(
        number=order.number,
        created_at=order.created_at,
        financial_status=order.financial_status,
        fulfillment_status=order.fulfillment_status,
        deliveries=[DeliveryStatus(**f.model_dump()) for f in order.fulfillments],
        cash_on_delivery=COD_GATEWAY in order.payment_gateways,
        total_paise=order.total_paise,
    )


def check_return_eligibility(
    store: OrderStore, args: OrderNumberArgs, now: datetime
) -> Decision:
    return return_eligibility(find_order(store, args.number), now)
