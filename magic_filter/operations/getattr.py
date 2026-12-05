from abc import ABC
from typing import Any

from ..exceptions import RejectOperations
from .base import REJECTED, BaseOperation, Step


class GetAttributeOperation(BaseOperation, ABC):
    __slots__ = ("name",)

    def __init__(self, name: str) -> None:
        self.name = name

    def resolve(self, value: Any, initial_value: Any) -> Any:
        try:
            return getattr(value, self.name)
        except AttributeError as e:
            raise RejectOperations(e) from e

    def compile(self) -> Step:
        name = self.name

        def step(value: Any, initial_value: Any) -> Any:
            return getattr(value, name, REJECTED)

        return step
