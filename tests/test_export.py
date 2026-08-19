"""Тесты CSV-экспорта без утечки чужих операций."""

import csv
import io
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy.orm import Session

from app.services.export_service import ExportService
from app.services.finance_service import FinanceService


def test_csv_headers_encoding_values_and_user_isolation(session: Session):
    service = FinanceService(session)
    own = service.create_transaction(
        1001,
        Decimal("5000"),
        "income",
        "зарплата, август",
        created_at=datetime(2026, 8, 1, 12, tzinfo=timezone.utc),
    )
    service.create_transaction(2002, Decimal("999"), "expense", "чужая операция")

    content = ExportService.to_csv_bytes(service.list_transactions(1001))

    assert content.startswith(b"\xef\xbb\xbf")
    rows = list(csv.DictReader(io.StringIO(content.decode("utf-8-sig"))))
    assert list(rows[0]) == ["id", "date", "type", "amount", "description"]
    assert rows == [
        {
            "id": str(own.id),
            "date": "2026-08-01",
            "type": "income",
            "amount": "5000.00",
            "description": "зарплата, август",
        }
    ]


def test_empty_csv_contains_header(session: Session):
    content = ExportService.to_csv_bytes([]).decode("utf-8-sig")

    assert content == "id,date,type,amount,description\r\n"


def test_csv_neutralizes_spreadsheet_formula(session: Session):
    service = FinanceService(session)
    service.create_transaction(
        1001,
        Decimal("1"),
        "expense",
        '=HYPERLINK("https://example.invalid")',
    )

    content = ExportService.to_csv_bytes(
        service.list_transactions(1001)
    ).decode("utf-8-sig")
    row = next(csv.DictReader(io.StringIO(content)))

    assert row["description"].startswith("'=HYPERLINK")


def test_csv_date_uses_business_timezone(session: Session):
    service = FinanceService(session)
    service.create_transaction(
        1001,
        Decimal("1"),
        "income",
        "новый месяц",
        created_at=datetime(2026, 8, 31, 21, 30, tzinfo=timezone.utc),
    )

    content = ExportService.to_csv_bytes(
        service.list_transactions(1001)
    ).decode("utf-8-sig")
    row = next(csv.DictReader(io.StringIO(content)))

    assert row["date"] == "2026-09-01"
