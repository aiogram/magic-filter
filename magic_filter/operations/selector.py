from typing import TYPE_CHECKING, Any

from magic_filter.exceptions import RejectOperations
from magic_filter.operations.base import REJECTED, BaseOperation, Step

if TYPE_CHECKING:
    from magic_filter import MagicFilter


class SelectorOperation(BaseOperation):
    __slots__ = ("inner",)

    def __init__(self, inner: "MagicFilter"):
        self.inner = inner

    def resolve(self, value: Any, initial_value: Any) -> Any:
        if self.inner.resolve(value):
            return value
        raise RejectOperations()

    def compile(self) -> Step:
        resolve = self.inner.resolve

        def step(value: Any, initial_value: Any) -> Any:
            return value if resolve(value) else REJECTED

        return step
