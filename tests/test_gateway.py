import json

import httpx
from fastapi.testclient import TestClient

from services import gateway


def client_with(handler):
    gateway.app.dependency_overrides[gateway.get_client] = lambda: httpx.Client(transport=httpx.MockTransport(handler))
    return TestClient(gateway.app)


def teardown_function():
    gateway.app.dependency_overrides.clear()


def test_expense_routes_go_to_the_expenses_service():
    seen = []

    def handler(request):
        seen.append((request.method, str(request.url), request.content))
        return httpx.Response(200, json={"ok": True})

    client = client_with(handler)
    body = {"title": "Dinner", "amount": 600, "paid_by": "Dhatri"}
    client.get("/api/expenses")
    client.post("/api/expenses", json=body)
    client.get("/api/expenses/3")
    client.put("/api/expenses/3", json=body)
    client.delete("/api/expenses/3")

    expenses = gateway.EXPENSES_URL
    assert [(method, url) for method, url, _ in seen] == [
        ("GET", f"{expenses}/expenses"),
        ("POST", f"{expenses}/expenses"),
        ("GET", f"{expenses}/expenses/3"),
        ("PUT", f"{expenses}/expenses/3"),
        ("DELETE", f"{expenses}/expenses/3"),
    ]
    assert json.loads(seen[1][2]) == body


def test_balances_route_passes_the_query_through():
    def handler(request):
        assert str(request.url) == f"{gateway.BALANCES_URL}/balances?members=A%2CB"
        return httpx.Response(200, json={"settlements": []})

    response = client_with(handler).get("/api/balances", params={"members": "A,B"})

    assert response.status_code == 200
    assert response.json() == {"settlements": []}


def test_upstream_status_codes_pass_through():
    response = client_with(lambda request: httpx.Response(503, json={"detail": "expenses service unavailable"})).get(
        "/api/balances"
    )

    assert response.status_code == 503
    assert response.json() == {"detail": "expenses service unavailable"}


def test_unreachable_service_gives_502_naming_it():
    def handler(request):
        raise httpx.ConnectError("connection refused", request=request)

    response = client_with(handler).get("/api/balances")

    assert response.status_code == 502
    assert response.json() == {"detail": "balances service unavailable"}


def test_slow_service_gives_504():
    def handler(request):
        raise httpx.ReadTimeout("timed out", request=request)

    response = client_with(handler).get("/api/expenses")

    assert response.status_code == 504
    assert response.json() == {"detail": "expenses service timed out"}
