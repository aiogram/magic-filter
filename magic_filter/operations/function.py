from typing import Any, Callable

from ..exceptions import RejectOperations
from ..helper import operand_resolver, resolve_if_needed
from .base import REJECTED, BaseOperation, Step


class FunctionOperation(BaseOperation):
    __slots__ = (
        "function",
        "args",
        "kwargs",
    )

    def __init__(self, function: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        self.function = function
        self.args = args
        self.kwargs = kwargs

    def resolve(self, value: Any, initial_value: Any) -> Any:
        try:
            return self.function(
                *(resolve_if_needed(arg, initial_value) for arg in self.args),
                value,
                **{key: resolve_if_needed(value, initial_value) for key, value in self.kwargs.items()},
            )
        except (TypeError, ValueError) as e:
            raise RejectOperations(e) from e

    def compile(self) -> Step:
        function, args, kwargs = self.function, self.args, self.kwargs
        if any(operand_resolver(arg) is not None for arg in kwargs.values()):
            return self.resolve  # ponytail: magic keyword operands are rare; reference path
        resolve_arg = operand_resolver(args[0]) if len(args) == 1 and not kwargs else None
        if resolve_arg is None and any(operand_resolver(arg) is not None for arg in args):
            return self.resolve  # ponytail: several args with a magic one are rare; reference path
        if resolve_arg is not None:

            def step(value: Any, initial_value: Any) -> Any:
                try:
                    return function(resolve_arg(initial_value), value)
                except (TypeError, ValueError):
                    return REJECTED

        elif not args and not kwargs:

            def step(value: Any, initial_value: Any) -> Any:
                try:
                    return function(value)
                except (TypeError, ValueError):
                    return REJECTED

        elif len(args) == 1 and not kwargs:
            (arg,) = args

            def step(value: Any, initial_value: Any) -> Any:
                try:
                    return function(arg, value)
                except (TypeError, ValueError):
                    return REJECTED

        else:

            def step(value: Any, initial_value: Any) -> Any:
                try:
                    return function(*args, value, **kwargs)
                except (TypeError, ValueError):
                    return REJECTED

        return step


class ImportantFunctionOperation(FunctionOperation):
    __slots__ = ()

    important = True
