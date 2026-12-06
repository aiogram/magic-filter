from abc import ABC, abstractmethod
from typing import Any, Final


class _Rejected:
    __slots__ = ()

    def __repr__(self) -> str:
        return "REJECTED"


REJECTED: Final[Any] = _Rejected()
"""Returned by ``resolve`` to reject the value."""


class BaseOperation(ABC):
    """
    One operation of a filter chain.

    Operations are immutable after construction: a filter caches its runner,
    so changing an operation's fields afterwards is not supported.
    """

    __slots__ = ()

    important: bool = False

    @abstractmethod
    def resolve(self, value: Any, initial_value: Any) -> Any:  # pragma: no cover
        """
        Return the new value, or :data:`REJECTED` to reject it
        (raising ``RejectOperations`` is still accepted).
        Raise ``SwitchModeToAll`` / ``SwitchModeToAny`` to apply the rest
        of the chain to each item of the value.
        """
