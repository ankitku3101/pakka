"""Arguments and results of the tools the gate-approved execute node runs."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field

OrderNumber = Annotated[str, Field(pattern=r"^\d+$", description='Digits only: "1001"')]


class GetOrderStatusArgs(BaseModel):
    number: OrderNumber
    phone_last4: str = Field(pattern=r"^\d{4}$")


class OrderNumberArgs(BaseModel):
    number: OrderNumber


class DeliveryStatus(BaseModel):
    status: str | None
    estimated_delivery_at: datetime | None
    delivered_at: datetime | None


class OrderStatus(BaseModel):
    """What the agent may say about an order: no phone number, no address."""

    number: str
    created_at: datetime
    financial_status: str | None
    fulfillment_status: str
    deliveries: list[DeliveryStatus]
    cash_on_delivery: bool
    total_paise: int
