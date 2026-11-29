from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict


class CustomerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    woo_customer_id: int
    email: str | None
    name: str
    phone: str | None
    total_spent: Decimal
    order_count: int
    last_order_at: datetime | None
    segment: str | None
    churn_risk: str | None


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    woo_order_id: int
    customer_id: int | None
    woo_status: str
    crm_status: str
    total: Decimal
    currency: str
    tracking_info: str | None
    woo_modified_at: datetime | None
    created_at: datetime


class CommunicationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    customer_id: int
    order_id: int | None
    subject: str
    body: str
    status: str
    created_by: str
    approved_by: str | None
    created_at: datetime
    sent_at: datetime | None


class CommunicationSendOut(CommunicationOut):
    delivered_to: str
    test_mode: bool


class LoginIn(BaseModel):
    email: str
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    role: str
    store_id: int


class DraftIn(BaseModel):
    customer_id: int
    order_id: int | None = None


class OrderSupportIn(BaseModel):
    query: str
    customer_id: int | None = None
    order_id: int | None = None


class NlQueryIn(BaseModel):
    query: str

