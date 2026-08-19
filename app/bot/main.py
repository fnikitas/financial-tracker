"""Точка запуска Telegram-бота: ``python -m app.bot.main``."""

import asyncio
import logging
from decimal import Decimal
from typing import Any, List, Optional, Tuple, Union

from aiogram import Bot, Dispatcher
from aiogram.utils.token import (
    TokenValidationError,
    validate_token as validate_aiogram_token,
)
from sqlalchemy.orm import sessionmaker

from app.bot.handlers import create_router
from app.config import configure_logging, get_settings
from app.database.models import TransactionType
from app.services.finance_service import FinanceService

logger = logging.getLogger(__name__)


def validate_bot_token(bot_token: str) -> str:
    """Проверить токен до инициализации БД и сетевого клиента."""

    if not bot_token or bot_token == "replace_with_real_bot_token":
        raise RuntimeError("Переменная окружения BOT_TOKEN не настроена")
    try:
        validate_aiogram_token(bot_token)
    except TokenValidationError as error:
        raise RuntimeError(
            "Переменная окружения BOT_TOKEN имеет неверный формат"
        ) from error
    return bot_token


class SessionFinanceService:
    """Создавать отдельную SQLAlchemy-сессию для каждого действия бота."""

    def __init__(self, session_factory: sessionmaker) -> None:
        self.session_factory = session_factory

    def _call(self, method_name: str, *args: Any, **kwargs: Any) -> Any:
        with self.session_factory() as session:
            service = FinanceService(session)
            method = getattr(service, method_name)
            return method(*args, **kwargs)

    def ensure_user(
        self,
        telegram_id: int,
        username: Optional[str] = None,
        first_name: Optional[str] = None,
    ) -> Any:
        return self._call(
            "ensure_user",
            telegram_id,
            username=username,
            first_name=first_name,
        )

    def create_transaction(
        self,
        telegram_id: int,
        amount: Decimal,
        transaction_type: Union[TransactionType, str],
        description: str,
    ) -> Any:
        return self._call(
            "create_transaction",
            telegram_id,
            amount,
            transaction_type,
            description,
        )

    def get_balance(self, telegram_id: int) -> Any:
        return self._call("get_balance", telegram_id)

    def get_month_statistics(self, telegram_id: int) -> Any:
        return self._call("get_month_statistics", telegram_id)

    def list_transactions(
        self,
        telegram_id: int,
        limit: Optional[int] = None,
    ) -> List[Any]:
        return self._call("list_transactions", telegram_id, limit=limit)

    def delete_transaction(self, telegram_id: int, transaction_id: int) -> bool:
        return self._call("delete_transaction", telegram_id, transaction_id)


def build_services() -> Tuple[Any, Any]:
    """Собрать сервисы приложения для отдельного запуска бота.

    Импорты расположены внутри функции: API и parser можно использовать без
    создания Telegram-зависимостей и подключения к базе данных.
    """

    from app.database.database import SessionLocal, engine, init_db
    from app.services.export_service import ExportService

    init_db(engine)
    finance_service = SessionFinanceService(SessionLocal)
    export_service = ExportService()
    return finance_service, export_service


async def run_bot(bot_token: str, finance_service: Any, export_service: Any) -> None:
    """Запустить long polling с уже созданными сервисами."""

    bot_token = validate_bot_token(bot_token)

    bot = Bot(token=bot_token)
    dispatcher = Dispatcher()
    dispatcher.include_router(create_router(finance_service, export_service))

    logger.info("Telegram-бот запускается")
    try:
        await dispatcher.start_polling(bot)
    finally:
        await bot.session.close()


def main() -> None:
    """Настроить зависимости и запустить Telegram-бота."""

    settings = get_settings()
    configure_logging(settings.log_level)
    bot_token = validate_bot_token(settings.bot_token or "")
    finance_service, export_service = build_services()
    asyncio.run(
        run_bot(
            bot_token=bot_token,
            finance_service=finance_service,
            export_service=export_service,
        )
    )


if __name__ == "__main__":
    main()
