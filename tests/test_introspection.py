import operator
from types import SimpleNamespace
from typing import Any

import magic_filter
from magic_filter import F, MagicFilter
from magic_filter.introspection import operations
from magic_filter.operations import ComparatorOperation, GetAttributeOperation


class OverridingFilter(MagicFilter):
    def resolve(self, value: Any) -> Any:
        return True


class PlainFilter(MagicFilter):
    def startswith_(self, prefix: str) -> "PlainFilter":
        return self.func(str.startswith, prefix)


def test_chain_order_and_public_fields():
    chain = operations(F.message.text == "hi")
    assert [type(op) for op in chain] == [
        GetAttributeOperation,
        GetAttributeOperation,
        ComparatorOperation,
    ]
    assert [op.name for op in chain[:2]] == ["message", "text"]
    assert chain[2].comparator is operator.eq
    assert chain[2].right == "hi"


def test_bare_filter_has_an_empty_chain():
    assert operations(F) == ()
    assert operations(MagicFilter()) == ()


def test_returns_the_same_tuple_and_does_not_change_resolve():
    rule = F.text == "x"
    chain = operations(rule)
    assert type(chain) is tuple
    assert operations(rule) is chain
    assert rule.resolve(SimpleNamespace(text="x")) is True
    assert operations(rule) is chain
    assert rule.resolve(SimpleNamespace(text="y")) is False


def test_subclass_overriding_resolve_is_opaque():
    assert operations(OverridingFilter().a == 1) is None


def test_subclass_keeping_resolve_exposes_its_chain():
    chain = operations(PlainFilter().text.startswith_("/"))
    assert chain is not None
    assert chain[0].name == "text"
    assert len(chain) == 2


def test_operations_attribute_is_still_an_attribute_lookup():
    chain = operations(F.operations)
    assert type(chain[0]) is GetAttributeOperation
    assert chain[0].name == "operations"
    assert F.operations.resolve(SimpleNamespace(operations="o")) == "o"


def test_package_exports_the_module_and_keeps_the_operations_subpackage():
    assert magic_filter.introspection.operations is operations
    assert magic_filter.operations.GetAttributeOperation is GetAttributeOperation
    assert "introspection" in magic_filter.__all__


def test_nested_filter_operands_are_reachable():
    right = operations(F.a == F.b)[-1].right
    assert isinstance(right, MagicFilter)
    assert [op.name for op in operations(right)] == ["b"]
