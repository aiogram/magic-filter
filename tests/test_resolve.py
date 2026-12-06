import copy
import operator
import pickle
import threading
from types import SimpleNamespace
from typing import Any

import pytest

from magic_filter import REJECTED, F, MagicFilter
from magic_filter.exceptions import RejectOperations
from magic_filter.operations import (
    BaseOperation,
    ComparatorOperation,
    GetAttributeOperation,
    RCombinationOperation,
)


class StartsWith(BaseOperation):
    """A 2.0-style custom operation: rejects by returning REJECTED."""

    __slots__ = ("prefix",)

    def __init__(self, prefix: str) -> None:
        self.prefix = prefix

    def resolve(self, value: Any, initial_value: Any) -> Any:
        if not isinstance(value, str):
            return REJECTED
        return value.startswith(self.prefix)


class RaisingStartsWith(StartsWith):
    """A 1.x-style custom operation: rejects by raising RejectOperations."""

    __slots__ = ()

    def resolve(self, value: Any, initial_value: Any) -> Any:
        if not isinstance(value, str):
            raise RejectOperations()
        return value.startswith(self.prefix)


class Upper(GetAttributeOperation):
    """Overrides `resolve`, so the fused attribute path must not be used for it."""

    __slots__ = ()

    def resolve(self, value: Any, initial_value: Any) -> Any:
        return str(getattr(value, self.name, "")).upper()


class TaggedFilter(MagicFilter):
    def __init__(self, *, operations: Any = (), tag: str = "") -> None:
        super().__init__(operations)
        self.tag = tag


def test_resolver_is_cached():
    rule = F.text == "x"
    assert rule.resolve(SimpleNamespace(text="x")) is True
    resolver = rule._resolver
    assert rule.resolve(SimpleNamespace(text="y")) is False
    assert rule._resolver is resolver


def test_empty_filter_returns_the_value():
    value = object()
    assert MagicFilter().resolve(value) is value


@pytest.mark.parametrize("op", [StartsWith, RaisingStartsWith])
def test_custom_operation_rejects(op: Any):
    rule = F.text._extend(op("/"))
    assert rule.resolve(SimpleNamespace(text="/start")) is True
    assert rule.resolve(SimpleNamespace(text=None)) is None
    assert (~rule).resolve(SimpleNamespace(text=None)) is True


def test_subclass_overriding_only_resolve_keeps_it():
    rule = MagicFilter()._extend(Upper("text")) == "ABC"
    assert rule.resolve(SimpleNamespace(text="abc")) is True
    assert rule.resolve(object()) is False


def test_resolve_set_on_the_instance_is_used():
    class InstanceResolve:
        important = False

        def __init__(self) -> None:
            self.resolve = lambda value, initial_value: value + 1

    assert F._extend(InstanceResolve()).resolve(1) == 2  # type: ignore[arg-type]


@pytest.mark.parametrize("clone", [copy.copy, copy.deepcopy, lambda rule: pickle.loads(pickle.dumps(rule))])
def test_subclass_state_survives_copy(clone: Any):
    rule = TaggedFilter().a  # _extend() builds the filter through the constructor
    rule.tag, rule.note = "x", "n"
    assert rule.resolve(None) is None
    restored = clone(rule)
    assert (type(restored), restored.tag, restored.note) == (TaggedFilter, "x", "n")
    assert restored.resolve(SimpleNamespace(a=1)) == 1


def test_unpickles_a_1x_state():
    rule = MagicFilter.__new__(MagicFilter)
    rule.__setstate__((None, {"_operations": (F.a == 1)._operations}))
    assert rule.resolve(SimpleNamespace(a=1)) is True


def test_reflected_combination_with_a_magic_operand():
    rule = MagicFilter((RCombinationOperation(left=F.a, combinator=lambda left, value: (left, value)),))
    value = SimpleNamespace(a=5)
    assert rule.resolve(value) == (5, value)


def test_operations_fields():
    rule = F.a.b == 1
    assert [type(op) for op in rule._operations] == [
        GetAttributeOperation,
        GetAttributeOperation,
        ComparatorOperation,
    ]
    assert [op.name for op in rule._operations[:2]] == ["a", "b"]
    assert rule._operations[2].comparator is operator.eq
    assert rule._operations[2].right == 1


def test_compile_and_operations_are_attribute_lookups():
    value = SimpleNamespace(compile="c", operations="o")
    assert F.compile.resolve(value) == "c"
    assert F.operations.resolve(value) == "o"


def test_operations_have_no_instance_dict():
    with pytest.raises(AttributeError):
        GetAttributeOperation("a").important = True  # type: ignore[misc]


def test_private_builders_return_new_filters():
    rule = F.a.b
    assert [op.name for op in rule._replace_last(GetAttributeOperation("c"))._operations] == ["a", "c"]
    assert [op.name for op in rule._exclude_last()._operations] == ["a"]


@pytest.mark.parametrize("clone", [pickle.dumps, copy.deepcopy, copy.copy])
def test_pickle_and_copy_after_resolve(clone: Any):
    rule = F.a.in_({1, 2})
    assert rule.resolve(SimpleNamespace(a=1)) is True
    restored = pickle.loads(clone(rule)) if clone is pickle.dumps else clone(rule)
    assert type(restored) is MagicFilter
    assert restored.resolve(SimpleNamespace(a=2)) is True
    assert restored.resolve(SimpleNamespace(a=3)) is False


def test_rejected_is_public():
    assert repr(REJECTED) == "REJECTED"


def test_threads_resolve_one_fresh_filter():
    rule = ~F.text.startswith("/") & F.from_user.id.in_({1, 2})
    value = SimpleNamespace(text="x", from_user=SimpleNamespace(id=1))
    results = []
    barrier = threading.Barrier(16)

    def worker() -> None:
        barrier.wait()
        results.extend(rule.resolve(value) for _ in range(1000))

    threads = [threading.Thread(target=worker) for _ in range(16)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert results == [True] * 16000
