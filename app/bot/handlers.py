"""Обработчики сообщений Telegram-бота."""

import logging
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from io import BytesIO, StringIO
from pathlib import Path
from typing import Any, Iterable, List, Mapping, Optional

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.filters.command import CommandObject
from aiogram.types import BufferedInputFile, Message

from app.bot.keyboards import main_keyboard
from app.bot.parser import TransactionParseError, parse_transaction
from app.config import get_settings

logger = logging.getLogger(__name__)

OPERATION_HELP = (
    "Не удалось распознать операцию.\n\n"
    "Используйте формат:\n"
    "+5000 зарплата\n"
    "-1200 продукты"
)

HELP_TEXT = (
    "Как пользоваться финансовым трекером\n\n"
    "Доход: +5000 зарплата\n"
    "Расход: -1200 продукты\n\n"
    "Доступные команды:\n"
    "/balance — текущий баланс\n"
    "/month — статистика за текущий месяц\n"
    "/history — последние 10 операций\n"
    "/delete ID — удалить свою операцию\n"
    "/export — выгрузить операции в CSV\n"
    "/help — показать эту справку"
)

MONTH_NAMES = (
    "",
    "январь",
    "февраль",
    "март",
    "апрель",
    "май",
    "июнь",
    "июль",
    "август",
    "сентябрь",
    "октябрь",
    "ноябрь",
    "декабрь",
)

TELEGRAM_SAFE_MESSAGE_LENGTH = 4000


def _value(source: Any, *names: str, default: Any = None) -> Any:
    """Прочитать значение из DTO, ORM-объекта или словаря."""

    if isinstance(source, Mapping):
        for name in names:
            if name in source:
                return source[name]
        return default

    for name in names:
        if hasattr(source, name):
            return getattr(source, name)
    return default


def _decimal(value: Any) -> Decimal:
    if value is None:
        return Decimal("0")
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        logger.warning("Не удалось преобразовать денежное значение %r", value)
        return Decimal("0")


def format_money(value: Any, signed: bool = False) -> str:
    """Отформатировать сумму без потери десятичной точности."""

    amount = _decimal(value)
    sign = ""
    if signed:
        sign = "+" if amount >= 0 else "-"
        amount = abs(amount)

    amount = amount.quantize(Decimal("0.01"))
    if amount == amount.to_integral_value():
        rendered = format(amount, ",.0f").replace(",", " ")
    else:
        rendered = format(amount, ",.2f")
        rendered = rendered.replace(",", " ").replace(".", ",")
    return "{}{} ₽".format(sign, rendered)


def _statistics_values(statistics: Any) -> tuple:
    income = _decimal(_value(statistics, "income", "total_income", default=0))
    expenses = _decimal(
        _value(statistics, "expenses", "expense", "total_expense", "total_expenses", default=0)
    )
    balance = _value(statistics, "balance", default=None)
    if balance is None:
        balance = income - expenses
    count = int(_value(statistics, "count", "transaction_count", "operations_count", default=0))
    return income, expenses, _decimal(balance), count


def _transaction_type(transaction: Any) -> str:
    value = _value(transaction, "operation_type", "type", default="")
    return getattr(value, "value", value)


def _transaction_line(transaction: Any) -> str:
    transaction_id = _value(transaction, "id", default="?")
    operation_type = _transaction_type(transaction)
    amount = _decimal(_value(transaction, "amount", default=0))
    signed_amount = amount if operation_type == "income" else -amount
    description = str(_value(transaction, "description", default="Без описания"))
    created_at = _value(transaction, "created_at", default=None)
    date_suffix = ""
    if isinstance(created_at, datetime):
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        business_timezone = timezone(
            timedelta(hours=get_settings().utc_offset_hours)
        )
        local_created_at = created_at.astimezone(business_timezone)
        date_suffix = " · {}".format(local_created_at.strftime("%d.%m.%Y"))
    elif isinstance(created_at, date):
        date_suffix = " · {}".format(created_at.strftime("%d.%m.%Y"))
    return "#{}  {} — {}{}".format(
        transaction_id,
        format_money(signed_amount, signed=True),
        description,
        date_suffix,
    )


