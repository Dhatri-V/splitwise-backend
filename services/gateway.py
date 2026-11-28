"""Gateway: the single front door. Forwards /api/expenses to the expenses API and /api/balances to
the balances service, passing status codes and JSON bodies through unchanged.

Run: ``uvicorn services.gateway:app --port 8080``.
"""

import os
from typing import Any, Dict, Optional

import httpx
from fastapi import Body, Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

EXPENSES_URL = os.environ.get("EXPENSES_URL", "http://localhost:8000").rstrip("/")
BALANCES_URL = os.environ.get("BALANCES_URL", "http://localhost:8001").rstrip("/")
TIMEOUT_SECONDS = float(os.environ.get("GATEWAY_UPSTREAM_TIMEOUT", "5"))

app = FastAPI(title="splitwise-gateway")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
_client = httpx.Client(timeout=TIMEOUT_SECONDS)


def get_client() -> httpx.Client:
    return _client


def forward(
    client: httpx.Client,
    service: str,
    method: str,
    url: str,
    params: Optional[Dict[str, str]] = None,
    body: Any = None,
) -> JSONResponse:
    try:
        response = client.request(method, url, params=params, json=body)
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail=f"{service} service timed out")
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail=f"{service} service unavailable")
    try:
        content = response.json()
    except ValueError:
        content = {"detail": f"{service} service returned a non-JSON response"}
    return JSONResponse(status_code=response.status_code, content=content)


@app.get("/health")
def health() -> Dict[str, str]:
    return {"status": "ok", "service": "gateway"}


@app.get("/api/expenses")
def list_expenses(client: httpx.Client = Depends(get_client)) -> JSONResponse:
    return forward(client, "expenses", "GET", f"{EXPENSES_URL}/expenses")


@app.post("/api/expenses")
def create_expense(body: Dict[str, Any] = Body(...), client: httpx.Client = Depends(get_client)) -> JSONResponse:
    return forward(client, "expenses", "POST", f"{EXPENSES_URL}/expenses", body=body)


@app.get("/api/expenses/{expense_id}")
def get_expense(expense_id: int, client: httpx.Client = Depends(get_client)) -> JSONResponse:
    return forward(client, "expenses", "GET", f"{EXPENSES_URL}/expenses/{expense_id}")


@app.put("/api/expenses/{expense_id}")
def update_expense(
    expense_id: int, body: Dict[str, Any] = Body(...), client: httpx.Client = Depends(get_client)
) -> JSONResponse:
    return forward(client, "expenses", "PUT", f"{EXPENSES_URL}/expenses/{expense_id}", body=body)


@app.delete("/api/expenses/{expense_id}")
def delete_expense(expense_id: int, client: httpx.Client = Depends(get_client)) -> JSONResponse:
    return forward(client, "expenses", "DELETE", f"{EXPENSES_URL}/expenses/{expense_id}")


@app.get("/api/balances")
def get_balances(request: Request, client: httpx.Client = Depends(get_client)) -> JSONResponse:
    return forward(client, "balances", "GET", f"{BALANCES_URL}/balances", params=dict(request.query_params))
