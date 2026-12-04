from datetime import datetime
from decimal import Decimal
from typing import Optional
from pydantic import BaseModel, EmailStr, Field


class CustomerSchema(BaseModel):
    name: str = Field(..., min_length=2, max_length=120, examples=["Yves Yan"])
    email: EmailStr = Field(..., examples=["yves@example.com"])
    phone: str = Field(..., min_length=8, max_length=20, examples=["+5534999999999"])
    document_type: str = Field(default="CPF", examples=["CPF"])
    document_number: str = Field(..., min_length=11, max_length=18, examples=["12345678909"])


class AddressSchema(BaseModel):
    zip_code: str = Field(..., min_length=8, max_length=10, examples=["38400000"])
    state: str = Field(..., min_length=2, max_length=50, examples=["MG"])
    city: str = Field(..., min_length=2, max_length=80, examples=["Uberlandia"])
    street: str = Field(..., min_length=2, max_length=120, examples=["Av. Joao Naves de Avila"])
    street_number: str = Field(..., min_length=1, max_length=20, examples=["2121"])
    neighborhood: Optional[str] = Field(default="Santa Monica", max_length=80)


class PaymentCreateRequest(BaseModel):
    amount: Decimal = Field(..., gt=0, le=9999999999.99, examples=[49.90])
    currency: str = Field(default="BRL", min_length=3, max_length=3, examples=["BRL"])
    method: str = Field(default="PIX", examples=["PIX"])
    subject: str = Field(..., min_length=2, max_length=128, examples=["Ingresso Evento Tech"])
    content: str = Field(..., min_length=2, max_length=255, examples=["Acesso VIP Conferencia 2026"])
    buyer_id: str = Field(..., min_length=1, max_length=64, examples=["user_98765"])
    customer: CustomerSchema
    address: AddressSchema


class PaymentResponse(BaseModel):
    id: str
    out_trade_no: str
    trade_no: Optional[str] = None
    amount: Decimal
    currency: str
    method: str
    subject: str
    status: str
    customer_name: str
    customer_email: str
    pay_url: Optional[str] = None
    qr_code: Optional[str] = None
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class PagsmileWebhookPayload(BaseModel):
    out_trade_no: str = Field(..., examples=["ORD-1234567890AB"])
    trade_no: str = Field(..., examples=["PSM202612030001"])
    trade_status: str = Field(..., examples=["SUCCESS"])