"""Проверка сборки Telegram-слоя без подключения к сети Telegram."""

from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy.orm import sessionmaker

from app.bot.handlers import (
    _history_messages,
    _transaction_line,
    create_router,
    format_money,
)
from app.bot.main import SessionFinanceService, validate_bot_token
from app.services.export_service import ExportService


def test_bot_service_adapter_uses_isolated_sessions(session_factory: sessionmaker):
    service = SessionFinanceService(session_factory)
    first_user = service.ensure_user(1001, username="student")
    repeated_user = service.ensure_user(1001, username="student_new")
    transaction = service.create_transaction(
        telegram_id=1001,
        amount=Decimal("350.50"),
        transaction_type="expense",
        description="кофе",
    )

    assert first_user.id == repeated_user.id
    assert service.get_balance(1001).balance == Decimal("-350.50")
    assert [item.id for item in service.list_transactions(1001)] == [transaction.id]
    assert ExportService.export(service.list_transactions(1001)).startswith(
        b"\xef\xbb\xbf"
    )
    assert service.delete_transaction(1001, transaction.id) is True


def test_bot_router_registers_commands_and_money_format(session_factory: sessionmaker):
    router = create_router(SessionFinanceService(session_factory), ExportService())

    assert len(router.message.handlers) == 8
    assert format_money(Decimal("5000")) == "5 000 ₽"
    assert format_money(Decimal("-1200.50"), signed=True) == "-1 200,50 ₽"


def test_long_history_is_split_below_telegram_limit():
    messages = _history_messages("#{} — {}".format(index, "а" * 500) for index in range(10))

    assert len(messages) == 2
    assert all(len(message) <= 4000 for message in messages)


def test_history_date_uses_business_timezone():
    line = _transaction_line(
        {
            "id": 1,
            "type": "expense",
            "amount": Decimal("1"),
            "description": "граница даты",
            "created_at": datetime(2026, 8, 31, 21, 30, tzinfo=timezone.utc),
        }
    )

    assert line.endswith("01.09.2026")


@pytest.mark.parametrize("token", ["", "replace_with_real_bot_token", "not-a-token"])
def test_invalid_bot_token_is_rejected(token: str):
    with pytest.raises(RuntimeError, match="BOT_TOKEN"):
        validate_bot_token(token)


def test_well_formed_bot_token_is_accepted_without_network():
    assert validate_bot_token("123456:local-format-check") == "123456:local-format-check"
