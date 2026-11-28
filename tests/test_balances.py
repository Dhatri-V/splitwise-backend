import httpx
from fastapi.testclient import TestClient

from services import balances
from services.balances import compute_balances


def client_with(handler):
    balances.app.dependency_overrides[balances.get_client] = lambda: httpx.Client(transport=httpx.MockTransport(handler))
    return TestClient(balances.app)


def teardown_function():
    balances.app.dependency_overrides.clear()


def test_equal_split_between_payers():
    result = compute_balances(
        [
            {"title": "Dinner", "amount": 600, "paid_by": "Dhatri"},
            {"title": "Cab", "amount": 300, "paid_by": "Nidhi"},
        ],
        ["Sumedha"],
    )

    assert result["members"] == ["Dhatri", "Nidhi", "Sumedha"]
    assert result["total"] == 900.0
    assert result["share"] == 300.0
    assert result["net"] == {"Dhatri": 300.0, "Nidhi": 0.0, "Sumedha": -300.0}
    assert result["settlements"] == [{"from": "Sumedha", "to": "Dhatri", "amount": 300.0}]


def test_leftover_paise_still_add_up():
    result = compute_balances([{"amount": 100, "paid_by": "A"}], ["B", "C"])

    # 100 split three ways: one member pays 33.34, two pay 33.33.
    assert round(sum(result["net"].values()), 2) == 0.0
    assert sum(s["amount"] for s in result["settlements"]) == 66.66


def test_no_expenses_means_nothing_to_settle():
    assert compute_balances([], [])["settlements"] == []
    assert compute_balances([], ["A", "B"])["settlements"] == []


def test_balances_endpoint_reads_the_expenses_service():
    def handler(request):
        assert request.url.path == "/expenses"
        return httpx.Response(200, json=[{"id": 1, "title": "Rent", "amount": 1000, "paid_by": "A"}])

    response = client_with(handler).get("/balances", params={"members": "A,B"})

    assert response.status_code == 200
    assert response.json()["settlements"] == [{"from": "B", "to": "A", "amount": 500.0}]


def test_expenses_service_down_gives_503():
    def handler(request):
        raise httpx.ConnectError("connection refused", request=request)

    response = client_with(handler).get("/balances")

    assert response.status_code == 503
    assert response.json() == {"detail": "expenses service unavailable"}


def test_expenses_service_timeout_gives_504():
    def handler(request):
        raise httpx.ReadTimeout("timed out", request=request)

    assert client_with(handler).get("/balances").status_code == 504


def test_expenses_service_error_gives_502():
    response = client_with(lambda request: httpx.Response(500, json={"detail": "boom"})).get("/balances")

    assert response.status_code == 502
    assert response.json() == {"detail": "expenses service returned 500"}
