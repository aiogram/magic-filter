from typing import Any, Dict, Tuple

from .base import REJECTED, BaseOperation


class CallOperation(BaseOperation):
    __slots__ = ("args", "kwargs")

    def __init__(self, args: Tuple[Any, ...], kwargs: Dict[str, Any]):
        self.args = args
        self.kwargs = kwargs

    def resolve(self, value: Any, initial_value: Any) -> Any:
        if not callable(value):
            return REJECTED
        if self.kwargs:
            return value(*self.args, **self.kwargs)
        return value(*self.args)
