import json
import logging
import uuid
from typing import List, Optional
from sqlalchemy.orm import Session
from app.gateway_client import GatewayIntegrationError, PagsmileClient
from app.models import PaymentStatus, Transaction
from app.schemas import PagsmileWebhookPayload, PaymentCreateRequest

logger = logging.getLogger("pagsmile.service")


class PaymentService:
    """Camada de regras de negócio: orquestra persistência local, chamadas ao gateway e máquina de estados."""

    def __init__(self, db: Session, gateway: PagsmileClient):
        self.db = db
        self.gateway = gateway

    @staticmethod
    def _map_gateway_status(gateway_status: str) -> str:
        """Converte os status retornados pela Pagsmile para os estados padronizados da aplicação."""
        mapping = {
            "PROCESSING": PaymentStatus.PROCESSING.value,
            "SUCCESS": PaymentStatus.PAID.value,
            "PAID": PaymentStatus.PAID.value,
            "FAILED": PaymentStatus.FAILED.value,
            "CANCELLED": PaymentStatus.CANCELLED.value,
            "EXPIRED": PaymentStatus.CANCELLED.value,
        }
        return mapping.get(gateway_status.upper(), PaymentStatus.PENDING.value)

    async def create_transaction(self, payload: PaymentCreateRequest) -> Transaction:
        #1. gera identificador único do pedido (out_trade_no) e persiste como PENDING antes da chamada externa
        out_trade_no = f"ORD-{uuid.uuid4().hex[:12].upper()}"

        transaction = Transaction(
            out_trade_no=out_trade_no,
            amount=payload.amount,
            currency=payload.currency.upper(),
            method=payload.method.upper(),
            subject=payload.subject,
            content=payload.content,
            status=PaymentStatus.PENDING.value,
            customer_name=payload.customer.name,
            customer_email=payload.customer.email,
            customer_document=payload.customer.document_number,
        )
        self.db.add(transaction)
        self.db.commit()
        self.db.refresh(transaction)
        logger.info("Transacao criada localmente: id=%s out_trade_no=%s status=PENDING", transaction.id, out_trade_no)

        #2. envia a cobrança ao gateway e atualiza os dados de pagamento (ou registra falha)
        try:
            gateway_data = await self.gateway.create_payment(out_trade_no, payload)
            transaction.trade_no = gateway_data.get("trade_no")
            transaction.status = self._map_gateway_status(gateway_data.get("trade_status", "PROCESSING"))
            transaction.pay_url = gateway_data.get("pay_url")
            transaction.qr_code = gateway_data.get("qr_code")
            transaction.gateway_response = json.dumps(gateway_data)
            logger.info(
                "Transacao processada no gateway: out_trade_no=%s trade_no=%s status=%s",
                out_trade_no,
                transaction.trade_no,
                transaction.status,
            )
        except GatewayIntegrationError as exc:
            transaction.status = PaymentStatus.FAILED.value
            transaction.error_message = f"[{exc.sub_code}] {exc.message}" if exc.sub_code else exc.message
            self.db.commit()
            self.db.refresh(transaction)
            logger.error("Transacao marcada como FAILED: out_trade_no=%s erro=%s", out_trade_no, transaction.error_message)
            raise

        self.db.commit()
        self.db.refresh(transaction)
        return transaction

    def get_transaction(self, payment_id: str) -> Optional[Transaction]:
        """Busca transação pelo UUID interno ou pelo código do pedido (out_trade_no)."""
        return (
            self.db.query(Transaction)
            .filter((Transaction.id == payment_id) | (Transaction.out_trade_no == payment_id))
            .first()
        )

    def list_transactions(self, status: Optional[str] = None, skip: int = 0, limit: int = 20) -> List[Transaction]:
        """Lista transações ordenadas da mais recente para a mais antiga, com filtro opcional de status."""
        query = self.db.query(Transaction)
        if status:
            query = query.filter(Transaction.status == status.upper())
        return query.order_by(Transaction.created_at.desc()).offset(skip).limit(limit).all()

    async def sync_transaction_status(self, payment_id: str) -> Optional[Transaction]:
        """Consulta ativamente o gateway para sincronizar transações que ainda estão em aberto."""
        transaction = self.get_transaction(payment_id)
        if not transaction:
            return None

        #evita chamadas desnecessárias ao gateway se a transação já atingiu um estado final
        if transaction.status in {PaymentStatus.PAID.value, PaymentStatus.FAILED.value}:
            return transaction

        gateway_data = await self.gateway.query_payment(transaction.out_trade_no)
        new_status = self._map_gateway_status(gateway_data.get("trade_status", transaction.status))
        transaction.status = new_status
        transaction.gateway_response = json.dumps(gateway_data)
        self.db.commit()
        self.db.refresh(transaction)
        logger.info("Transacao sincronizada: out_trade_no=%s novo_status=%s", transaction.out_trade_no, new_status)
        return transaction

    def process_webhook(self, payload: PagsmileWebhookPayload) -> Optional[Transaction]:
        """Processa notificações assíncronas da Pagsmile garantindo idempotência."""
        transaction = (
            self.db.query(Transaction)
            .filter(Transaction.out_trade_no == payload.out_trade_no)
            .first()
        )
        if not transaction:
            return None

        #notificações duplicadas após confirmação de pagamento não alteram o estado
        if transaction.status == PaymentStatus.PAID.value:
            logger.info("Webhook ignorado (idempotencia): out_trade_no=%s ja consta como PAID", transaction.out_trade_no)
            return transaction

        transaction.trade_no = payload.trade_no
        transaction.status = self._map_gateway_status(payload.trade_status)
        self.db.commit()
        self.db.refresh(transaction)
        logger.info("Webhook aplicado: out_trade_no=%s status=%s", transaction.out_trade_no, transaction.status)
        return transaction