"""Маршруты REST API."""

from typing import Generator, List

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import PositiveInt
from sqlalchemy.orm import Session

from app.api.schemas import (
    BalanceResponse,
    MonthStatisticsResponse,
    TransactionCreate,
    TransactionResponse,
    TransactionUpdate,
)
from app.services.finance_service import FinanceService


router = APIRouter(prefix="/api/v1", tags=["Финансовые операции"])


def get_session(request: Request) -> Generator[Session, None, None]:
    """Открыть сессию из фабрики, настроенной приложением."""

    session = request.app.state.session_factory()
    try:
        yield session
    finally:
        session.close()


@router.get(
    "/users/{telegram_id}/transactions",
    response_model=List[TransactionResponse],
    summary="Получить операции пользователя",
)
def list_transactions(
    telegram_id: PositiveInt,
    session: Session = Depends(get_session),
) -> List[TransactionResponse]:
    return FinanceService(session).list_transactions(telegram_id)


@router.post(
    "/users/{telegram_id}/transactions",
    response_model=TransactionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Создать операцию",
)
def create_transaction(
    telegram_id: PositiveInt,
    payload: TransactionCreate,
    session: Session = Depends(get_session),
) -> TransactionResponse:
    return FinanceService(session).create_transaction(
        telegram_id=telegram_id,
        amount=payload.amount,
        transaction_type=payload.type,
        description=payload.description,
    )


@router.get(
    "/users/{telegram_id}/transactions/{transaction_id}",
    response_model=TransactionResponse,
    summary="Получить одну операцию",
)
def get_transaction(
    telegram_id: PositiveInt,
    transaction_id: PositiveInt,
    session: Session = Depends(get_session),
) -> TransactionResponse:
    transaction = FinanceService(session).get_transaction(
        telegram_id,
        transaction_id,
    )
    if transaction is None:
        raise HTTPException(status_code=404, detail="Операция не найдена")
    return transaction


@router.put(
    "/users/{telegram_id}/transactions/{transaction_id}",
    response_model=TransactionResponse,
    summary="Изменить операцию",
)
def update_transaction(
    telegram_id: PositiveInt,
    transaction_id: PositiveInt,
    payload: TransactionUpdate,
    session: Session = Depends(get_session),
) -> TransactionResponse:
    transaction = FinanceService(session).update_transaction(
        telegram_id=telegram_id,
        transaction_id=transaction_id,
        amount=payload.amount,
        transaction_type=payload.type,
        description=payload.description,
    )
    if transaction is None:
        raise HTTPException(status_code=404, detail="Операция не найдена")
    return transaction


@router.delete(
    "/users/{telegram_id}/transactions/{transaction_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Удалить операцию",
)
def delete_transaction(
    telegram_id: PositiveInt,
    transaction_id: PositiveInt,
    session: Session = Depends(get_session),
) -> Response:
    deleted = FinanceService(session).delete_transaction(
        telegram_id,
        transaction_id,
    )
    if not deleted:
        raise HTTPException(status_code=404, detail="Операция не найдена")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/users/{telegram_id}/balance",
    response_model=BalanceResponse,
    summary="Получить баланс",
)
def get_balance(
    telegram_id: PositiveInt,
    session: Session = Depends(get_session),
) -> BalanceResponse:
    return FinanceService(session).get_balance(telegram_id)


@router.get(
    "/users/{telegram_id}/statistics/month",
    response_model=MonthStatisticsResponse,
    summary="Получить статистику за месяц",
)
def get_month_statistics(
    telegram_id: PositiveInt,
    session: Session = Depends(get_session),
) -> MonthStatisticsResponse:
    return FinanceService(session).get_month_statistics(telegram_id)
