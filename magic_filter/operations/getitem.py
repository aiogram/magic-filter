from typing import Any, Iterable

from magic_filter.exceptions import SwitchModeToAll, SwitchModeToAny

from .base import REJECTED, BaseOperation

EMPTY_SLICE = slice(None, None, None)


class GetItemOperation(BaseOperation):
    __slots__ = ("key", "_switch", "_dynamic")

    def __init__(self, key: Any) -> None:
        self.key = key
        self._switch: Any = None
        self._dynamic = False
        if key is ...:
            self._switch = SwitchModeToAny
        elif type(key) is slice and key.start is None and key.stop is None and key.step is None:
            self._switch = SwitchModeToAll
        elif type(key) not in (int, str):
            # other keys may compare equal to slice(None) in odd ways: check on every call
            self._dynamic = True

    def resolve(self, value: Any, initial_value: Any) -> Any:
        key = self.key
        if self._dynamic:
            if isinstance(value, Iterable) and key == EMPTY_SLICE:
                raise SwitchModeToAll(key)
        elif self._switch is not None and isinstance(value, Iterable):
            raise self._switch(key)
        try:
            return value[key]
        except (KeyError, IndexError, TypeError):
            return REJECTED
