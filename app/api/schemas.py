"""Pydantic-схемы REST API."""

from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.constants import MAX_DESCRIPTION_LENGTH, MAX_MONEY_DIGITS
from app.database.models import TransactionType


class TransactionCreate(BaseModel):
    """Данные новой финансовой операции."""

    amount: Decimal = Field(
        gt=0,
        max_digits=MAX_MONEY_DIGITS,
        decimal_places=2,
    )
    type: TransactionType
    description: str = Field(min_length=1, max_length=MAX_DESCRIPTION_LENGTH)

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Описание не может быть пустым")
        return value


class TransactionUpdate(BaseModel):
    """Изменяемые поля финансовой операции."""

    amount: Optional[Decimal] = Field(
        default=None,
        gt=0,
        max_digits=MAX_MONEY_DIGITS,
        decimal_places=2,
    )
    type: Optional[TransactionType] = None
    description: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=MAX_DESCRIPTION_LENGTH,
    )

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Описание не может быть пустым")
        return value

    @model_validator(mode="after")
    def validate_non_empty_update(self) -> "TransactionUpdate":
        if self.amount is None and self.type is None and self.description is None:
            raise ValueError("Укажите хотя бы одно поле для изменения")
        return self


class TransactionResponse(BaseModel):
    """Финансовая операция в ответе API."""

    id: int
    amount: Decimal
    type: TransactionType
    description: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class BalanceResponse(BaseModel):
    """Суммарный баланс пользователя."""

    total_income: Decimal
    total_expense: Decimal
    balance: Decimal


class MonthStatisticsResponse(BalanceResponse):
    """Статистика пользователя за календарный месяц."""

    year: int
    month: int
    transaction_count: int


class HealthResponse(BaseModel):
    """Состояние сервиса."""

    status: str
    service: str