def _history_messages(lines: Iterable[str]) -> List[str]:
    """Разбить длинную историю на сообщения в пределах лимита Telegram."""

    messages: List[str] = []
    current = "Последние операции:"
    for line in lines:
        candidate = "{}\n\n{}".format(current, line)
        if len(candidate) <= TELEGRAM_SAFE_MESSAGE_LENGTH:
            current = candidate
            continue
        messages.append(current)
        current = "Продолжение истории:\n\n{}".format(line)
    messages.append(current)
    return messages


def _export_bytes(exported: Any) -> bytes:
    """Нормализовать результат ExportService для BufferedInputFile."""

    if isinstance(exported, bytes):
        return exported
    if isinstance(exported, bytearray):
        return bytes(exported)
    if isinstance(exported, str):
        return exported.encode("utf-8-sig")
    if isinstance(exported, StringIO):
        return exported.getvalue().encode("utf-8-sig")
    if isinstance(exported, BytesIO):
        return exported.getvalue()
    if isinstance(exported, Path):
        return exported.read_bytes()
    raise TypeError("ExportService должен вернуть bytes, строку, поток или Path")


def _telegram_id(message: Message) -> Optional[int]:
    return message.from_user.id if message.from_user is not None else None


async def _missing_user(message: Message) -> None:
    await message.answer("Не удалось определить пользователя Telegram. Попробуйте написать боту лично.")


def _ensure_user(finance_service: Any, message: Message) -> Optional[int]:
    telegram_id = _telegram_id(message)
    if telegram_id is None:
        return None

    user = message.from_user
    finance_service.ensure_user(
        telegram_id=telegram_id,
        username=user.username if user is not None else None,
        first_name=user.first_name if user is not None else None,
    )
    return telegram_id


def _call_export(export_service: Any, transactions: Iterable[Any]) -> Any:
    """Вызвать явный метод экспортного сервиса.

    Основной контракт — ``export(transactions)``. Поддержка
    ``export_transactions`` оставлена для простого подключения реализации,
    где имя метода более предметное.
    """

    if hasattr(export_service, "export"):
        return export_service.export(transactions=transactions)
    if hasattr(export_service, "export_transactions"):
        return export_service.export_transactions(transactions)
    raise TypeError("В ExportService отсутствует метод export")


