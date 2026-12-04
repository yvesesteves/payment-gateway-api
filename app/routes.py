from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from app.database import get_db
from app.gateway_client import GatewayIntegrationError, PagsmileClient
from app.schemas import PagsmileWebhookPayload, PaymentCreateRequest, PaymentResponse
from app.service import PaymentService

router = APIRouter(prefix="/api/v1")


def get_payment_service(db: Session = Depends(get_db)) -> PaymentService:
    """Injeção de dependência que fornece o serviço configurado com sessão de banco e cliente Pagsmile."""
    return PaymentService(db=db, gateway=PagsmileClient())


@router.post(
    "/payments",
    response_model=PaymentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Criar uma nova transacao de pagamento",
    tags=["Payments"],
    responses={
        201: {"description": "Transacao criada e enviada ao gateway"},
        422: {"description": "Erro de validacao nos dados enviados"},
        502: {"description": "Erro na comunicacao ou recusa do gateway Pagsmile"},
    },
)
async def create_payment(
    payload: PaymentCreateRequest,
    service: PaymentService = Depends(get_payment_service),
):
    try:
        return await service.create_transaction(payload)
    except GatewayIntegrationError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"message": exc.message, "code": exc.sub_code},
        )


@router.get(
    "/payments",
    response_model=List[PaymentResponse],
    summary="Listar historico de transacoes com filtro opcional por status",
    tags=["Payments"],
)
def list_payments(
    status_filter: Optional[str] = Query(
        default=None,
        alias="status",
        description="Filtrar por status: PENDING, PROCESSING, PAID, FAILED, CANCELLED",
    ),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    service: PaymentService = Depends(get_payment_service),
):
    return service.list_transactions(status=status_filter, skip=skip, limit=limit)


@router.get(
    "/payments/{payment_id}",
    response_model=PaymentResponse,
    summary="Consultar detalhes de um pagamento por ID ou out_trade_no",
    tags=["Payments"],
    responses={404: {"description": "Transacao nao encontrada"}},
)
def get_payment(
    payment_id: str,
    service: PaymentService = Depends(get_payment_service),
):
    transaction = service.get_transaction(payment_id)
    if not transaction:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transacao nao encontrada")
    return transaction


@router.post(
    "/payments/{payment_id}/sync",
    response_model=PaymentResponse,
    summary="Sincronizar status da transacao diretamente com o gateway Pagsmile",
    tags=["Payments"],
)
async def sync_payment(
    payment_id: str,
    service: PaymentService = Depends(get_payment_service),
):
    try:
        transaction = await service.sync_transaction_status(payment_id)
    except GatewayIntegrationError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=exc.message)

    if not transaction:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transacao nao encontrada")
    return transaction


@router.post(
    "/webhooks/pagsmile",
    status_code=status.HTTP_200_OK,
    summary="Webhook idempotente para notificacoes de status da Pagsmile",
    tags=["Webhooks"],
)
def pagsmile_webhook(
    payload: PagsmileWebhookPayload,
    service: PaymentService = Depends(get_payment_service),
):
    transaction = service.process_webhook(payload)
    if not transaction:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transacao nao localizada")
    return {"received": True, "out_trade_no": transaction.out_trade_no, "status": transaction.status}