"""
The cached runner behind MagicFilter.resolve() must agree with the 1.x interpreter for every filter and value.

`reference_resolve` is the 1.x `MagicFilter._resolve`, kept here as the reference.
During a reference run operand magics resolve through it as well.
"""

import inspect
import operator
import random
import re
import textwrap
from collections.abc import Iterable, Iterator
from types import BuiltinMethodType, MethodType, ModuleType, SimpleNamespace
from typing import Any, Callable, Optional, Tuple

import pytest

import magic_filter.magic as magic_module
from magic_filter import REJECTED, F, MagicFilter, RegexpMode
from magic_filter.exceptions import RejectOperations, SwitchModeToAll, SwitchModeToAny
from magic_filter.operations import (
    BaseOperation,
    CallOperation,
    CastOperation,
    CombinationOperation,
    ComparatorOperation,
    ExtractOperation,
    FunctionOperation,
    GetAttributeOperation,
    GetItemOperation,
    ImportantCombinationOperation,
    ImportantFunctionOperation,
    RCombinationOperation,
    SelectorOperation,
)


def reference_operand(value: Any, initial_value: Any) -> Any:
    return reference_resolve(value, initial_value) if isinstance(value, MagicFilter) else value


def reference_operation(op: BaseOperation, value: Any, initial_value: Any) -> Any:  # noqa: C901
    """The 1.x semantics of each built-in operation, frozen here as the reference."""
    kind = type(op)
    if kind is GetAttributeOperation:
        try:
            return getattr(value, op.name)
        except AttributeError as e:
            raise RejectOperations(e) from e
    if kind is GetItemOperation:
        if isinstance(value, Iterable):
            if op.key is ...:
                raise SwitchModeToAny()
            if op.key == slice(None, None, None):
                raise SwitchModeToAll(op.key)
        try:
            return value[op.key]
        except (KeyError, IndexError, TypeError) as e:
            raise RejectOperations(e) from e
    if kind is SelectorOperation:
        if reference_resolve(op.inner, value):
            return value
        raise RejectOperations()
    if kind is ComparatorOperation:
        return op.comparator(value, reference_operand(op.right, initial_value))
    if kind in (CombinationOperation, ImportantCombinationOperation):
        return op.combinator(value, reference_operand(op.right, initial_value))
    if kind is RCombinationOperation:
        return op.combinator(reference_operand(op.left, initial_value), value)
    if kind in (FunctionOperation, ImportantFunctionOperation):
        try:
            return op.function(
                *(reference_operand(arg, initial_value) for arg in op.args),
                value,
                **{key: reference_operand(arg, initial_value) for key, arg in op.kwargs.items()},
            )
        except (TypeError, ValueError) as e:
            raise RejectOperations(e) from e
    if kind is CallOperation:
        if not callable(value):
            raise RejectOperations()
        return value(*op.args, **op.kwargs)
    if kind is CastOperation:
        try:
            return op.func(value)
        except Exception as e:
            raise RejectOperations(e) from e
    if kind is ExtractOperation:
        if not isinstance(value, Iterable):
            return None
        return [item for item in value if reference_resolve(op.extractor, item)]
    # A custom operation: its own resolve; returning REJECTED is the 2.0 spelling of a reject
    result = op.resolve(value=value, initial_value=initial_value)
    if result is REJECTED:
        raise RejectOperations()
    return result


def reference_resolve(magic: MagicFilter, value: Any, operations: Optional[Tuple[BaseOperation, ...]] = None) -> Any:
    initial_value = value
    if operations is None:
        operations = magic._operations
    rejected = False
    for index, operation in enumerate(operations):
        if rejected and not operation.important:
            continue
        try:
            value = reference_operation(operation, value, initial_value)
        except SwitchModeToAll:
            return all(reference_resolve(magic, item, operations[index + 1 :]) for item in value)
        except SwitchModeToAny:
            return any(reference_resolve(magic, item, operations[index + 1 :]) for item in value)
        except RejectOperations:
            rejected = True
            value = None
            continue
        rejected = False
    return value


def normalize(result: Any) -> Any:
    if isinstance(result, re.Match):
        return ("match", result.group(0), result.span())
    if isinstance(result, (list, tuple)):
        return (type(result), [normalize(item) for item in result])
    if isinstance(result, Iterator):
        return ("iterator", [normalize(item) for item in result])
    if isinstance(result, (MethodType, BuiltinMethodType)) and not isinstance(result.__self__, ModuleType):
        # A method bound to an object built during the run, e.g. `{"x": value}.items`
        return ("method", result.__name__, normalize(result.__self__))
    return (type(result), result)


