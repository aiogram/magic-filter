# magic-filter

This package provides magic filter based on dynamic attribute getter.

User documentation: <https://docs.aiogram.dev/en/dev-3.x/dispatcher/filters/magic_filters.html>

```python
from magic_filter import F

rule = F.from_user.id.in_({1, 2, 42}) & ~F.text.startswith("/")
rule.resolve(message)  # True / False / None
```

## Compiling a filter

```python
check = rule.compile()  # Callable[[Any], Any]
check(message)          # == rule.resolve(message) for every value
```

`compile()` builds a specialised closure once, caches it on the filter and returns the same
object on every call. `resolve()` runs the same cached closure, so both are equally fast;
call `compile()` when you want to store the callable itself.

## Reading a filter

`rule.operations` is a read-only `tuple[BaseOperation, ...]` in application order. Every
operation has `important: bool` (an important operation still runs after the previous one
rejected the value). These classes and fields are stable:

| class                           | fields                                                         | produced by                                                                                     |
|---------------------------------|----------------------------------------------------------------|-------------------------------------------------------------------------------------------------|
| `GetAttributeOperation`         | `name: str`                                                    | `F.a`, `F.attr_("a")`                                                                           |
| `GetItemOperation`              | `key: Any`                                                     | `F[k]`, `F[:]` (all items), `F[...]` (any item)                                                 |
| `SelectorOperation`             | `inner: MagicFilter`                                           | `F[F.x > 1]`                                                                                    |
| `ComparatorOperation`           | `right: Any`, `comparator: Callable[[Any, Any], bool]`         | `==`, `!=`, `<`, `<=`, `>`, `>=` (`operator.eq`, ...)                                           |
| `CombinationOperation`          | `right`, `combinator`                                          | `&`, `^`, `+`, `-`, `*`, `/`, `//`, `%`, `@`, `**`, `<<`, `>>`, `.is_()`, `.is_not()`           |
| `ImportantCombinationOperation` | as above, `important = True`                                   | `\|`                                                                                            |
| `RCombinationOperation`         | `left`, `combinator`                                           | reflected operators (`1 + F.x`)                                                                 |
| `FunctionOperation`             | `function`, `args: tuple`, `kwargs: dict` (value after `args`) | `.func()`, `.in_()`, `.not_in()`, `.contains()`, `.not_contains()`, `.len()`, `.regexp()`, `-`, `+` |
| `ImportantFunctionOperation`    | as above, `important = True`                                   | `~` (`function is operator.not_`)                                                               |
| `CallOperation`                 | `args`, `kwargs`                                               | `F.x(...)`, for example `F.text.startswith("/")`                                                |
| `CastOperation`                 | `func`                                                         | `.cast(f)`                                                                                      |
| `ExtractOperation`              | `extractor: MagicFilter`                                       | `.extract(F...)`                                                                                |

A right / left / argument that is itself a `MagicFilter` is resolved against the value the
filter was called with (inside `F[:]` / `F[...]`, against the current item).

Operations are immutable after construction: a filter caches its compiled form, so changing
an operation's fields afterwards is not supported.

## Custom operations

Subclass `BaseOperation`, implement `resolve(value, initial_value)` and append the operation
with `MagicFilter._extend()`, the supported extension point:

```python
from typing import Any

from magic_filter import REJECTED, MagicFilter
from magic_filter.exceptions import RejectOperations
from magic_filter.operations import BaseOperation


class StartsWith(BaseOperation):
    __slots__ = ("prefix",)

    def __init__(self, prefix: str) -> None:
        self.prefix = prefix

    def resolve(self, value: Any, initial_value: Any) -> Any:
        # Reference semantics, required
        if not isinstance(value, str):
            raise RejectOperations()
        return value.startswith(self.prefix)

    def compile(self):
        # Optional fast path with the same contract
        prefix = self.prefix

        def step(value: Any, initial_value: Any) -> Any:
            if not isinstance(value, str):
                return REJECTED  # or raise RejectOperations()
            return value.startswith(prefix)

        return step


class MyMagicFilter(MagicFilter):
    def startswith_(self, prefix: str) -> "MyMagicFilter":
        return self._extend(StartsWith(prefix))
```

`resolve()` (and a compiled step) returns the new value, raises `RejectOperations` to reject
it (the following non-important operations are skipped and the value becomes `None`), or
raises `SwitchModeToAll` / `SwitchModeToAny` to apply the rest of the chain to every item.
Any other exception propagates. `REJECTED` is a signal, never data: a value that is
`REJECTED` itself is treated as a reject.

`BaseOperation.compile()` returns `self.resolve` by default, so an operation without a
`compile()` override keeps its exact behaviour. A subclass of a built-in operation that
overrides only `resolve()` runs through its `resolve()` too.

## 2.0 breaking changes

1. Python 3.11 or newer is required.
2. `F.compile` and `F.operations` are API members now, not attribute lookups. Use
   `F.attr_("compile")` / `F.attr_("operations")` for data fields with these names.
3. `MagicFilter._resolve()` is removed. A subclass that overrode it to change evaluation
   should override `compile()` instead.
4. `BaseOperation` declares `__slots__ = ()`, so a subclass that declares `__slots__` no
   longer gets an instance `__dict__`.
5. A filter caches its compiled form: mutating an operation after the filter was first
   resolved is not supported.
6. Operations are called positionally, `resolve(value, initial_value)`. An operation whose
   `resolve()` takes keyword-only parameters must accept them positionally.