def create_router(finance_service: Any, export_service: Any) -> Router:
    """Создать router с внедрёнными синхронными сервисами приложения."""

    router = Router(name="financial_tracker_bot")

    @router.message(CommandStart())
    async def start_handler(message: Message) -> None:
        try:
            telegram_id = _ensure_user(finance_service, message)
            if telegram_id is None:
                await _missing_user(message)
                return
        except Exception:
            logger.exception("Ошибка регистрации пользователя Telegram")
            await message.answer("Не удалось запустить трекер. Попробуйте ещё раз позже.")
            return

        await message.answer(
            "Привет!\n\n"
            "Я помогу вести простой учёт личных финансов.\n\n"
            "Добавить доход:\n"
            "+5000 зарплата\n\n"
            "Добавить расход:\n"
            "-1200 продукты\n\n"
            "Нажмите /help, чтобы увидеть все команды.",
            reply_markup=main_keyboard(),
        )

    @router.message(Command("help"))
    async def help_handler(message: Message) -> None:
        await message.answer(HELP_TEXT, reply_markup=main_keyboard())

    @router.message(Command("balance"))
    async def balance_handler(message: Message) -> None:
        try:
            telegram_id = _ensure_user(finance_service, message)
            if telegram_id is None:
                await _missing_user(message)
                return
            statistics = finance_service.get_balance(telegram_id=telegram_id)
            income, expenses, balance, _ = _statistics_values(statistics)
        except Exception:
            logger.exception("Ошибка расчёта баланса")
            await message.answer("Не удалось рассчитать баланс. Попробуйте ещё раз позже.")
            return

        await message.answer(
            "Доходы: {}\nРасходы: {}\nБаланс: {}".format(
                format_money(income),
                format_money(expenses),
                format_money(balance),
            )
        )

    @router.message(Command("month"))
    async def month_handler(message: Message) -> None:
        try:
            telegram_id = _ensure_user(finance_service, message)
            if telegram_id is None:
                await _missing_user(message)
                return
            statistics = finance_service.get_month_statistics(telegram_id=telegram_id)
            income, expenses, balance, count = _statistics_values(statistics)
        except Exception:
            logger.exception("Ошибка расчёта месячной статистики")
            await message.answer("Не удалось получить статистику. Попробуйте ещё раз позже.")
            return

        today = date.today()
        selected_month = int(_value(statistics, "month", default=today.month))
        selected_year = int(_value(statistics, "year", default=today.year))
        await message.answer(
            "Статистика за {} {}\n\n"
            "Доходы: {}\n"
            "Расходы: {}\n"
            "Баланс: {}\n"
            "Операций: {}".format(
                MONTH_NAMES[selected_month],
                selected_year,
                format_money(income),
                format_money(expenses),
                format_money(balance),
                count,
            )
        )

    @router.message(Command("history"))
    async def history_handler(message: Message) -> None:
        try:
            telegram_id = _ensure_user(finance_service, message)
            if telegram_id is None:
                await _missing_user(message)
                return
            transactions = list(finance_service.list_transactions(telegram_id=telegram_id, limit=10))
        except Exception:
            logger.exception("Ошибка получения истории операций")
            await message.answer("Не удалось получить историю. Попробуйте ещё раз позже.")
            return

        if not transactions:
            await message.answer("История пока пуста.\n\nДобавьте первую операцию, например: -350 кофе")
            return

        for history_message in _history_messages(
            _transaction_line(transaction) for transaction in transactions
        ):
            await message.answer(history_message)

    @router.message(Command("delete"))
    async def delete_handler(message: Message, command: CommandObject) -> None:
        raw_id = (command.args or "").strip()
        try:
            transaction_id = int(raw_id)
            if transaction_id <= 0:
                raise ValueError
        except ValueError:
            await message.answer("Укажите номер операции, например: /delete 15")
            return

        try:
            telegram_id = _ensure_user(finance_service, message)
            if telegram_id is None:
                await _missing_user(message)
                return
            deleted = finance_service.delete_transaction(
                telegram_id=telegram_id,
                transaction_id=transaction_id,
            )
        except Exception:
            logger.exception("Ошибка удаления операции %s", transaction_id)
            await message.answer("Не удалось удалить операцию. Попробуйте ещё раз позже.")
            return

        if not deleted:
            await message.answer("Операция не найдена или принадлежит другому пользователю.")
            return
        await message.answer("Операция #{} удалена.".format(transaction_id))

    @router.message(Command("export"))
    async def export_handler(message: Message) -> None:
        try:
            telegram_id = _ensure_user(finance_service, message)
            if telegram_id is None:
                await _missing_user(message)
                return
            transactions = list(finance_service.list_transactions(telegram_id=telegram_id))
            if not transactions:
                await message.answer("Экспортировать пока нечего: история операций пуста.")
                return
            exported = _call_export(export_service, transactions)
            data = _export_bytes(exported)
        except Exception:
            logger.exception("Ошибка экспорта операций")
            await message.answer("Не удалось подготовить CSV-файл. Попробуйте ещё раз позже.")
            return

        filename = "transactions_{}_{}.csv".format(telegram_id, date.today().isoformat())
        await message.answer_document(
            BufferedInputFile(data, filename=filename),
            caption="Готово: в файле только ваши операции.",
        )

    @router.message(F.text)
    async def transaction_handler(message: Message) -> None:
        try:
            parsed = parse_transaction(message.text or "")
        except TransactionParseError:
            await message.answer(OPERATION_HELP)
            return

        try:
            telegram_id = _ensure_user(finance_service, message)
            if telegram_id is None:
                await _missing_user(message)
                return
            transaction = finance_service.create_transaction(
                telegram_id=telegram_id,
                amount=parsed.amount,
                transaction_type=parsed.operation_type,
                description=parsed.description,
            )
        except (ValueError, InvalidOperation):
            logger.info("Сервис отклонил операцию пользователя %s", _telegram_id(message))
            await message.answer(OPERATION_HELP)
            return
        except Exception:
            logger.exception("Ошибка сохранения финансовой операции")
            await message.answer("Не удалось сохранить операцию. Попробуйте ещё раз позже.")
            return

        saved_amount = _value(transaction, "amount", default=parsed.amount)
        label = "Доход" if parsed.operation_type == "income" else "Расход"
        await message.answer(
            "✅ {} {} добавлен.\n\nОписание: {}".format(
                label,
                format_money(saved_amount),
                parsed.description,
            )
        )

    return router
