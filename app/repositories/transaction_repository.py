"""SQLAlchemy-репозиторий пользователей и финансовых операций."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.sql import Select

from app.database.models import Transaction, TransactionType, User


class TransactionRepository:
    """Выполнять операции с данными без самостоятельного commit сессии."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get_user_by_telegram_id(self, telegram_id: int) -> Optional[User]:
        statement = select(User).where(User.telegram_id == telegram_id)
        return self.session.scalar(statement)

    def ensure_user(
        self,
        telegram_id: int,
        username: Optional[str] = None,
        first_name: Optional[str] = None,
    ) -> User:
        user = self.get_user_by_telegram_id(telegram_id)
        if user is None:
            user = User(
                telegram_id=telegram_id,
                username=username,
                first_name=first_name,
            )
            self.session.add(user)
            self.session.flush()
            return user

        if username is not None:
            user.username = username
        if first_name is not None:
            user.first_name = first_name
        self.session.flush()
        return user

    def create_transaction(
        self,
        user_id: int,
        amount: Decimal,
        transaction_type: TransactionType,
        description: str,
        created_at: Optional[datetime] = None,
    ) -> Transaction:
        transaction = Transaction(
            user_id=user_id,
            amount=amount,
            type=transaction_type,
            description=description,
        )
        if created_at is not None:
            transaction.created_at = created_at
        self.session.add(transaction)
        self.session.flush()
        return transaction

    def get_transaction(
        self,
        user_id: int,
        transaction_id: int,
    ) -> Optional[Transaction]:
        statement = select(Transaction).where(
            Transaction.id == transaction_id,
            Transaction.user_id == user_id,
        )
        return self.session.scalar(statement)

    def list_transactions(
        self,
        user_id: int,
        limit: Optional[int] = None,
        start: Optional[datetime] = None,
        end: Optional[datetime] = None,
    ) -> List[Transaction]:
        statement = self._filtered_transactions(user_id, start=start, end=end)
        statement = statement.order_by(Transaction.created_at.desc(), Transaction.id.desc())
        if limit is not None:
            statement = statement.limit(limit)
        return list(self.session.scalars(statement).all())

    def update_transaction(
        self,
        user_id: int,
        transaction_id: int,
        amount: Optional[Decimal] = None,
        transaction_type: Optional[TransactionType] = None,
        description: Optional[str] = None,
    ) -> Optional[Transaction]:
        transaction = self.get_transaction(user_id, transaction_id)
        if transaction is None:
            return None

        if amount is not None:
            transaction.amount = amount
        if transaction_type is not None:
            transaction.type = transaction_type
        if description is not None:
            transaction.description = description
        self.session.flush()
        return transaction

    def delete_transaction(self, user_id: int, transaction_id: int) -> bool:
        transaction = self.get_transaction(user_id, transaction_id)
        if transaction is None:
            return False
        self.session.delete(transaction)
        self.session.flush()
        return True

    def calculate_totals(
        self,
        user_id: int,
        start: Optional[datetime] = None,
        end: Optional[datetime] = None,
    ) -> Tuple[Decimal, Decimal, int]:
        filters = [Transaction.user_id == user_id]
        if start is not None:
            filters.append(Transaction.created_at >= start)
        if end is not None:
            filters.append(Transaction.created_at < end)

        statement = select(Transaction.type, Transaction.amount).where(*filters)
        income = Decimal("0.00")
        expense = Decimal("0.00")
        count = 0
        for transaction_type, amount in self.session.execute(statement):
            if transaction_type == TransactionType.INCOME:
                income += Decimal(amount)
            else:
                expense += Decimal(amount)
            count += 1
        return income, expense, count

    @staticmethod
    def _filtered_transactions(
        user_id: int,
        start: Optional[datetime] = None,
        end: Optional[datetime] = None,
    ) -> Select:
        statement = select(Transaction).where(Transaction.user_id == user_id)
        if start is not None:
            statement = statement.where(Transaction.created_at >= start)
        if end is not None:
            statement = statement.where(Transaction.created_at < end)
        return statement
