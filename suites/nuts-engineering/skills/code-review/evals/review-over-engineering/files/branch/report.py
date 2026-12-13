from abc import ABC, abstractmethod

from .loader import load_rows


class AmountFormatter(ABC):
    @abstractmethod
    def format(self, cents: int) -> str: ...


class DollarFormatter(AmountFormatter):
    def format(self, cents: int) -> str:
        return f"${cents / 100:.2f}"


def make_formatter(kind: str = "dollar") -> AmountFormatter:
    if kind == "dollar":
        return DollarFormatter()
    raise ValueError(kind)


def total(rows):
    return sum(r["amount"] for r in rows)


def summary(path, formatter_kind="dollar", include_header=False, retries=0):
    rows = load_rows(path)
    text = make_formatter(formatter_kind).format(total(rows))
    return ("Total: " if include_header else "") + text
