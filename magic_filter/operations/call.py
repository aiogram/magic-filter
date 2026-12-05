from typing import Any, Dict, Tuple

from ..exceptions import RejectOperations
from .base import REJECTED, BaseOperation, Step


class CallOperation(BaseOperation):
    __slots__ = ("args", "kwargs")

    def __init__(self, args: Tuple[Any, ...], kwargs: Dict[str, Any]):
        self.args = args
        self.kwargs = kwargs

    def resolve(self, value: Any, initial_value: Any) -> Any:
        if not callable(value):
            raise RejectOperations(TypeError(f"{value} is not callable"))
        return value(*self.args, **self.kwargs)

    def compile(self) -> Step:
        args, kwargs = self.args, self.kwargs

        def step(value: Any, initial_value: Any) -> Any:
            if not callable(value):
                return REJECTED
            return value(*args, **kwargs)

        return step
