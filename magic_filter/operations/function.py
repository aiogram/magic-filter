from typing import Any, Callable

from ..helper import operand_resolver, resolve_if_needed
from .base import REJECTED, BaseOperation


class FunctionOperation(BaseOperation):
    __slots__ = ("function", "args", "kwargs", "_shape")

    def __init__(self, function: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        self.function = function
        self.args = args
        self.kwargs = kwargs
        # The call shape, chosen once: 0 = f(value), 1 = f(arg, value), 2 = constants, 3 = magic operands
        if any(operand_resolver(arg) is not None for arg in (*args, *kwargs.values())):
            self._shape = 3
        elif kwargs or len(args) > 1:
            self._shape = 2
        else:
            self._shape = len(args)

    def resolve(self, value: Any, initial_value: Any) -> Any:
        try:
            shape = self._shape
            if shape == 0:
                return self.function(value)
            if shape == 1:
                return self.function(self.args[0], value)
            if shape == 2:
                return self.function(*self.args, value, **self.kwargs)
            return self.function(
                *(resolve_if_needed(arg, initial_value) for arg in self.args),
                value,
                **{key: resolve_if_needed(arg, initial_value) for key, arg in self.kwargs.items()},
            )
        except (TypeError, ValueError):
            return REJECTED


class ImportantFunctionOperation(FunctionOperation):
    __slots__ = ()

    important = True
