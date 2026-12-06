from typing import Any, Callable

from ..helper import operand_resolver
from .base import BaseOperation


class CombinationOperation(BaseOperation):
    __slots__ = ("right", "combinator", "_resolve_right")

    def __init__(self, right: Any, combinator: Callable[[Any, Any], bool]) -> None:
        self.right = right
        self.combinator = combinator
        self._resolve_right = operand_resolver(right)

    def resolve(self, value: Any, initial_value: Any) -> Any:
        resolve_right = self._resolve_right
        return self.combinator(value, self.right if resolve_right is None else resolve_right(initial_value))


class ImportantCombinationOperation(CombinationOperation):
    __slots__ = ()

    important = True


class RCombinationOperation(BaseOperation):
    __slots__ = ("left", "combinator", "_resolve_left")

    def __init__(self, left: Any, combinator: Callable[[Any, Any], bool]) -> None:
        self.left = left
        self.combinator = combinator
        self._resolve_left = operand_resolver(left)

    def resolve(self, value: Any, initial_value: Any) -> Any:
        resolve_left = self._resolve_left
        return self.combinator(self.left if resolve_left is None else resolve_left(initial_value), value)
