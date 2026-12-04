import logging
from fastapi import FastAPI
from app.config import settings
from app.database import Base, engine
from app.routes import router

#configura logs estruturados para auditoria das operações de pagamento e webhooks
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

#cria as tabelas no banco de dados automaticamente na inicialização
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title=settings.app_name,
    description=(
        "API RESTful para criacao, consulta e sincronizacao de pagamentos integrada ao gateway Pagsmile. "
        "Inclui controle de estados, persistencia relacional, logs estruturados e webhook idempotente."
    ),
    version="1.0.0",
)

app.include_router(router)


@app.get("/health", tags=["Health"])
def health_check():
    """Verifica a disponibilidade da aplicação e o modo de operação do gateway."""
    return {"status": "healthy", "mock_mode": settings.pagsmile_mock_mode}