def outcome(func: Callable[[Any], Any], value: Any) -> Any:
    try:
        return ("ok", normalize(func(value)))
    except Exception as e:
        return ("raise", type(e), e.args)


def check(rule: MagicFilter, value: Any) -> Tuple[Any, Any]:
    return outcome(lambda v: reference_resolve(rule, v), value), outcome(rule.resolve, value)


# --- custom operations and an aiogram-like subclass -----------------------------------


class Double(BaseOperation):
    __slots__ = ()

    def resolve(self, value: Any, initial_value: Any) -> Any:
        if value is None:
            raise RejectOperations()
        return value * 2


class ImportantIsNone(BaseOperation):
    __slots__ = ()
    important = True

    def resolve(self, value: Any, initial_value: Any) -> Any:
        return value is None


class AnyItem(BaseOperation):
    __slots__ = ()

    def resolve(self, value: Any, initial_value: Any) -> Any:
        if isinstance(value, list):
            raise SwitchModeToAny()
        return value


class LoudGetAttribute(GetAttributeOperation):
    """A subclass of a built-in operation that overrides only `resolve`."""

    __slots__ = ()

    def resolve(self, value: Any, initial_value: Any) -> Any:
        if value is None:
            return "none"
        return super().resolve(value, initial_value)


class AsFilterResultOperation(BaseOperation):
    __slots__ = ("name",)

    def __init__(self, name: str) -> None:
        self.name = name

    def resolve(self, value: Any, initial_value: Any) -> Any:
        if value is None or (isinstance(value, Iterable) and not value):
            return None
        return {self.name: value}


class AiogramMagicFilter(MagicFilter):
    def as_(self, name: str) -> "AiogramMagicFilter":
        return self._extend(AsFilterResultOperation(name=name))


# --- values --------------------------------------------------------------------------


class Boom:
    """Raises from its properties: AttributeError rejects, ValueError propagates."""

    @property
    def a(self) -> Any:
        raise AttributeError("a")

    @property
    def b(self) -> Any:
        raise ValueError("b")

    text = "/boom"
    limit = 1


ATTRS = ("a", "b", "c", "text", "items", "limit")
SCALARS = (None, 0, 1, 2, -1, 3, True, False, "", "a", "/start", "abc", "12", 1.5)


def random_record(rnd: random.Random, depth: int = 2) -> Any:
    """Int fields and nested `items`, so comparisons in switch mode mostly succeed."""
    fields = {name: rnd.randint(0, 3) for name in ("a", "b", "c", "limit")}
    if depth:
        fields["items"] = [random_record(rnd, depth - 1) for _ in range(rnd.randint(0, 3))]
    return SimpleNamespace(**fields)


def random_value(rnd: random.Random, depth: int = 3) -> Any:
    kind = rnd.random()
    if depth == 3 and kind < 0.3:
        return random_record(rnd)
    kind = rnd.random()
    if depth <= 0 or kind < 0.3:
        return rnd.choice(SCALARS)
    if kind < 0.4:
        return Boom()
    if kind < 0.5:
        return [random_value(rnd, depth - 1) for _ in range(rnd.randint(0, 3))]
    if kind < 0.55:
        return tuple(random_value(rnd, depth - 1) for _ in range(rnd.randint(0, 3)))
    if kind < 0.65:
        return {rnd.choice(("a", "b", 0, 1)): random_value(rnd, depth - 1) for _ in range(rnd.randint(0, 3))}
    return SimpleNamespace(**{name: random_value(rnd, depth - 1) for name in rnd.sample(ATTRS, rnd.randint(1, 5))})


# --- filters -------------------------------------------------------------------------


def small_filter(rnd: random.Random) -> MagicFilter:
    return random_filter(rnd, rnd.randint(0, 2), allow_nested=False)


def operand(rnd: random.Random) -> Any:
    if rnd.random() < 0.4:
        return getattr(F, rnd.choice(ATTRS))  # resolved against the root (or the item)
    return rnd.choice(SCALARS)


def switch_mode(rnd: random.Random, rule: Any) -> Any:
    """Switch mode followed by an operand that reads the initial value (the item)."""
    items = getattr(rule.items[rnd.choice((slice(None), ...))], rnd.choice(("a", "limit")))
    return rnd.choice((operator.eq, operator.gt, operator.or_))(items, getattr(F, rnd.choice(("a", "limit"))))


