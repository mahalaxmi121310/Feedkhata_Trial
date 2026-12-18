# Feedkhata Backend

FastAPI backend for the Feedkhata cattle-feed shop management app (Spec v1.0).

## Stack
- Python 3.12+
- FastAPI + Pydantic v2
- PostgreSQL + SQLAlchemy 2
- Alembic migrations
- JWT access + refresh tokens, Argon2 passwords
- FIFO batch stock with sale allocations
- Docker Compose for local PostgreSQL/API

## Quick start (Docker)
```powershell
Copy-Item backend/.env.example backend/.env
# set a long SECRET_KEY
docker compose up --build -d
docker exec feedkhata-api python -m app.cli seed
```

- API: http://127.0.0.1:8000
- Swagger: http://127.0.0.1:8000/docs
- PDF API doc: `docs/Feedkhata_API_Documentation.pdf`

Demo login after seed: `owner@example.com` / `Feedkhata@123`

## API overview
- `/api/v1/auth` (login, refresh, logout) and `/api/v1/me`
- `/api/v1/dashboard`
- `/api/v1/customers`, `/api/v1/suppliers` (CRUD, ledger, nested payments)
- `/api/v1/products`, `/api/v1/stock-adjustments`
- `/api/v1/sales` (+ `/preview`, void)
- `/api/v1/purchases` (create/edit/delete with batch guards)
- `/api/v1/books/{cash,upi,credit}`
- `/api/v1/reports/*`
- `/api/v1/settings`
- `/health/live`, `/health/ready`

Responses use `{ "success": true, "data": ..., "meta": ... }` and typed error codes.

## Regenerate PDF API doc
```powershell
docker exec -u root feedkhata-api pip install -q reportlab
docker cp backend/scripts/generate_api_pdf.py feedkhata-api:/tmp/generate_api_pdf.py
docker exec feedkhata-api python /tmp/generate_api_pdf.py http://127.0.0.1:8000 /tmp/Feedkhata_API_Documentation.pdf
docker cp feedkhata-api:/tmp/Feedkhata_API_Documentation.pdf docs/Feedkhata_API_Documentation.pdf
```
