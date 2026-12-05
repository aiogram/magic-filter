from typing import Any, Callable

from ..helper import operand_resolver, resolve_if_needed
from .base import BaseOperation, Step


class ComparatorOperation(BaseOperation):
    __slots__ = (
        "right",
        "comparator",
    )

    def __init__(self, right: Any, comparator: Callable[[Any, Any], bool]) -> None:
        self.right = right
        self.comparator = comparator

    def resolve(self, value: Any, initial_value: Any) -> Any:
        return self.comparator(value, resolve_if_needed(self.right, initial_value=initial_value))

    def compile(self) -> Step:
        return _compile_binary(self.comparator, self.right)


def _compile_binary(func: Callable[[Any, Any], Any], right: Any) -> Step:
    resolve_right = operand_resolver(right)
    if resolve_right is None:

        def step(value: Any, initial_value: Any) -> Any:
            return func(value, right)

    else:

        def step(value: Any, initial_value: Any) -> Any:
            return func(value, resolve_right(initial_value))

    return step
