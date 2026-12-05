from typing import Any, Callable

from ..helper import operand_resolver, resolve_if_needed
from .base import BaseOperation, Step
from .comparator import _compile_binary


class CombinationOperation(BaseOperation):
    __slots__ = (
        "right",
        "combinator",
    )

    def __init__(self, right: Any, combinator: Callable[[Any, Any], bool]) -> None:
        self.right = right
        self.combinator = combinator

    def resolve(self, value: Any, initial_value: Any) -> Any:
        return self.combinator(value, resolve_if_needed(self.right, initial_value=initial_value))

    def compile(self) -> Step:
        return _compile_binary(self.combinator, self.right)


class ImportantCombinationOperation(CombinationOperation):
    __slots__ = ()

    important = True


class RCombinationOperation(BaseOperation):
    __slots__ = (
        "left",
        "combinator",
    )

    def __init__(self, left: Any, combinator: Callable[[Any, Any], bool]) -> None:
        self.left = left
        self.combinator = combinator

    def resolve(self, value: Any, initial_value: Any) -> Any:
        return self.combinator(resolve_if_needed(self.left, initial_value), value)

    def compile(self) -> Step:
        combinator, left = self.combinator, self.left
        resolve_left = operand_resolver(left)
        if resolve_left is None:

            def step(value: Any, initial_value: Any) -> Any:
                return combinator(left, value)

        else:

            def step(value: Any, initial_value: Any) -> Any:
                return combinator(resolve_left(initial_value), value)

        return step
