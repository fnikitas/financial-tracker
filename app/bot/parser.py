"""Разбор коротких сообщений о доходах и расходах."""

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from app.constants import MAX_DESCRIPTION_LENGTH


class TransactionParseError(ValueError):
    """Пользовательское сообщение не является финансовой операцией."""


@dataclass(frozen=True)
class ParsedTransaction:
    """Проверенные данные операции до сохранения в базе данных."""

    operation_type: str
    amount: Decimal
    description: str

    @property
    def type(self) -> str:
        """Совместимое с моделью БД имя типа операции."""

        return self.operation_type


_TRANSACTION_PATTERN = re.compile(
    r"^\s*(?P<sign>[+-])\s*(?P<amount>\d+(?:[\.,]\d{1,2})?)\s+(?P<description>.+?)\s*$",
    flags=re.DOTALL,
)


def parse_transaction(text: str) -> ParsedTransaction:
    """Разобрать строку вида ``+5000 зарплата`` или ``-350 кофе``.

    Сумма всегда возвращается положительной. Знак преобразуется в тип
    ``income`` или ``expense``. Лишние пробелы в описании схлопываются,
    чтобы в истории не появлялись визуально дублирующиеся подписи.

    Raises:
        TransactionParseError: если строка имеет неверный формат.
    """

    if not isinstance(text, str):
        raise TransactionParseError("Операция должна быть текстом.")

    match = _TRANSACTION_PATTERN.fullmatch(text)
    if match is None:
        raise TransactionParseError("Неверный формат финансовой операции.")

    amount_text = match.group("amount").replace(",", ".")
    try:
        amount = Decimal(amount_text)
    except InvalidOperation as exc:
        raise TransactionParseError("Сумма указана неверно.") from exc

    if not amount.is_finite() or amount <= 0:
        raise TransactionParseError("Сумма должна быть больше нуля.")

    description = " ".join(match.group("description").split())
    if not description:
        raise TransactionParseError("Добавьте описание операции.")
    if len(description) > MAX_DESCRIPTION_LENGTH:
        raise TransactionParseError("Описание слишком длинное.")

    operation_type = "income" if match.group("sign") == "+" else "expense"
    return ParsedTransaction(
        operation_type=operation_type,
        amount=amount,
        description=description,
    )
