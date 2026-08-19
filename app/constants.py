"""Общие ограничения предметной области."""

from decimal import Decimal


MAX_MONEY_DIGITS = 14
MAX_AMOUNT = Decimal("999999999999.99")
MAX_DESCRIPTION_LENGTH = 500
