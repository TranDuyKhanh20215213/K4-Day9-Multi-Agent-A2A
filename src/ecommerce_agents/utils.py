from __future__ import annotations

from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any


DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    value = value.strip()
    if not value:
        return None
    return datetime.strptime(value, DATETIME_FORMAT)


def hours_between(later: str | None, earlier: str | None) -> float | None:
    later_dt = parse_datetime(later)
    earlier_dt = parse_datetime(earlier)
    if later_dt is None or earlier_dt is None:
        return None
    return round2((later_dt - earlier_dt).total_seconds() / 3600)


def as_decimal(value: str | int | float | Decimal | None) -> Decimal:
    if value is None or value == "":
        return Decimal("0")
    return Decimal(str(value))


def round_money(value: str | int | float | Decimal | None) -> float:
    return float(as_decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def round2(value: str | int | float | Decimal | None) -> float:
    return float(as_decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def unique_preserve_order(values: list[Any]) -> list[Any]:
    seen: set[Any] = set()
    result: list[Any] = []
    for value in values:
        if value in (None, "") or value in seen:
            continue
        seen.add(value)
        result.append(value)
    return result


def sort_numeric_string_rows(rows: list[dict[str, str]], column: str) -> list[dict[str, str]]:
    return sorted(rows, key=lambda row: int(row.get(column) or 0))
