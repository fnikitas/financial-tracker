"""CSV-экспорт предварительно отфильтрованных операций пользователя."""

from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Iterable

from app.config import get_settings
from app.database.models import Transaction, TransactionType


class ExportService:
    HEADER = ("id", "date", "type", "amount", "description")

    @classmethod
    def to_csv_text(cls, transactions: Iterable[Transaction]) -> str:
        """Сериализовать операции в корректный CSV-текст."""

        output = io.StringIO(newline="")
        writer = csv.writer(output, lineterminator="\r\n")
        writer.writerow(cls.HEADER)
        for transaction in transactions:
            writer.writerow(
                (
                    transaction.id,
                    cls._format_datetime(transaction.created_at),
                    cls._format_type(transaction.type),
                    cls._format_amount(transaction.amount),
                    cls._safe_spreadsheet_text(transaction.description),
                )
            )
        return output.getvalue()

    @classmethod
    def to_csv_bytes(
        cls,
        transactions: Iterable[Transaction],
        include_bom: bool = True,
    ) -> bytes:
        """Вернуть UTF-8 CSV; по умолчанию добавить BOM для совместимости с Excel."""

        encoding = "utf-8-sig" if include_bom else "utf-8"
        return cls.to_csv_text(transactions).encode(encoding)

    @classmethod
    def generate_csv(cls, transactions: Iterable[Transaction]) -> bytes:
        """Вернуть готовое содержимое CSV-файла для отправки через Telegram."""

        return cls.to_csv_bytes(transactions)

    @classmethod
    def export_transactions(cls, transactions: Iterable[Transaction]) -> bytes:
        """Экспортировать переданный набор операций в UTF-8 BOM CSV."""

        return cls.to_csv_bytes(transactions)

    @classmethod
    def export(
        cls,
        transactions: Iterable[Transaction],
    ) -> bytes:
        """Экспортировать уже изолированные сервисом операции пользователя."""

        return cls.to_csv_bytes(transactions)

    @staticmethod
    def _format_datetime(value: datetime) -> str:
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        business_timezone = timezone(
            timedelta(hours=get_settings().utc_offset_hours)
        )
        return value.astimezone(business_timezone).date().isoformat()

    @staticmethod
    def _format_type(value: TransactionType) -> str:
        return value.value if isinstance(value, TransactionType) else str(value)

    @staticmethod
    def _format_amount(value: Decimal) -> str:
        return format(Decimal(value), ".2f")

    @staticmethod
    def _safe_spreadsheet_text(value: str) -> str:
        """Не позволить Excel интерпретировать описание как формулу."""

        if value and value[0] in ("=", "+", "-", "@"):
            return "'{}".format(value)
        return value


def export_transactions_to_csv(transactions: Iterable[Transaction]) -> bytes:
    """Вернуть набор операций как UTF-8 BOM CSV через функциональный интерфейс."""

    return ExportService.to_csv_bytes(transactions)
