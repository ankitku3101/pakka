import re
from datetime import datetime

from pakka.contracts.order import Address, Order
from pakka.contracts.policy import Decision
from pakka.contracts.tools import (
    CodOutcomeArgs,
    GetOrderStatusArgs,
    OrderNumberArgs,
    OrderStatus,
    OrderUpdated,
    ReturnRequestArgs,
    UpdateAddressArgs,
)
from pakka.policy.rules import in_ist, return_eligibility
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
    # IST, because the reply reads these out as they are and Shopify gives UTC
    deliveries = [
        f.model_copy(
            update={
                "estimated_delivery_at": f.estimated_delivery_at
                and in_ist(f.estimated_delivery_at),
                "delivered_at": f.delivered_at and in_ist(f.delivered_at),
            }
        )
        for f in order.fulfillments
    ]
    return OrderStatus(
        number=order.number,
        created_at=in_ist(order.created_at),
        financial_status=order.financial_status,
        fulfillment_status=order.fulfillment_status,
        deliveries=deliveries,
        cash_on_delivery=COD_GATEWAY in order.payment_gateways,
        total_paise=order.total_paise,
    )


def check_return_eligibility(
    store: OrderStore, args: OrderNumberArgs, now: datetime
) -> Decision:
    return return_eligibility(find_order(store, args.number), now)


def tag_and_note(store: OrderStore, number: str, tag: str, note: str) -> OrderUpdated:
    order = find_order(store, number)
    # tag first: it is idempotent, so a retry after a failed note never double-writes
    store.add_tag(order.id, tag)
    noted = store.add_note(order.id, note)
    return OrderUpdated(number=noted.number, tags=noted.tags)


def create_return_request(store: OrderStore, args: ReturnRequestArgs) -> OrderUpdated:
    return tag_and_note(
        store,
        args.number,
        "pakka:return-requested",
        f"Pakka: return requested. Reason: {args.reason}",
    )


def update_address(store: OrderStore, args: UpdateAddressArgs) -> OrderUpdated:
    order = find_order(store, args.number)
    changes = args.model_dump(exclude={"number"}, exclude_none=True)
    old = order.shipping_address or Address(country_code="IN")
    updated = store.update_address(order.id, old.model_copy(update=changes))
    return OrderUpdated(number=updated.number, tags=updated.tags)


def set_cod_outcome(store: OrderStore, args: CodOutcomeArgs) -> OrderUpdated:
    return tag_and_note(
        store,
        args.number,
        f"pakka:{args.outcome}",
        f"Pakka: COD confirmation call outcome: {args.outcome}",
    )