def random_filter(rnd: random.Random, length: int, allow_nested: bool = True) -> MagicFilter:
    rule: Any = (F, AiogramMagicFilter())[rnd.random() < 0.2]
    if allow_nested and rnd.random() < 0.15:
        rule = switch_mode(rnd, rule)
    for _ in range(length):
        rule = random_op(rnd, rule, allow_nested)
    return rule


def random_op(rnd: random.Random, rule: Any, allow_nested: bool) -> Any:  # noqa: C901
    choice = rnd.randrange(32 if allow_nested else 26)
    if choice < 6:
        return getattr(rule, rnd.choice(ATTRS))
    if choice == 6:
        return rule[rnd.choice((0, -1, 1, "a", "b", slice(None), ..., slice(1, None), 0.5, ("a",)))]
    if choice == 7:
        return switch_mode(rnd, rule)
    if choice == 8:
        return rnd.choice((operator.eq, operator.ne, operator.gt, operator.lt, operator.ge))(rule, operand(rnd))
    if choice == 9:
        return ~rule
    if choice == 10:
        return rule | operand(rnd)
    if choice == 11:
        return rule & operand(rnd)
    if choice == 12:
        return rnd.choice((operator.xor, operator.add, operator.sub, operator.mul, operator.mod))(
            rule, rnd.choice((1, 2, 0, "a", F.limit))
        )
    if choice == 13:
        return rnd.choice((operator.add, operator.sub, operator.or_))(rnd.choice((1, "a", F.limit)), rule)
    if choice == 14:
        return rnd.choice((rule.is_(None), rule.is_not(None), -rule, +rule))
    if choice == 15:
        return rnd.choice(
            (
                rule.len(),
                rule.in_({1, 2, "a"}),
                rule.in_(F.items),
                rule.not_in("abc"),
                rule.contains("a"),
                rule.not_contains(1),
            )
        )
    if choice == 16:
        return rnd.choice(
            (
                rule.func(str.upper),
                rule.func(int),
                rule.func(divmod, 2),
                rule.func(divmod, F.limit),
                rule.func(round, ndigits=F.limit),
                rule.func(pow, 2, F.limit),
                rule.func(str.split, maxsplit=1),
            )
        )
    if choice == 17:
        return rnd.choice(
            (rule.regexp("a"), rule.regexp("(a)", mode=RegexpMode.FINDITER), rule.regexp(r"\d+", mode="search"))
        )
    if choice == 18:
        return rnd.choice((rule.startswith("/"), rule.upper(), rule.get("a"), rule.bit_length(), rule()))
    if choice == 19:
        return rule.cast(rnd.choice((int, str, len, bool)))
    if choice == 20:
        return rule._extend(Double())
    if choice == 21:
        return rule._extend(ImportantIsNone())
    if choice == 22:
        return rule._extend(AnyItem())
    if choice == 23:
        return rule._extend(LoudGetAttribute(rnd.choice(ATTRS)))
    if choice == 24:
        return rule._extend(AsFilterResultOperation("x"))
    if choice == 25:
        return rule._extend(GetItemOperation(rnd.choice((0, "a"))))
    if choice < 28:
        return rule[small_filter(rnd)]
    if choice < 30:
        return rule.extract(small_filter(rnd))
    return rnd.choice((rule == small_filter(rnd), rule | small_filter(rnd), rule & small_filter(rnd)))


def random_cases(seed: int, count: int) -> Iterator[Tuple[MagicFilter, Any]]:
    rnd = random.Random(seed)
    for _ in range(count):
        rule = random_filter(rnd, rnd.randint(0, 7))
        for _ in range(4):
            yield rule, random_value(rnd)


def mismatches(seed: int, count: int) -> list:
    found = []
    for rule, value in random_cases(seed, count):
        expected, actual = check(rule, value)
        if expected != actual:
            found.append((rule._operations, value, expected, actual))
    return found


# --- tests ---------------------------------------------------------------------------


def test_random_chains_agree():
    cases = list(random_cases(seed=20261205, count=3000))
    assert len(cases) >= 10_000
    failed = []
    for rule, value in cases:
        expected, actual = check(rule, value)
        if expected != actual:
            failed.append((rule._operations, value, expected, actual))
    assert not failed, "\n".join(map(repr, failed[:5]))


