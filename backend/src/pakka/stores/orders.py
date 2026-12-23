from collections.abc import Iterable
from typing import Protocol

from pakka.contracts.order import Address, Order


def check_number(number: str) -> str:
    """Order numbers are plain digits ("1001"); anything else never reaches a store query."""
    if not number.isascii() or not number.isdigit():
        raise ValueError(f"order number must be digits, got {number!r}")
    return number


class OrderStore(Protocol):
    def get_order(self, number: str) -> Order | None: ...

    def add_tag(self, order_id: str, tag: str) -> Order: ...

    def add_note(self, order_id: str, note: str) -> Order:
        """Appends to the order's note; never overwrites what the merchant wrote."""
        ...

    def update_address(self, order_id: str, address: Address) -> Order:
        """Replaces the whole shipping address; unset fields are cleared."""
        ...


class LocalOrderStore:
    """In-memory OrderStore for tests."""

    def __init__(self, orders: Iterable[Order]) -> None:
        self.orders = {order.id: order for order in orders}

    def get_order(self, number: str) -> Order | None:
        check_number(number)
        return next((o for o in self.orders.values() if o.number == number), None)

    def _update(self, order_id: str, **changes: object) -> Order:
        order = self.orders[order_id].model_copy(update=changes)
        self.orders[order_id] = order
        return order

    def add_tag(self, order_id: str, tag: str) -> Order:
        tags = self.orders[order_id].tags
        return self._update(order_id, tags=tags if tag in tags else [*tags, tag])

    def add_note(self, order_id: str, note: str) -> Order:
        old = self.orders[order_id].note
        return self._update(order_id, note=f"{old}\n{note}" if old else note)

    def update_address(self, order_id: str, address: Address) -> Order:
        return self._update(order_id, shipping_address=address)
