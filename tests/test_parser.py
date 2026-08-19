"""Тесты разбора пользовательских финансовых операций."""

from decimal import Decimal

import pytest

from app.bot.parser import TransactionParseError, parse_transaction


@pytest.mark.parametrize(
    "text, operation_type, amount, description",
    [
        ("+5000 зарплата", "income", Decimal("5000"), "зарплата"),
        ("-1200 продукты", "expense", Decimal("1200"), "продукты"),
        ("+1000.50 возврат", "income", Decimal("1000.50"), "возврат"),
        ("-199.99 кофе", "expense", Decimal("199.99"), "кофе"),
        ("+25000 зарплата за август", "income", Decimal("25000"), "зарплата за август"),
    ],
)
def test_parse_valid_transaction(text, operation_type, amount, description):
    result = parse_transaction(text)

    assert result.operation_type == operation_type
    assert result.amount == amount
    assert result.description == description


def test_amount_is_decimal_not_float():
    result = parse_transaction("+0.10 коррекция")

    assert isinstance(result.amount, Decimal)
    assert result.amount == Decimal("0.10")


def test_parser_normalizes_whitespace():
    result = parse_transaction("  -  350   кофе   с молоком  ")

    assert result.operation_type == "expense"
    assert result.amount == Decimal("350")
    assert result.description == "кофе с молоком"


def test_parser_accepts_decimal_comma_for_russian_input():
    result = parse_transaction("-199,99 транспорт")

    assert result.amount == Decimal("199.99")


@pytest.mark.parametrize(
    "text",
    [
        "hello",
        "500 salary",
        "+abc test",
        "+0 test",
        "-0 кофе",
        "+",
        "-",
        "+5000",
        "+.50 возврат",
        "+10.123 слишком точно",
        "+1e3 научная запись",
        "",
        "   ",
    ],
)
def test_parse_rejects_invalid_transaction(text):
    with pytest.raises(TransactionParseError):
        parse_transaction(text)


def test_parse_rejects_non_string_value():
    with pytest.raises(TransactionParseError):
        parse_transaction(None)


def test_parser_rejects_description_too_long():
    with pytest.raises(TransactionParseError):
        parse_transaction("+1 {}".format("а" * 501))
