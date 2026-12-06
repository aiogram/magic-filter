from typing import Any, Callable

from ..helper import operand_resolver
from .base import BaseOperation


class ComparatorOperation(BaseOperation):
    __slots__ = ("right", "comparator", "_resolve_right")

    def __init__(self, right: Any, comparator: Callable[[Any, Any], bool]) -> None:
        self.right = right
        self.comparator = comparator
        self._resolve_right = operand_resolver(right)

    def resolve(self, value: Any, initial_value: Any) -> Any:
        resolve_right = self._resolve_right
        return self.comparator(value, self.right if resolve_right is None else resolve_right(initial_value))
