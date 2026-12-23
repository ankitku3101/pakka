from datetime import datetime

from pydantic import BaseModel


class Address(BaseModel):
    first_name: str | None = None
    last_name: str | None = None
    address1: str | None = None
    address2: str | None = None
    city: str | None = None
    province_code: str | None = None
    zip: str | None = None
    country_code: str | None = None
    phone: str | None = None


class Fulfillment(BaseModel):
    status: (
        str | None
    )  # Shopify FulfillmentDisplayStatus, e.g. "IN_TRANSIT", "DELIVERED"
    estimated_delivery_at: datetime | None = None
    delivered_at: datetime | None = None


class Order(BaseModel):
    id: str  # Shopify GID, e.g. "gid://shopify/Order/123"
    number: str  # "1001", without the "#"
    created_at: datetime
    phone: str | None  # order phone, else the shipping address phone
    financial_status: str | None  # Shopify display status, e.g. "PAID", "PENDING"
    fulfillment_status: str  # e.g. "UNFULFILLED", "FULFILLED"
    fulfillments: list[Fulfillment] = []
    payment_gateways: list[str] = []  # e.g. ["Cash on Delivery (COD)"]
    total_paise: int
    tags: list[str] = []
    note: str | None = None
    shipping_address: Address | None = None
