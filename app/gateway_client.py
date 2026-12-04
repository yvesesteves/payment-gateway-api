import base64
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional
import httpx
from app.config import settings
from app.schemas import PaymentCreateRequest

logger = logging.getLogger("pagsmile.gateway")


class GatewayIntegrationError(Exception):
    """Exceção customizada para falhas de comunicação ou recusa de negócio da Pagsmile."""

    def __init__(self, message: str, sub_code: Optional[str] = None):
        self.message = message
        self.sub_code = sub_code
        super().__init__(self.message)


class PagsmileClient:
    """Cliente HTTP responsável por traduzir contratos internos para a API Direct Integration da Pagsmile."""

    def __init__(self):
        self.base_url = settings.pagsmile_base_url.rstrip("/")
        self.app_id = settings.pagsmile_app_id
        self.security_key = settings.pagsmile_security_key
        self.mock_mode = settings.pagsmile_mock_mode

    def _build_headers(self) -> Dict[str, str]:
        """Gera o header Authorization no padrão HTTP Basic Base64(app_id:security_key) exigido pela Pagsmile."""
        raw_credentials = f"{self.app_id}:{self.security_key}".encode("utf-8")
        encoded = base64.b64encode(raw_credentials).decode("utf-8")
        return {
            "Authorization": f"Basic {encoded}",
            "Content-Type": "application/json",
        }

    async def create_payment(self, out_trade_no: str, payload: PaymentCreateRequest) -> Dict[str, Any]:
        """Envia uma ordem de pagamento para o endpoint POST /trade/pay da Pagsmile."""
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

        #payload estruturado conforme a especificação oficial Direct Integration (Payin API)
        body = {
            "app_id": self.app_id,
            "timestamp": timestamp,
            "out_trade_no": out_trade_no,
            "method": payload.method,
            "order_currency": payload.currency,
            "order_amount": float(payload.amount),
            "subject": payload.subject,
            "content": payload.content,
            "notify_url": settings.pagsmile_notify_url,
            "buyer_id": payload.buyer_id,
            "region": "BRA",
            "user_ip": "127.0.0.1",
            "customer": {
                "name": payload.customer.name,
                "email": payload.customer.email,
                "phone": payload.customer.phone,
                "identify": {
                    "number": payload.customer.document_number,
                    "type": payload.customer.document_type,
                },
            },
            "address": {
                "zip_code": payload.address.zip_code,
                "state": payload.address.state,
                "city": payload.address.city,
                "street": payload.address.street,
                "street_number": payload.address.street_number,
                "neighborhood": payload.address.neighborhood or "",
            },
        }

        #modo sandbox simulado para execução local quando não há credenciais empresariais cadastradas
        if self.mock_mode:
            fake_trade_no = f"PSM{uuid.uuid4().hex[:14].upper()}"
            logger.info("Sandbox mock ativo: simulando criacao na Pagsmile para out_trade_no=%s", out_trade_no)
            return {
                "code": "10000",
                "msg": "Success",
                "out_trade_no": out_trade_no,
                "trade_no": fake_trade_no,
                "trade_status": "PROCESSING",
                "pay_url": f"https://checkout-testv2.pagsmile.com/checkout?prepay_id={fake_trade_no}",
                "qr_code": f"00020126580014br.gov.bcb.pix0136{uuid.uuid4()}5204000053039865802BR"
                if payload.method.upper() == "PIX"
                else None,
            }

        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.post(
                    f"{self.base_url}/trade/pay",
                    headers=self._build_headers(),
                    json=body,
                )
                data = response.json()
        except httpx.RequestError as exc:
            logger.error("Falha de rede ao conectar na Pagsmile: %s", str(exc))
            raise GatewayIntegrationError(f"Erro de comunicacao com Pagsmile: {str(exc)}")

        #na Pagsmile, o retorno code == "10000" indica operação aceita com sucesso
        if response.status_code >= 400 or data.get("code") != "10000":
            error_msg = data.get("sub_msg") or data.get("msg") or "Falha ao criar pagamento no gateway"
            sub_code = data.get("sub_code") or str(response.status_code)
            logger.warning("Pagsmile recusou transacao out_trade_no=%s | code=%s | msg=%s", out_trade_no, sub_code, error_msg)
            raise GatewayIntegrationError(message=error_msg, sub_code=sub_code)

        return data

    async def query_payment(self, out_trade_no: str) -> Dict[str, Any]:
        """Consulta o status atualizado de uma transação no endpoint POST /trade/query da Pagsmile."""
        if self.mock_mode:
            logger.info("Sandbox mock ativo: simulando consulta /trade/query para out_trade_no=%s", out_trade_no)
            return {
                "code": "10000",
                "msg": "Success",
                "out_trade_no": out_trade_no,
                "trade_status": "PROCESSING",
            }

        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        body = {
            "app_id": self.app_id,
            "timestamp": timestamp,
            "out_trade_no": out_trade_no,
        }

        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.post(
                    f"{self.base_url}/trade/query",
                    headers=self._build_headers(),
                    json=body,
                )
                data = response.json()
        except httpx.RequestError as exc:
            logger.error("Falha de rede ao consultar transacao na Pagsmile: %s", str(exc))
            raise GatewayIntegrationError(f"Erro ao consultar transacao: {str(exc)}")

        if response.status_code >= 400 or data.get("code") != "10000":
            raise GatewayIntegrationError(
                message=data.get("sub_msg") or data.get("msg") or "Falha ao consultar pagamento",
                sub_code=data.get("sub_code"),
            )

        return data