VALUES = [
    None,
    0,
    42,
    "",
    "/start",
    [],
    [1, 2, 3],
    [None, SimpleNamespace(a=1, limit=0)],
    {},
    {"a": 1},
    (),
    ("a", None),
    SimpleNamespace(a=SimpleNamespace(b=SimpleNamespace(c=1)), limit=2, items=[1, 2]),
    SimpleNamespace(items=[SimpleNamespace(a=3, limit=5), SimpleNamespace(a=1, limit=0)], limit=2),
    Boom(),
    object(),
]


class EqualsEverything:
    def __eq__(self, other: object) -> bool:
        return True

    __hash__ = object.__hash__


RULES = [
    F[EqualsEverything()],
    F.split(maxsplit=1),
    F,
    F.a,
    F.a.b.c,
    F.a.b.c == 1,
    ~F.a.b,
    ~~F.a,
    F.b,
    F.a.b | F.limit,
    F.a & F.limit,
    F[0],
    F[-1],
    F["a"],
    F[1:],
    F[0.5],
    F[("a",)],
    F[:],
    F[...],
    F[:] > 0,
    F[...] == 2,
    F.items[:].a > F.limit,
    F.items[...].a == F.limit,
    ~F.items[:].a,
    F.extract(F > 1),
    F.extract(F.a),
    F.items.extract(F.a > 1),
    F[F.a],
    F[F.limit > 1].a,
    F.len(),
    F.len() > 1,
    F.in_({1, 42}),
    F.a.in_(F.items),
    F.not_in("abc"),
    F.contains(1),
    F.func(int),
    F.func(round, ndigits=F.limit),
    F.func(pow, 2, F.limit),
    F.regexp("/s"),
    F.startswith("/"),
    ~F.startswith("/"),
    F.cast(int) + 1,
    F.cast(int).bit_length(),
    1 + F.limit,
    F.limit - F.limit,
    F % 0,
    F.a < 1,
    F._extend(Double()),
    F.a._extend(ImportantIsNone()),
    F._extend(AnyItem()).a,
    F._extend(LoudGetAttribute("a")).b,
    AiogramMagicFilter().a.as_("x"),
    AiogramMagicFilter().items[:].as_("x"),
]


@pytest.mark.parametrize("value", VALUES, ids=repr)
@pytest.mark.parametrize("rule", RULES)
def test_table_agrees(rule: MagicFilter, value: Any):
    expected, actual = check(rule, value)
    assert expected == actual


def test_item_is_the_initial_value_inside_switch_mode():
    value = SimpleNamespace(items=[SimpleNamespace(a=3, limit=5)], limit=2)
    assert (F.items[:].a > F.limit).resolve(value) is False


def test_long_chains_do_not_recurse():
    rule = F
    for _ in range(5000):
        rule = rule + 1
    assert rule.resolve(0) == 5000
    assert (~F.a).resolve(None) is True


def test_important_operation_runs_after_a_reject():
    assert (~F.a.b).resolve(None) is True


# --- mutation check: the suite must catch a broken runner --------------------------


def mutate(monkeypatch: pytest.MonkeyPatch, name: str, old: str, new: str) -> None:
    source = textwrap.dedent(inspect.getsource(getattr(magic_module, name)))
    assert old in source
    namespace: dict = {}
    exec(compile(source.replace(old, new), magic_module.__file__, "exec"), magic_module.__dict__, namespace)
    monkeypatch.setattr(magic_module, name, namespace[name])


@pytest.mark.parametrize(
    "name,old,new",
    [
        ("_chain", "if steps[index + 1][1]", "if False"),
        ("_chain", "run(item, item, index + 1)", "run(item, initial_value, index + 1)"),
    ],
    ids=["ignore-important", "drop-item-as-initial-value"],
)
def test_mutated_runner_is_caught(monkeypatch: pytest.MonkeyPatch, name: str, old: str, new: str):
    mutate(monkeypatch, name, old, new)
    assert mismatches(seed=20261205, count=1000)


class RejectAndSwitch(RejectOperations, SwitchModeToAll):
    pass


class RaisesRejectAndSwitch(BaseOperation):
    __slots__ = ()

    def resolve(self, value: Any, initial_value: Any) -> Any:
        raise RejectAndSwitch(None)


def test_switch_mode_wins_over_reject_like_1x():
    # 1.x catches the switch modes before RejectOperations
    rule = MagicFilter((RaisesRejectAndSwitch(),))
    assert check(rule, [1]) == (("ok", (bool, True)), ("ok", (bool, True)))
