from abc import ABC, abstractmethod
from typing import Any, Callable, Final


class _Rejected:
    __slots__ = ()

    def __repr__(self) -> str:
        return "REJECTED"


REJECTED: Final[Any] = _Rejected()
"""Returned by a compiled step to reject the value without raising ``RejectOperations``."""

Step = Callable[[Any, Any], Any]


class BaseOperation(ABC):
    """
    One operation of a filter chain.

    Operations are immutable after construction: a filter caches its compiled form,
    so changing an operation's fields afterwards is not supported.
    """

    __slots__ = ()

    important: bool = False

    @abstractmethod
    def resolve(self, value: Any, initial_value: Any) -> Any:  # pragma: no cover
        """
        Reference semantics of the operation.

        Return the new value, raise ``RejectOperations`` to reject it,
        or raise ``SwitchModeToAll`` / ``SwitchModeToAny`` to apply the rest
        of the chain to each item of the value.
        """

    def compile(self) -> Step:
        """
        Return a step ``step(value, initial_value) -> new value`` with the same contract
        as :meth:`resolve`. A step may also return :data:`REJECTED` to reject the value.

        The default runs :meth:`resolve`; override it for a faster specialised step.
        """
        return self.resolve
