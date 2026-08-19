"""Клавиатуры Telegram-бота."""

from aiogram.types import KeyboardButton, ReplyKeyboardMarkup


def main_keyboard() -> ReplyKeyboardMarkup:
    """Вернуть компактную клавиатуру с основными отчётами."""

    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="/balance"), KeyboardButton(text="/month")],
            [KeyboardButton(text="/history"), KeyboardButton(text="/export")],
            [KeyboardButton(text="/help")],
        ],
        resize_keyboard=True,
        input_field_placeholder="Например: -350 кофе",
    )
