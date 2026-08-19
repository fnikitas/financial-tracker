"""Бизнес-правила, общие для Telegram-бота и REST API."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import List, Optional, Union

from sqlalchemy.orm import Session

from app.config import get_settings
from app.constants import MAX_AMOUNT, MAX_DESCRIPTION_LENGTH
from app.database.models import Transaction, TransactionType, User
from app.repositories.transaction_repository import TransactionRepository


ZERO = Decimal("0.00")


@dataclass(frozen=True)
class BalanceSummary:
    total_income: Decimal
    total_expense: Decimal
    balance: Decimal

    @property
    def income(self) -> Decimal:
        return self.total_income

    @property
    def expense(self) -> Decimal:
        return self.total_expense


@dataclass(frozen=True)
class MonthStatistics:
    year: int
    month: int
    total_income: Decimal
    total_expense: Decimal
    balance: Decimal
    transaction_count: int

    @property
    def income(self) -> Decimal:
        return self.total_income

    @property
    def expense(self) -> Decimal:
        return self.total_expense

    @property
    def count(self) -> int:
        return self.transaction_count


class FinanceService:
    """Проверять ввод, владение операциями и границы транзакций БД."""

    def __init__(
        self,
        session: Session,
        timezone_offset_hours: Optional[int] = None,
    ) -> None:
        self.session = session
        self.repository = TransactionRepository(session)
        offset = (
            get_settings().utc_offset_hours
            if timezone_offset_hours is None
            else timezone_offset_hours
        )
        if not isinstance(offset, int) or isinstance(offset, bool) or not -12 <= offset <= 14:
            raise ValueError("Timezone offset must be an integer between -12 and 14")
        self.business_timezone = timezone(timedelta(hours=offset))

    def ensure_user(
        self,
        telegram_id: int,
        username: Optional[str] = None,
        first_name: Optional[str] = None,
    ) -> User:
        checked_telegram_id = self._validate_telegram_id(telegram_id)
        try:
            user = self.repository.ensure_user(
                checked_telegram_id,
                username=self._normalise_optional_text(username),
                first_name=self._normalise_optional_text(first_name),
            )
            self.session.commit()
            return user
        except Exception:
            self.session.rollback()
            raise

    def create_transaction(
        self,
        telegram_id: int,
        amount: Union[Decimal, int, float, str],
        transaction_type: Union[TransactionType, str],
        description: str,
        created_at: Optional[datetime] = None,
    ) -> Transaction:
        checked_telegram_id = self._validate_telegram_id(telegram_id)
        checked_amount = self._validate_amount(amount)
        checked_type = self._validate_transaction_type(transaction_type)
        checked_description = self._validate_description(description)
        checked_created_at = self._normalise_datetime(created_at)

        try:
            user = self.repository.ensure_user(checked_telegram_id)
            transaction = self.repository.create_transaction(
                user.id,
                checked_amount,
                checked_type,
                checked_description,
                created_at=checked_created_at,
            )
            self.session.commit()
            return transaction
        except Exception:
            self.session.rollback()
            raise

    def get_transaction(
        self,
        telegram_id: int,
        transaction_id: int,
    ) -> Optional[Transaction]:
        user = self.repository.get_user_by_telegram_id(
            self._validate_telegram_id(telegram_id)
        )
        if user is None:
            return None
        return self.repository.get_transaction(user.id, self._validate_id(transaction_id))

    def list_transactions(
        self,
        telegram_id: int,
        limit: Optional[int] = None,
    ) -> List[Transaction]:
        checked_limit = self._validate_limit(limit)
        user = self.repository.get_user_by_telegram_id(
            self._validate_telegram_id(telegram_id)
        )
        if user is None:
            return []
        return self.repository.list_transactions(user.id, limit=checked_limit)

    def get_history(self, telegram_id: int, limit: int = 10) -> List[Transaction]:
        return self.list_transactions(telegram_id, limit=limit)

    def update_transaction(
        self,
        telegram_id: int,
        transaction_id: int,
        amount: Optional[Union[Decimal, int, float, str]] = None,
        transaction_type: Optional[Union[TransactionType, str]] = None,
        description: Optional[str] = None,
    ) -> Optional[Transaction]:
        checked_telegram_id = self._validate_telegram_id(telegram_id)
        checked_transaction_id = self._validate_id(transaction_id)
        checked_amount = self._validate_amount(amount) if amount is not None else None
        checked_type = (
            self._validate_transaction_type(transaction_type)
            if transaction_type is not None
            else None
        )
        checked_description = (
            self._validate_description(description) if description is not None else None
        )

        user = self.repository.get_user_by_telegram_id(checked_telegram_id)
        if user is None:
            return None
        try:
            transaction = self.repository.update_transaction(
                user.id,
                checked_transaction_id,
                amount=checked_amount,
                transaction_type=checked_type,
                description=checked_description,
            )
            if transaction is not None:
                self.session.commit()
            return transaction
        except Exception:
            self.session.rollback()
            raise

    def delete_transaction(self, telegram_id: int, transaction_id: int) -> bool:
        checked_telegram_id = self._validate_telegram_id(telegram_id)
        checked_transaction_id = self._validate_id(transaction_id)
        user = self.repository.get_user_by_telegram_id(checked_telegram_id)
        if user is None:
            return False
        try:
            deleted = self.repository.delete_transaction(user.id, checked_transaction_id)
            if deleted:
                self.session.commit()
            return deleted
        except Exception:
            self.session.rollback()
            raise

    def get_balance(self, telegram_id: int) -> BalanceSummary:
        user = self.repository.get_user_by_telegram_id(
            self._validate_telegram_id(telegram_id)
        )
        if user is None:
            return BalanceSummary(ZERO, ZERO, ZERO)
        income, expense, _ = self.repository.calculate_totals(user.id)
        return BalanceSummary(income, expense, income - expense)

    def get_month_statistics(
        self,
        telegram_id: int,
        year: Optional[int] = None,
        month: Optional[int] = None,
    ) -> MonthStatistics:
        now = datetime.now(self.business_timezone)
        selected_year = now.year if year is None else year
        selected_month = now.month if month is None else month
        if not isinstance(selected_year, int) or isinstance(selected_year, bool):
            raise ValueError("Year must be an integer")
        if not 1 <= selected_year <= 9999:
            raise ValueError("Year must be between 1 and 9999")
        if not isinstance(selected_month, int) or isinstance(selected_month, bool):
            raise ValueError("Month must be an integer")
        if not 1 <= selected_month <= 12:
            raise ValueError("Month must be between 1 and 12")

        local_start = datetime(
            selected_year,
            selected_month,
            1,
            tzinfo=self.business_timezone,
        )
        try:
            start = local_start.astimezone(timezone.utc)
        except OverflowError:
            # Часть первого локального дня лежит до минимальной даты Python;
            # сохранённых операций там быть не может, поэтому граница сжимается.
            start = datetime.min.replace(tzinfo=timezone.utc)
        if selected_year == 9999 and selected_month == 12:
            utc_offset = self.business_timezone.utcoffset(None) or timedelta(0)
            if utc_offset > timedelta(0):
                end = datetime(
                    9999,
                    12,
                    31,
                    tzinfo=timezone.utc,
                ) + (timedelta(days=1) - utc_offset)
            else:
                end = None
        elif selected_month == 12:
            local_end = datetime(
                selected_year + 1,
                1,
                1,
                tzinfo=self.business_timezone,
            )
            end = local_end.astimezone(timezone.utc)
        else:
            local_end = datetime(
                selected_year,
                selected_month + 1,
                1,
                tzinfo=self.business_timezone,
            )
            end = local_end.astimezone(timezone.utc)

        user = self.repository.get_user_by_telegram_id(
            self._validate_telegram_id(telegram_id)
        )
        if user is None:
            income, expense, count = ZERO, ZERO, 0
        else:
            income, expense, count = self.repository.calculate_totals(
                user.id,
                start=start,
                end=end,
            )
        return MonthStatistics(
            year=selected_year,
            month=selected_month,
            total_income=income,
            total_expense=expense,
            balance=income - expense,
            transaction_count=count,
        )

    @staticmethod
    def _validate_telegram_id(telegram_id: int) -> int:
        if not isinstance(telegram_id, int) or isinstance(telegram_id, bool):
            raise ValueError("Telegram ID must be an integer")
        if telegram_id <= 0:
            raise ValueError("Telegram ID must be positive")
        return telegram_id

    @staticmethod
    def _validate_id(value: int) -> int:
        if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
            raise ValueError("Transaction ID must be a positive integer")
        return value

    @staticmethod
    def _validate_limit(limit: Optional[int]) -> Optional[int]:
        if limit is None:
            return None
        if not isinstance(limit, int) or isinstance(limit, bool) or limit <= 0:
            raise ValueError("Limit must be a positive integer")
        return limit

    @staticmethod
    def _validate_amount(value: Union[Decimal, int, float, str]) -> Decimal:
        if isinstance(value, bool):
            raise ValueError("Amount must be a positive decimal value")
        try:
            amount = Decimal(str(value))
        except (InvalidOperation, ValueError):
            raise ValueError("Amount must be a positive decimal value")
        if not amount.is_finite() or amount <= 0:
            raise ValueError("Amount must be greater than zero")
        if amount > MAX_AMOUNT:
            raise ValueError("Amount is too large")
        if amount.as_tuple().exponent < -2:
            raise ValueError("Amount may contain at most two decimal places")
        return amount.quantize(Decimal("0.01"))

    @staticmethod
    def _validate_transaction_type(
        value: Union[TransactionType, str],
    ) -> TransactionType:
        if isinstance(value, TransactionType):
            return value
        try:
            return TransactionType(value)
        except (TypeError, ValueError):
            raise ValueError("Transaction type must be 'income' or 'expense'")

    @staticmethod
    def _validate_description(description: str) -> str:
        if not isinstance(description, str):
            raise ValueError("Description must be text")
        cleaned = description.strip()
        if not cleaned:
            raise ValueError("Description must not be empty")
        if len(cleaned) > MAX_DESCRIPTION_LENGTH:
            raise ValueError("Description is too long")
        return cleaned

    @staticmethod
    def _normalise_optional_text(value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("User metadata must be text")
        cleaned = value.strip()
        return cleaned or None

    @staticmethod
    def _normalise_datetime(value: Optional[datetime]) -> Optional[datetime]:
        if value is None:
            return None
        if not isinstance(value, datetime):
            raise ValueError("created_at must be a datetime")
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
