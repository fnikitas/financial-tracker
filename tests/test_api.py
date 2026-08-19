"""Интеграционные тесты browser-page, health и полного REST CRUD."""

from decimal import Decimal

from fastapi.testclient import TestClient


BASE_URL = "/api/v1/users/1001"


def test_root_health_and_swagger(client: TestClient):
    root = client.get("/")
    assert root.status_code == 200
    assert "Финансовый трекер" in root.text
    assert "/docs" in root.text
    assert "/health" in root.text

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok", "service": "financial-tracker"}
    assert client.get("/docs").status_code == 200


def test_complete_transaction_crud(client: TestClient):
    created = client.post(
        BASE_URL + "/transactions",
        json={"amount": "1200.50", "type": "expense", "description": "продукты"},
    )
    assert created.status_code == 201
    transaction_id = created.json()["id"]
    assert created.json()["amount"] == "1200.50"

    listed = client.get(BASE_URL + "/transactions")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [transaction_id]

    loaded = client.get(BASE_URL + "/transactions/{}".format(transaction_id))
    assert loaded.status_code == 200
    assert loaded.json()["description"] == "продукты"
    assert loaded.json()["created_at"] == created.json()["created_at"]
    assert loaded.json()["created_at"].endswith("Z")

    updated = client.put(
        BASE_URL + "/transactions/{}".format(transaction_id),
        json={"amount": "1000.25", "type": "income", "description": "возврат"},
    )
    assert updated.status_code == 200
    assert updated.json()["amount"] == "1000.25"
    assert updated.json()["type"] == "income"

    deleted = client.delete(BASE_URL + "/transactions/{}".format(transaction_id))
    assert deleted.status_code == 204
    assert deleted.content == b""
    assert client.get(BASE_URL + "/transactions/{}".format(transaction_id)).status_code == 404


def test_balance_and_current_month_statistics(client: TestClient):
    for payload in (
        {"amount": "5000", "type": "income", "description": "зарплата"},
        {"amount": "1250.50", "type": "expense", "description": "продукты"},
    ):
        assert client.post(BASE_URL + "/transactions", json=payload).status_code == 201

    balance = client.get(BASE_URL + "/balance")
    assert balance.status_code == 200
    assert balance.json() == {
        "total_income": "5000.00",
        "total_expense": "1250.50",
        "balance": "3749.50",
    }

    month = client.get(BASE_URL + "/statistics/month")
    assert month.status_code == 200
    assert month.json()["transaction_count"] == 2
    assert Decimal(month.json()["balance"]) == Decimal("3749.50")


def test_api_enforces_user_isolation(client: TestClient):
    created = client.post(
        BASE_URL + "/transactions",
        json={"amount": "350", "type": "expense", "description": "кофе"},
    ).json()
    other_url = "/api/v1/users/2002/transactions/{}".format(created["id"])

    assert client.get(other_url).status_code == 404
    assert client.put(other_url, json={"description": "взлом"}).status_code == 404
    assert client.delete(other_url).status_code == 404
    assert client.get("/api/v1/users/2002/transactions").json() == []


def test_api_validation_and_unknown_user_reports(client: TestClient):
    invalid_payloads = (
        {"amount": "0", "type": "income", "description": "ноль"},
        {"amount": "10", "type": "wrong", "description": "тип"},
        {"amount": "10", "type": "income", "description": "   "},
    )
    for payload in invalid_payloads:
        assert client.post(BASE_URL + "/transactions", json=payload).status_code == 422

    assert client.put(BASE_URL + "/transactions/1", json={}).status_code == 422
    empty_balance = client.get("/api/v1/users/7777/balance")
    assert empty_balance.json()["balance"] == "0.00"
    empty_month = client.get("/api/v1/users/7777/statistics/month")
    assert empty_month.json()["transaction_count"] == 0


def test_api_keeps_maximum_supported_decimal_exact(client: TestClient):
    maximum = "999999999999.99"
    created = client.post(
        BASE_URL + "/transactions",
        json={"amount": maximum, "type": "income", "description": "максимум"},
    )

    assert created.status_code == 201
    transaction_id = created.json()["id"]
    loaded = client.get(BASE_URL + "/transactions/{}".format(transaction_id))
    assert loaded.json()["amount"] == maximum
    assert client.get(BASE_URL + "/balance").json()["balance"] == maximum

    too_large = client.post(
        BASE_URL + "/transactions",
        json={
            "amount": "1000000000000.00",
            "type": "income",
            "description": "слишком много",
        },
    )
    assert too_large.status_code == 422
