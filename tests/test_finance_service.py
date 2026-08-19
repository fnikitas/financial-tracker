"""Тесты бизнес-правил, отчётов и изоляции пользователей."""

from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from app.database.models import TransactionType
from app.services.finance_service import FinanceService


def test_empty_balance_is_zero(session: Session):
    summary = FinanceService(session).get_balance(9999)

    assert summary.income == Decimal("0.00")
    assert summary.expense == Decimal("0.00")
    assert summary.balance == Decimal("0.00")


def test_income_expenses_and_balance(session: Session):
    service = FinanceService(session)
    service.create_transaction(1001, Decimal("5000"), "income", "зарплата")
    service.create_transaction(1001, Decimal("1200.50"), "expense", "продукты")

    summary = service.get_balance(1001)

    assert summary.income == Decimal("5000.00")
    assert summary.expense == Decimal("1200.50")
    assert summary.balance == Decimal("3799.50")


def test_negative_balance(session: Session):
    service = FinanceService(session)
    service.create_transaction(1001, Decimal("100"), "income", "возврат")
    service.create_transaction(1001, Decimal("350"), "expense", "кофе")

    assert service.get_balance(1001).balance == Decimal("-250.00")


def test_maximum_amount_keeps_cents_after_reload_and_aggregation(
    session: Session,
):
    service = FinanceService(session)
    maximum = Decimal("999999999999.99")
    transaction = service.create_transaction(1001, maximum, "income", "максимум")
    session.expire_all()

    reloaded = service.get_transaction(1001, transaction.id)

    assert reloaded is not None
    assert reloaded.amount == maximum
    assert service.get_balance(1001).balance == maximum


def test_month_statistics_filter_dates_and_count(session: Session):
    service = FinanceService(session)
    service.create_transaction(
        1001,
        Decimal("2000"),
        "income",
        "аванс",
        created_at=datetime(2026, 8, 1, 10, tzinfo=timezone.utc),
    )
    service.create_transaction(
        1001,
        Decimal("300"),
        "expense",
        "транспорт",
        created_at=datetime(2026, 8, 31, 20, tzinfo=timezone.utc),
    )
    service.create_transaction(
        1001,
        Decimal("999"),
        "expense",
        "июльская операция",
        created_at=datetime(2026, 7, 31, 20, tzinfo=timezone.utc),
    )

    statistics = service.get_month_statistics(1001, year=2026, month=8)

    assert statistics.income == Decimal("2000.00")
    assert statistics.expense == Decimal("300.00")
    assert statistics.balance == Decimal("1700.00")
    assert statistics.transaction_count == 2


def test_month_uses_configured_business_timezone(session: Session):
    service = FinanceService(session, timezone_offset_hours=3)
    service.create_transaction(
        1001,
        Decimal("100"),
        "expense",
        "после полуночи по Москве",
        created_at=datetime(2026, 8, 31, 21, 30, tzinfo=timezone.utc),
    )

    august = service.get_month_statistics(1001, year=2026, month=8)
    september = service.get_month_statistics(1001, year=2026, month=9)

    assert august.transaction_count == 0
    assert september.transaction_count == 1


def test_empty_month_is_handled(session: Session):
    statistics = FinanceService(session).get_month_statistics(
        1001,
        year=2025,
        month=2,
    )

    assert statistics.transaction_count == 0
    assert statistics.balance == Decimal("0.00")


def test_month_statistics_supports_upper_datetime_boundary(session: Session):
    service = FinanceService(session)
    service.create_transaction(
        1001,
        Decimal("1"),
        "income",
        "граничная операция",
        created_at=datetime(9999, 12, 15, tzinfo=timezone.utc),
    )

    statistics = service.get_month_statistics(1001, year=9999, month=12)

    assert statistics.transaction_count == 1
    assert statistics.balance == Decimal("1.00")


def test_month_statistics_clamps_lower_timezone_boundary(session: Session):
    service = FinanceService(session, timezone_offset_hours=14)

    statistics = service.get_month_statistics(1001, year=1, month=1)

    assert statistics.year == 1
    assert statistics.month == 1
    assert statistics.transaction_count == 0


def test_month_statistics_clamps_upper_timezone_boundary(session: Session):
    service = FinanceService(session, timezone_offset_hours=14)
    service.create_transaction(
        1001,
        Decimal("1"),
        "income",
        "ещё декабрь локально",
        created_at=datetime(9999, 12, 31, 9, tzinfo=timezone.utc),
    )
    service.create_transaction(
        1001,
        Decimal("2"),
        "income",
        "уже следующий локальный год",
        created_at=datetime(9999, 12, 31, 11, tzinfo=timezone.utc),
    )

    statistics = service.get_month_statistics(1001, year=9999, month=12)

    assert statistics.transaction_count == 1
    assert statistics.balance == Decimal("1.00")


def test_service_crud_and_user_isolation(session: Session):
    service = FinanceService(session)
    transaction = service.create_transaction(
        1001,
        Decimal("500"),
        TransactionType.INCOME,
        "стипендия",
    )

    assert service.get_transaction(2002, transaction.id) is None
    assert service.list_transactions(2002) == []
    assert service.delete_transaction(2002, transaction.id) is False

    updated = service.update_transaction(
        1001,
        transaction.id,
        amount=Decimal("600"),
        transaction_type=TransactionType.INCOME,
        description="стипендия с доплатой",
    )
    assert updated is not None
    assert updated.amount == Decimal("600.00")
    assert service.delete_transaction(1001, transaction.id) is True
    assert service.get_transaction(1001, transaction.id) is None


@pytest.mark.parametrize(
    "amount",
    [
        Decimal("0"),
        Decimal("-1"),
        Decimal("1.001"),
        Decimal("NaN"),
        Decimal("1000000000000.00"),
    ],
)
def test_service_rejects_invalid_amount(session: Session, amount: Decimal):
    with pytest.raises(ValueError):
        FinanceService(session).create_transaction(1001, amount, "income", "тест")


def test_service_rejects_description_too_long(session: Session):
    with pytest.raises(ValueError):
        FinanceService(session).create_transaction(
            1001,
            Decimal("1"),
            "income",
            "а" * 501,
        )
