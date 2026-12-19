# magic-filter

This package provides magic filter based on dynamic attribute getter.

User documentation: <https://docs.aiogram.dev/en/dev-3.x/dispatcher/filters/magic_filters.html>

```python
from magic_filter import F

rule = F.from_user.id.in_({1, 2, 42}) & ~F.text.startswith("/")
rule.resolve(message)  # True / False / None
```

## How a filter runs

The first `resolve()` call turns the filter's operations into a flat runner (consecutive
attribute lookups are fused, constant operands are bound) and caches it on the filter; every
later call reuses it. A right / left / argument that is itself a `MagicFilter` is resolved
against the value the filter was called with (inside `F[:]` / `F[...]`, against the current
item).

Operations are immutable after construction: a filter caches its runner, so changing an
operation's fields afterwards is not supported.

## Custom operations

Subclass `BaseOperation`, implement `resolve(value, initial_value)` and append the operation
with `MagicFilter._extend()`, the supported extension point:

```python
from typing import Any

from magic_filter import REJECTED, MagicFilter
from magic_filter.operations import BaseOperation


class StartsWith(BaseOperation):
    __slots__ = ("prefix",)

    def __init__(self, prefix: str) -> None:
        self.prefix = prefix

    def resolve(self, value: Any, initial_value: Any) -> Any:
        if not isinstance(value, str):
            return REJECTED  # raising RejectOperations() works too
        return value.startswith(self.prefix)


class MyMagicFilter(MagicFilter):
    def startswith_(self, prefix: str) -> "MyMagicFilter":
        return self._extend(StartsWith(prefix))
```

`resolve()` returns the new value, or rejects it by returning `REJECTED` or raising
`RejectOperations`: the following non-important operations are skipped and the value becomes
`None` (an operation with `important = True` still runs, with `None`). It raises
`SwitchModeToAll` / `SwitchModeToAny` to apply the rest of the chain to every item of the
value. Any other exception propagates. `REJECTED` is a signal, never data: a value that is
`REJECTED` itself is treated as a reject.

## Introspection

Tools that analyse filters (a linter, a router that pre-sorts handlers) can read a filter's
operation chain with `magic_filter.introspection.operations()`. It is a function rather than
a property, so `F.operations` stays an attribute lookup:

```python
import operator

from magic_filter import F
from magic_filter.introspection import operations
from magic_filter.operations import ComparatorOperation, GetAttributeOperation

first, second, compare = operations(F.message.text == "hi")
assert type(first) is GetAttributeOperation and first.name == "message"
assert type(compare) is ComparatorOperation and compare.comparator is operator.eq
```

It returns the immutable tuple `resolve()` runs, or `None` when the filter's class overrides
`resolve()` (the chain then does not describe what the filter does). Dispatch on the exact
operation type and treat anything unrecognised as opaque: the classes a given expression
produces may change, while the built-in classes keep their names and public attributes
within a major version.

## 2.0 breaking changes

1. Python 3.11 or newer is required.
2. `MagicFilter._resolve()` is removed. A subclass that overrode it to change evaluation
   should override `resolve()` instead.
3. `BaseOperation` declares `__slots__ = ()`, so a subclass that declares `__slots__` no
   longer gets an instance `__dict__`.
4. A filter caches its runner: mutating an operation after the filter was first resolved is
   not supported.
5. Operations are called positionally, `resolve(value, initial_value)`. An operation whose
   `resolve()` takes keyword-only parameters must accept them positionally.
6. The built-in operations' `resolve()` returns `REJECTED` instead of raising
   `RejectOperations`. Code that calls a built-in operation's `resolve()` directly, or a
   subclass that post-processes `super().resolve()`, must check for `REJECTED`.
   `RejectOperations` raised by a custom operation is still accepted.
7. The built-in operations prepare private state in `__init__`; a subclass that overrides
   `__init__` must call `super().__init__()`.
