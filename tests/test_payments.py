import os
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.gateway_client import GatewayIntegrationError, PagsmileClient
from app.main import app

SQLALCHEMY_TEST_DATABASE_URL = "sqlite:///./test_payments.db"

engine = create_engine(
    SQLALCHEMY_TEST_DATABASE_URL, connect_args={"check_same_thread": False}
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)


@pytest.fixture(autouse=True)
def setup_and_teardown_db():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)
    engine.dispose()
    if os.path.exists("test_payments.db"):
        os.remove("test_payments.db")


VALID_PAYLOAD = {
    "amount": 99.90,
    "currency": "BRL",
    "method": "PIX",
    "subject": "Curso Python Back-end",
    "content": "Acesso vitalicio ao curso",
    "buyer_id": "buyer_001",
    "customer": {
        "name": "Yves Yan",
        "email": "yves@example.com",
        "phone": "+5534999999999",
        "document_type": "CPF",
        "document_number": "12345678909",
    },
    "address": {
        "zip_code": "38400000",
        "state": "MG",
        "city": "Uberlandia",
        "street": "Av. Joao Naves de Avila",
        "street_number": "2121",
        "neighborhood": "Santa Monica",
    },
}


def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_create_and_get_payment_success():
    create_res = client.post("/api/v1/payments", json=VALID_PAYLOAD)
    assert create_res.status_code == 201
    data = create_res.json()
    assert data["status"] == "PROCESSING"
    assert data["out_trade_no"].startswith("ORD-")
    assert data["qr_code"] is not None

    get_res = client.get(f"/api/v1/payments/{data['id']}")
    assert get_res.status_code == 200
    assert get_res.json()["out_trade_no"] == data["out_trade_no"]


def test_create_payment_invalid_amount_returns_422():
    invalid_payload = {**VALID_PAYLOAD, "amount": -10.0}
    response = client.post("/api/v1/payments", json=invalid_payload)
    assert response.status_code == 422


def test_get_nonexistent_payment_returns_404():
    response = client.get("/api/v1/payments/id-inexistente")
    assert response.status_code == 404


def test_webhook_updates_status_and_is_idempotent():
    create_res = client.post("/api/v1/payments", json=VALID_PAYLOAD)
    payment = create_res.json()

    webhook_payload = {
        "out_trade_no": payment["out_trade_no"],
        "trade_no": payment["trade_no"],
        "trade_status": "SUCCESS",
    }
    first_hook = client.post("/api/v1/webhooks/pagsmile", json=webhook_payload)
    assert first_hook.status_code == 200
    assert first_hook.json()["status"] == "PAID"

    #envio duplicado com status diferente nao deve sobrescrever transacao ja paga
    duplicate_hook = client.post(
        "/api/v1/webhooks/pagsmile",
        json={**webhook_payload, "trade_status": "CANCELLED"},
    )
    assert duplicate_hook.status_code == 200
    assert duplicate_hook.json()["status"] == "PAID"


def test_gateway_error_returns_502_and_persists_failed(monkeypatch):
    async def mock_create_failure(self, out_trade_no, payload):
        raise GatewayIntegrationError("Invalid signature", sub_code="40002")

    monkeypatch.setattr(PagsmileClient, "create_payment", mock_create_failure)

    response = client.post("/api/v1/payments", json=VALID_PAYLOAD)
    assert response.status_code == 502

    list_res = client.get("/api/v1/payments?status=FAILED")
    assert list_res.status_code == 200
    failed_items = list_res.json()
    assert len(failed_items) == 1
    assert failed_items[0]["status"] == "FAILED"
    assert "40002" in failed_items[0]["error_message"]