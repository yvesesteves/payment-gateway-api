import enum
import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Numeric, DateTime, Text
from app.database import Base


class PaymentStatus(str, enum.Enum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    PAID = "PAID"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    out_trade_no = Column(String(64), unique=True, index=True, nullable=False)
    trade_no = Column(String(64), unique=True, index=True, nullable=True)
    amount = Column(Numeric(12, 2), nullable=False)
    currency = Column(String(3), nullable=False, default="BRL")
    method = Column(String(32), nullable=False)
    subject = Column(String(128), nullable=False)
    content = Column(String(255), nullable=False)
    status = Column(String(20), nullable=False, default=PaymentStatus.PENDING.value)

    customer_name = Column(String(120), nullable=False)
    customer_email = Column(String(120), nullable=False)
    customer_document = Column(String(20), nullable=False)

    pay_url = Column(Text, nullable=True)
    qr_code = Column(Text, nullable=True)
    gateway_response = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)

    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )