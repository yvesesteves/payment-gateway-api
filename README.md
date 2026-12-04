# Pagsmile Payment Gateway API

API RESTful desenvolvida em **Python** com **FastAPI** para criação, consulta, sincronização e processamento assíncrono de notificações (webhooks) de transações de pagamento, integrada ao contrato oficial do gateway **Pagsmile** (ambiente Sandbox/Staging).

## Objetivo e Proposta de Negócio

O projeto simula o microsserviço de pagamentos (checkout back-end) de uma **plataforma de produtos digitais e ingressos**, atuando como orquestrador entre o cliente final e o gateway de pagamentos. A aplicação garante consistência transacional, rastreabilidade de estados, validação rigorosa de entrada, isolamento de credenciais e tratamento resiliente de falhas externas.

### Principais Funcionalidades

- **Criação de Cobranças (`POST /api/v1/payments`):** Valida os dados do pedido, comprador e endereço, persiste a transação localmente antes da chamada externa e envia a ordem para a Pagsmile (suportando PIX, Boleto e Cartão).
- **Consulta Individual (`GET /api/v1/payments/{payment_id}`):** Recupera os detalhes completos de uma transação pelo seu UUID interno ou pelo código único do pedido (`out_trade_no`).
- **Histórico Paginado com Filtros (`GET /api/v1/payments`):** Lista as transações ordenadas da mais recente para a mais antiga, com suporte a paginação (`skip`, `limit`) e filtro por status (`PENDING`, `PROCESSING`, `PAID`, `FAILED`, `CANCELLED`).
- **Sincronização Ativa (`POST /api/v1/payments/{payment_id}/sync`):** Consulta diretamente a API da Pagsmile (`/trade/query`) para atualizar transações que ainda estejam em processamento.
- **Webhook Idempotente (`POST /api/v1/webhooks/pagsmile`):** Recebe notificações assíncronas de mudança de status do gateway, ignorando reprocessamentos duplicados quando a transação já atingiu o estado final `PAID`.
- **Health Check (`GET /health`):** Verifica a disponibilidade da API e o modo de operação configurado.

---

## Requisitos Atendidos e Diferenciais Implementados

### Requisitos Obrigatórios
- [x] **API HTTP funcional** com endpoints para criação e consulta de pagamentos.
- [x] **Integração funcional com a API de testes da Pagsmile** (`https://gateway-test.pagsmile.com`), seguindo o contrato oficial `Direct Integration` (`/trade/pay` e `/trade/query`).
- [x] **Persistência em banco de dados relacional** utilizando SQLAlchemy ORM e SQLite (compatível com PostgreSQL via `DATABASE_URL`).
- [x] **Controle da máquina de estados** (`PENDING` → `PROCESSING` → `PAID` / `FAILED` / `CANCELLED`) e tratamento estruturado de erros de integração (`HTTP 502 Bad Gateway` com registro da falha no banco).
- [x] **Validação de dados e códigos HTTP semânticos** (`201 Created`, `200 OK`, `404 Not Found`, `422 Unprocessable Entity`, `502 Bad Gateway`).
- [x] **Arquitetura em camadas** com separação clara de responsabilidades (`routes`, `service`, `gateway_client`, `schemas`, `models`, `database`, `config`).
- [x] **Gerenciamento seguro de credenciais** por variáveis de ambiente (`.env` protegido pelo `.gitignore` e template `.env.example` versionado).
- [x] **Documentação interativa Swagger/OpenAPI** em `/docs` com schemas, parâmetros, códigos de status e exemplos pré-preenchidos.

### Diferenciais (Bônus) Implementados
- [x] **Histórico de transações com paginação e filtro por status.**
- [x] **Webhook com tratamento de idempotência** para evitar efeitos colaterais em notificações duplicadas.
- [x] **Suíte de testes automatizados com Pytest**, cobrindo fluxo de sucesso, erros de validação (`422`), recursos inexistentes (`404`), idempotência de webhook e simulação de falha/recusa do gateway (`502`).
- [x] **Containerização completa com Docker e Docker Compose**, incluindo volume persistente para o banco de dados.
- [x] **Logs estruturados** para auditoria de criação de transações, comunicação com o gateway, transições de estado e recebimento de webhooks.

---

## Tecnologias e Arquitetura

- **Linguagem:** Python 3.12+
- **Framework Web & OpenAPI:** FastAPI + Uvicorn
- **Validação de Contratos:** Pydantic v2 (`pydantic[email]`, `pydantic-settings`)
- **Persistência & ORM:** SQLAlchemy 2.0 + SQLite
- **Cliente HTTP Assíncrono:** HTTPX
- **Testes Automatizados:** Pytest + FastAPI TestClient
- **Containerização:** Docker & Docker Compose

### Estrutura de Diretórios

```text
pagsmile-payment-api/
├── app/
│   ├── __init__.py
│   ├── main.py            # Inicialização do FastAPI, OpenAPI e logs estruturados
│   ├── config.py          # Leitura tipada e segura das variáveis de ambiente (.env)
│   ├── database.py        # Configuração da engine e injeção de sessão do SQLAlchemy
│   ├── models.py          # Modelo relacional Transaction e enum PaymentStatus
│   ├── schemas.py         # Schemas Pydantic de entrada, saída e exemplos do Swagger
│   ├── gateway_client.py  # Cliente HTTP da Pagsmile (Basic Auth, /trade/pay, /trade/query)
│   ├── service.py         # Regras de negócio, transições de estado e idempotência
│   └── routes.py          # Definição dos endpoints RESTful e códigos de status HTTP
├── tests/
│   ├── __init__.py
│   └── test_payments.py   # Testes automatizados ponta a ponta e cenários de falha
├── .env.example           # Modelo de variáveis de ambiente sem credenciais sensíveis
├── .gitignore             # Exclusão de .env, venv, cache e arquivos locais de banco
├── Dockerfile             # Imagem otimizada da aplicação
├── docker-compose.yml     # Orquestração do serviço com volume persistente
├── pytest.ini             # Configuração do PYTHONPATH para execução direta do Pytest
├── README.md              # Documentação técnica do projeto
└── requirements.txt       # Dependências do projeto
```

---

## Integração Pagsmile e Fluxo de Pagamentos

A integração foi construída com base na documentação oficial **Pagsmile Payin API — Direct Integration** (`https://docs.pagsmile.com/reference/payin`):

- **Ambiente de Testes (Sandbox):** `https://gateway-test.pagsmile.com`
- **Autenticação:** Header `Authorization: Basic Base64(app_id:security_key)`
- **Endpoints Integrados:** `POST /trade/pay` (criação de pagamento) e `POST /trade/query` (consulta de status).

### Fluxo Completo da Transação

```text
Cliente / Swagger UI
       │
       ▼  1. POST /api/v1/payments
[routes.py + schemas.py] ──► Valida tipos, valor (> 0), e-mail e documento
       │
       ▼  2. Gera out_trade_no único e persiste como PENDING
[service.py + models.py] ──► Garante rastreabilidade antes da chamada externa
       │
       ▼  3. Envia requisição autenticada para a Pagsmile
[gateway_client.py] ───────► POST /trade/pay
       │
       ├──► Sucesso (code "10000"): Atualiza para PROCESSING e retorna pay_url / qr_code
       └──► Falha / Recusa: Atualiza para FAILED, salva error_message e retorna HTTP 502
```

### Modo Sandbox Simulado (`PAGSMILE_MOCK_MODE`)

Como a obtenção de credenciais `app_id` e `security_key` no portal da Pagsmile requer cadastro comercial aprovado com CNPJ, a aplicação disponibiliza a flag `PAGSMILE_MOCK_MODE`:

- **`PAGSMILE_MOCK_MODE=true` (Padrão):** O `PagsmileClient` monta todo o payload oficial e executa o fluxo completo de persistência, retornando uma resposta fiel ao contrato da Pagsmile (`code: "10000"`, `trade_no`, `pay_url` e `qr_code` PIX). Isso permite que a equipe avaliadora teste todos os endpoints localmente sem bloqueios de autenticação externa.
- **`PAGSMILE_MOCK_MODE=false`:** Dispara as requisições HTTP reais via `HTTPX` diretamente para `https://gateway-test.pagsmile.com/trade/pay` e `/trade/query` utilizando as credenciais configuradas no `.env`.

---

## Variáveis de Ambiente

Antes de iniciar o projeto, crie o arquivo `.env` a partir do modelo `.env.example`:

```bash
cp .env.example .env
```

| Variável | Descrição | Valor Padrão |
| :--- | :--- | :--- |
| `APP_NAME` | Título da aplicação exibido no Swagger UI | `Pagsmile Payment Gateway API` |
| `DATABASE_URL` | String de conexão do banco de dados SQLAlchemy | `sqlite:///./payments.db` |
| `PAGSMILE_BASE_URL` | URL base do ambiente de testes da Pagsmile | `https://gateway-test.pagsmile.com` |
| `PAGSMILE_APP_ID` | Identificador da aplicação no painel Pagsmile | `seu_app_id_aqui` |
| `PAGSMILE_SECURITY_KEY` | Chave secreta da aplicação no painel Pagsmile | `sua_security_key_aqui` |
| `PAGSMILE_NOTIFY_URL` | URL de callback para notificações assíncronas (IPN/Webhook) | `https://seu-dominio.com/api/v1/webhooks/pagsmile` |
| `PAGSMILE_MOCK_MODE` | `true` simula respostas da Pagsmile localmente; `false` conecta na API real | `true` |

---

## Instalação e Execução Local

### Opção 1: Ambiente Virtual Python (Recomendado para desenvolvimento)

1. **Clone o repositório e acesse a pasta:**
   ```bash
   git clone <URL_DO_REPOSITORIO>
   cd pagsmile-payment-api
   ```

2. **Crie e ative o ambiente virtual:**
   ```bash
   python -m venv venv

   # Windows (PowerShell):
   .\venv\Scripts\Activate.ps1

   # Linux / macOS:
   source venv/bin/activate
   ```

3. **Instale as dependências e configure o `.env`:**
   ```bash
   pip install -r requirements.txt
   cp .env.example .env
   ```

4. **Inicie o servidor:**
   ```bash
   uvicorn app.main:app --reload
   ```
   O arquivo de banco de dados SQLite (`payments.db`) e a tabela `transactions` são criados automaticamente na primeira inicialização.

### Opção 2: Docker e Docker Compose

1. **Configure o arquivo `.env`:**
   ```bash
   cp .env.example .env
   ```

2. **Suba o container:**
   ```bash
   docker compose up --build
   ```
   A API estará acessível em `http://localhost:8000` com persistência em volume Docker (`sqlite_data`).

---

## Documentação Swagger UI e Guia de Testes Manuais

Com a aplicação em execução, acesse a documentação interativa no navegador:

- **Swagger UI:** `http://127.0.0.1:8000/docs`
- **Especificação OpenAPI (JSON):** `http://127.0.0.1:8000/openapi.json`

### Roteiro de Teste pelo Swagger UI

1. **Criar Pagamento (`POST /api/v1/payments`):**
   - Clique em **Try it out** e depois em **Execute** (o payload de exemplo já vem preenchido).
   - **Resultado esperado:** Status `201 Created` contendo `id`, `out_trade_no` (ex: `ORD-A1B2C3D4E5F6`), `trade_no`, `status: "PROCESSING"`, `pay_url` e `qr_code`.
2. **Consultar Pagamento (`GET /api/v1/payments/{payment_id}`):**
   - Cole o `id` ou o `out_trade_no` retornado no passo anterior e clique em **Execute**.
   - **Resultado esperado:** Status `200 OK` com os dados persistidos no banco.
3. **Listar Histórico com Filtro (`GET /api/v1/payments`):**
   - Informe `status=PROCESSING` e clique em **Execute** para filtrar apenas transações em andamento.
4. **Simular Notificação Webhook (`POST /api/v1/webhooks/pagsmile`):**
   - Clique em **Try it out**, informe o `out_trade_no` e `trade_no` da transação criada com `"trade_status": "SUCCESS"` e clique em **Execute**.
   - **Resultado esperado:** Status `200 OK` e transição do status da transação para `PAID`. Se enviar novamente o mesmo webhook com outro status, a idempotência garante que o estado `PAID` seja preservado.

---

## Execução dos Testes Automatizados

A suíte de testes utiliza um banco SQLite isolado (`test_payments.db`, removido automaticamente após cada teste) e valida 6 cenários críticos:

1. Disponibilidade da aplicação (`GET /health`).
2. Criação e consulta de pagamento com sucesso (`201` e `200`).
3. Rejeição de valor negativo/inválido (`422 Unprocessable Entity`).
4. Consulta de transação inexistente (`404 Not Found`).
5. Atualização de status via webhook e garantia de idempotência.
6. Tratamento de erro/recusa do gateway externo (`502 Bad Gateway` com persistência do status `FAILED` e mensagem de erro).

Para executar localmente:
```bash
pytest -v
```

Para executar dentro do container Docker:
```bash
docker compose exec api pytest -v
```

---

## Utilização de Inteligência Artificial

Em conformidade com as diretrizes do desafio, documenta-se abaixo o uso de ferramentas de Inteligência Artificial durante o desenvolvimento:

- **Ferramenta utilizada:** Gemini (Google).
- **Etapas e finalidade:**
  - **Arquitetura e Setup:** Apoio na definição da separação em camadas (`routes`, `service`, `gateway_client`, `schemas`, `models`) e configuração de compatibilidade de pacotes no ambiente Windows/Python 3.14.
  - **Integração e Contratos:** Auxílio na tradução dos campos da documentação oficial da Pagsmile (`Direct Integration`) para schemas Pydantic e construção do cliente assíncrono `HTTPX` com autenticação HTTP Basic.
  - **Qualidade e Documentação:** Apoio na elaboração dos casos de teste automatizados com Pytest (incluindo simulação de falhas com `monkeypatch`) e na revisão estrutural deste `README.md`.
- **Revisão, validação e testes:** Todo o código gerado foi analisado linha a linha, ajustado para as regras de negócio da aplicação, testado manualmente em todos os endpoints através do Swagger UI (`/docs`), validado em ambiente containerizado via Docker Compose e verificado pela suíte automatizada (`pytest -v` com 100% de aprovação).



---
*Developed by Yves Esteves*