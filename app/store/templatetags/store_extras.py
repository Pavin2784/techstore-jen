from decimal import Decimal, InvalidOperation

from django import template

register = template.Library()


@register.filter
def money(value):
    """12999.00 -> '12,999'   12999.50 -> '12,999.50'"""
    try:
        amount = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        return value
    text = f"{amount:,.2f}"
    return text[:-3] if text.endswith(".00") else text
