from typing import Any, Iterable

from magic_filter.exceptions import RejectOperations, SwitchModeToAll, SwitchModeToAny

from .base import REJECTED, BaseOperation, Step

EMPTY_SLICE = slice(None, None, None)


class GetItemOperation(BaseOperation):
    __slots__ = ("key",)

    def __init__(self, key: Any) -> None:
        self.key = key

    def resolve(self, value: Any, initial_value: Any) -> Any:
        if isinstance(value, Iterable):
            if self.key is ...:
                raise SwitchModeToAny()
            if self.key == EMPTY_SLICE:
                raise SwitchModeToAll(self.key)
        try:
            return value[self.key]
        except (KeyError, IndexError, TypeError) as e:
            raise RejectOperations(e) from e

    def compile(self) -> Step:
        key = self.key
        if key is ...:
            switch: Any = SwitchModeToAny
        elif type(key) is slice and key.start is None and key.stop is None and key.step is None:
            switch = SwitchModeToAll
        elif type(key) in (int, str):
            switch = None
        else:
            # ponytail: other keys may compare equal to slice(None) in odd ways; keep `resolve`
            return self.resolve

        def step(value: Any, initial_value: Any) -> Any:
            if switch is not None and isinstance(value, Iterable):
                raise switch(key)  # a fresh exception: a reused one keeps growing its traceback
            try:
                return value[key]
            except (KeyError, IndexError, TypeError):
                return REJECTED

        return step
