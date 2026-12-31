# SPDX-FileCopyrightText: 2026-2027 ASPTechnologies Incorporation
# SPDX-License-Identifier: MIT

"""Amounts of money in any currency that is in use today."""

from decimal import Decimal

from babel.core import get_global
from babel.numbers import format_currency, get_currency_name, get_currency_precision

LOCALE = 'en_GB'
DEFAULT = 'GBP'

# Babel lists each currency a territory has had. In use: legal tender with no end date.
CURRENCIES = sorted(
    {
        code
        for uses in get_global('territory_currencies').values()
        for code, _, end, tender in uses
        if tender and not end
    }
)


def choices():
    named = [(code, f'{get_currency_name(code, locale=LOCALE)} ({code})') for code in CURRENCIES]
    return sorted(named, key=lambda choice: choice[1])


def decimals(currency):
    """How many decimals the currency has: 2 for pounds, 0 for yen, 3 for Kuwaiti dinars."""
    return get_currency_precision(currency)


def show(amount, currency):
    """An amount for people, such as £1,234.50."""
    return format_currency(Decimal(amount), currency, locale=LOCALE)


def plain(amount, currency):
    """An amount for other programs, such as 1234.50."""
    return f'{Decimal(amount):.{decimals(currency)}f}'
