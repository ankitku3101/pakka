"""Arguments and results of the tools the gate-approved execute node runs."""

from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, model_validator

from pakka.contracts.order import Fulfillment
from pakka.contracts.policy import EscalationReason

# [0-9], not \d: \d also matches Devanagari digits from Hindi speech-to-text
OrderNumber = Annotated[
    str, Field(pattern=r"^[0-9]+$", description='Digits only: "1001"')
]


class GetOrderStatusArgs(BaseModel):
    number: OrderNumber
    phone_last4: str = Field(pattern=r"^[0-9]{4}$")


class OrderNumberArgs(BaseModel):
    number: OrderNumber


class OrderStatus(BaseModel):
    """What the agent may say about an order: no phone number, no address."""

    number: str
    created_at: datetime
    financial_status: str | None
    fulfillment_status: str
    deliveries: list[Fulfillment]
    cash_on_delivery: bool
    total_paise: int


class ReturnRequestArgs(BaseModel):
    number: OrderNumber
    reason: str = Field(min_length=1, max_length=500)


class UpdateAddressArgs(BaseModel):
    """Only the parts the caller changed; the rest of the address is kept."""

    number: OrderNumber
    address1: str | None = Field(default=None, min_length=1, max_length=200)
    address2: str | None = Field(default=None, max_length=200)
    city: str | None = Field(default=None, min_length=1, max_length=100)
    province_code: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    zip: str | None = Field(default=None, pattern=r"^[1-9][0-9]{5}$")  # Indian PIN code

    @model_validator(mode="after")
    def something_changes(self) -> Self:
        if not self.model_dump(exclude={"number"}, exclude_none=True):
            raise ValueError("no address field to change")
        return self


CodOutcome = Literal["confirmed", "address-changed", "cancelled", "suspicious"]


class CodOutcomeArgs(BaseModel):
    number: OrderNumber
    outcome: CodOutcome


class OrderUpdated(BaseModel):
    number: str
    tags: list[str]


class QuestionArgs(BaseModel):
    question: str = Field(min_length=1, max_length=500)


class EscalateArgs(BaseModel):
    reason: EscalationReason
    summary: str = Field(min_length=1, max_length=2000)


class Ticket(BaseModel):
    id: int
