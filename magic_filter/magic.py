import operator
import re
from functools import wraps
from itertools import groupby
from typing import (
    Any,
    Callable,
    Container,
    Dict,
    List,
    Optional,
    Pattern,
    Sequence,
    Tuple,
    Type,
    TypeVar,
    Union,
)
from warnings import warn

from magic_filter.exceptions import (
    ParamsConflict,
    RejectOperations,
    SwitchModeToAll,
    SwitchModeToAny,
)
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
from magic_filter.operations.base import REJECTED, Step
from magic_filter.util import and_op, contains_op, in_op, not_contains_op, not_in_op, or_op

MagicT = TypeVar("MagicT", bound="MagicFilter")


def _step_of(operation: BaseOperation) -> Step:
    # A subclass that overrides only `resolve` keeps its own semantics:
    # take `compile` only when no class below it in the MRO redefines `resolve`.
    owner = next(
        (klass for klass in type(operation).__mro__ if "compile" in vars(klass) or "resolve" in vars(klass)),
        None,
    )
    return operation.compile() if owner is not None and "compile" in vars(owner) else operation.resolve


def _getattr_path(names: Tuple[str, ...]) -> Step:
    def step(value: Any, initial_value: Any) -> Any:
        for name in names:
            value = getattr(value, name, REJECTED)
            if value is REJECTED:
                return REJECTED
        return value

    return step


def _steps(operations: Sequence[BaseOperation]) -> List[Tuple[Step, bool]]:
    """``(step, important)`` per operation; consecutive plain attribute lookups fuse into one."""
    steps: List[Tuple[Step, bool]] = []
    for is_attr, group in groupby(operations, key=lambda op: type(op) is GetAttributeOperation):
        ops = tuple(group)
        if is_attr and len(ops) > 1:
            steps.append((_getattr_path(tuple(op.name for op in ops)), False))  # type: ignore
        else:
            steps.extend((_step_of(op), op.important) for op in ops)
    return steps


def _chain(steps: List[Tuple[Step, bool]]) -> Callable[[Any], Any]:
    """Run the steps in a flat loop (no recursion, so any chain length works)."""
    functions = tuple(step for step, _ in steps)
    count = len(functions)
    # on_reject[i]: index of the nearest important step after i, or `count` if there is none
    on_reject = [count] * count
    for index in range(count - 2, -1, -1):
        on_reject[index] = index + 1 if steps[index + 1][1] else on_reject[index + 1]

    def run(value: Any, initial_value: Any, index: int) -> Any:
        while index < count:
            try:
                value = functions[index](value, initial_value)
            except SwitchModeToAll:  # the switch modes are caught before RejectOperations, as in 1.x
                # The rest of the chain, re-rooted on each item
                return all(run(item, item, index + 1) for item in value)
            except SwitchModeToAny:
                return any(run(item, item, index + 1) for item in value)
            except RejectOperations:
                value = REJECTED
            if value is REJECTED:
                # Skip to the next important step with None, or finish with None
                index = on_reject[index]
                value = None
            else:
                index += 1
        return value

    def compiled(value: Any) -> Any:
        return run(value, value, 0)

    return compiled


class RegexpMode:
    SEARCH = "search"
    MATCH = "match"
    FINDALL = "findall"
    FINDITER = "finditer"
    FULLMATCH = "fullmatch"


class MagicFilter:
    __slots__ = ("_operations", "_compiled")

    def __init__(self, operations: Tuple[BaseOperation, ...] = ()) -> None:
        self._operations = operations
        self._compiled: Optional[Callable[[Any], Any]] = None

    # An instance of MagicFilter cannot be used as an iterable object because objects
    # with a __getitem__ method can be endlessly iterated, which is not the desired behavior.
    __iter__ = None

    @classmethod
    def ilter(cls, magic: "MagicFilter") -> Callable[[Any], Any]:
        @wraps(magic.resolve)
        def wrapper(value: Any) -> Any:
            return magic.resolve(value)

        return wrapper

    @classmethod
    def _new(cls: Type[MagicT], operations: Tuple[BaseOperation, ...]) -> MagicT:
        return cls(operations=operations)

    def _extend(self: MagicT, operation: BaseOperation) -> MagicT:
        return self._new(self._operations + (operation,))

    def _replace_last(self: MagicT, operation: BaseOperation) -> MagicT:
        return self._new(self._operations[:-1] + (operation,))

    def _exclude_last(self: MagicT) -> MagicT:
        return self._new(self._operations[:-1])

    @property
    def operations(self) -> Tuple[BaseOperation, ...]:
        """The operations of this filter in application order (read-only)."""
        return self._operations

    def compile(self) -> Callable[[Any], Any]:
        """
        Return ``check(value)``, equal to ``self.resolve(value)`` for every value.

        Built on the first call and cached: once cached, every call returns the same object.
        """
        compiled = self._compiled
        if compiled is None:
            # ponytail: no lock; threads racing on the first call may each build an equivalent
            # closure, and the last write wins
            compiled = self._compiled = _chain(_steps(self._operations))
        return compiled

    def __getstate__(self) -> Any:
        # The cached closure is not picklable; it is rebuilt on demand
        state: Tuple[Optional[Dict[str, Any]], Dict[str, Any]] = super().__getstate__()  # type: ignore
        instance_dict, slots = state
        slots.pop("_compiled", None)
        return instance_dict, slots

    def __setstate__(self, state: Any) -> None:
        instance_dict, slots = state
        if instance_dict:
            self.__dict__.update(instance_dict)
        for name, value in slots.items():
            setattr(self, name, value)
        self._compiled = None

    def __bool__(self) -> bool:
        return True

    def resolve(self: MagicT, value: Any) -> Any:
        return (self._compiled or self.compile())(value)

    def __getattr__(self: MagicT, item: Any) -> MagicT:
        if item.startswith("_"):
            raise AttributeError(f"{type(self).__name__!r} object has no attribute {item!r}")
        return self._extend(GetAttributeOperation(name=item))

    attr_ = __getattr__

    def __getitem__(self: MagicT, item: Any) -> MagicT:
        if isinstance(item, MagicFilter):
            return self._extend(SelectorOperation(inner=item))
        return self._extend(GetItemOperation(key=item))

    def __len__(self) -> int:
        raise TypeError(f"Length can't be taken using len() function. Use {type(self).__name__}.len() instead.")

    def __eq__(self: MagicT, other: Any) -> MagicT:  # type: ignore
        return self._extend(ComparatorOperation(right=other, comparator=operator.eq))

    def __ne__(self: MagicT, other: Any) -> MagicT:  # type: ignore
        return self._extend(ComparatorOperation(right=other, comparator=operator.ne))

    def __lt__(self: MagicT, other: Any) -> MagicT:
        return self._extend(ComparatorOperation(right=other, comparator=operator.lt))

    def __gt__(self: MagicT, other: Any) -> MagicT:
        return self._extend(ComparatorOperation(right=other, comparator=operator.gt))

    def __le__(self: MagicT, other: Any) -> MagicT:
        return self._extend(ComparatorOperation(right=other, comparator=operator.le))

    def __ge__(self: MagicT, other: Any) -> MagicT:
        return self._extend(ComparatorOperation(right=other, comparator=operator.ge))

    def __invert__(self: MagicT) -> MagicT:
        if (
            self._operations
            and isinstance(self._operations[-1], ImportantFunctionOperation)
            and self._operations[-1].function == operator.not_
        ):
            return self._exclude_last()
        return self._extend(ImportantFunctionOperation(function=operator.not_))

    def __call__(self: MagicT, *args: Any, **kwargs: Any) -> MagicT:
        return self._extend(CallOperation(args=args, kwargs=kwargs))

    def __and__(self: MagicT, other: Any) -> MagicT:
        if isinstance(other, MagicFilter):
            return self._extend(CombinationOperation(right=other, combinator=and_op))
        return self._extend(CombinationOperation(right=other, combinator=operator.and_))

    def __rand__(self: MagicT, other: Any) -> MagicT:
        return self._extend(RCombinationOperation(left=other, combinator=operator.and_))

    def __or__(self: MagicT, other: Any) -> MagicT:
        if isinstance(other, MagicFilter):
            return self._extend(ImportantCombinationOperation(right=other, combinator=or_op))
        return self._extend(ImportantCombinationOperation(right=other, combinator=operator.or_))

    def __ror__(self: MagicT, other: Any) -> MagicT:
        return self._extend(RCombinationOperation(left=other, combinator=operator.or_))

    def __xor__(self: MagicT, other: Any) -> MagicT:
        return self._extend(CombinationOperation(right=other, combinator=operator.xor))

    def __rxor__(self: MagicT, other: Any) -> MagicT:
        return self._extend(RCombinationOperation(left=other, combinator=operator.xor))

    def __rshift__(self: MagicT, other: Any) -> MagicT:
        return self._extend(CombinationOperation(right=other, combinator=operator.rshift))

    def __rrshift__(self: MagicT, other: Any) -> MagicT:
        return self._extend(RCombinationOperation(left=other, combinator=operator.rshift))

    def __lshift__(self: MagicT, other: Any) -> MagicT:
        return self._extend(CombinationOperation(right=other, combinator=operator.lshift))

    def __rlshift__(self: MagicT, other: Any) -> MagicT:
        return self._extend(RCombinationOperation(left=other, combinator=operator.lshift))

    def __add__(self: MagicT, other: Any) -> MagicT:
        return self._extend(CombinationOperation(right=other, combinator=operator.add))

    def __radd__(self: MagicT, other: Any) -> MagicT:
        return self._extend(RCombinationOperation(left=other, combinator=operator.add))

    def __sub__(self: MagicT, other: Any) -> MagicT:
        return self._extend(CombinationOperation(right=other, combinator=operator.sub))

    def __rsub__(self: MagicT, other: Any) -> MagicT:
        return self._extend(RCombinationOperation(left=other, combinator=operator.sub))

    def __mul__(self: MagicT, other: Any) -> MagicT:
        return self._extend(CombinationOperation(right=other, combinator=operator.mul))

    def __rmul__(self: MagicT, other: Any) -> MagicT:
        return self._extend(RCombinationOperation(left=other, combinator=operator.mul))

    def __truediv__(self: MagicT, other: Any) -> MagicT:
        return self._extend(CombinationOperation(right=other, combinator=operator.truediv))

    def __rtruediv__(self: MagicT, other: Any) -> MagicT:
        return self._extend(RCombinationOperation(left=other, combinator=operator.truediv))

    def __floordiv__(self: MagicT, other: Any) -> MagicT:
        return self._extend(CombinationOperation(right=other, combinator=operator.floordiv))

    def __rfloordiv__(self: MagicT, other: Any) -> MagicT:
        return self._extend(RCombinationOperation(left=other, combinator=operator.floordiv))

    def __mod__(self: MagicT, other: Any) -> MagicT:
        return self._extend(CombinationOperation(right=other, combinator=operator.mod))

    def __rmod__(self: MagicT, other: Any) -> MagicT:
        return self._extend(RCombinationOperation(left=other, combinator=operator.mod))

    def __matmul__(self: MagicT, other: Any) -> MagicT:
        return self._extend(CombinationOperation(right=other, combinator=operator.matmul))

    def __rmatmul__(self: MagicT, other: Any) -> MagicT:
        return self._extend(RCombinationOperation(left=other, combinator=operator.matmul))

    def __pow__(self: MagicT, other: Any) -> MagicT:
        return self._extend(CombinationOperation(right=other, combinator=operator.pow))

    def __rpow__(self: MagicT, other: Any) -> MagicT:
        return self._extend(RCombinationOperation(left=other, combinator=operator.pow))

    def __pos__(self: MagicT) -> MagicT:
        return self._extend(FunctionOperation(function=operator.pos))

    def __neg__(self: MagicT) -> MagicT:
        return self._extend(FunctionOperation(function=operator.neg))

    def is_(self: MagicT, value: Any) -> MagicT:
        return self._extend(CombinationOperation(right=value, combinator=operator.is_))

    def is_not(self: MagicT, value: Any) -> MagicT:
        return self._extend(CombinationOperation(right=value, combinator=operator.is_not))

    def in_(self: MagicT, iterable: Union[Container[Any], MagicT]) -> MagicT:
        return self._extend(FunctionOperation(in_op, iterable))

    def not_in(self: MagicT, iterable: Union[Container[Any], MagicT]) -> MagicT:
        return self._extend(FunctionOperation(not_in_op, iterable))

    def contains(self: MagicT, value: Any) -> MagicT:
        return self._extend(FunctionOperation(contains_op, value))

    def not_contains(self: MagicT, value: Any) -> MagicT:
        return self._extend(FunctionOperation(not_contains_op, value))

    def len(self: MagicT) -> MagicT:
        return self._extend(FunctionOperation(len))

    def regexp(
        self: MagicT,
        pattern: Union[str, Pattern[str]],
        *,
        mode: Optional[str] = None,
        search: Optional[bool] = None,
        flags: Union[int, re.RegexFlag] = 0,
    ) -> MagicT:

        if search is not None:
            warn(
                "Param 'search' is deprecated, use 'mode' instead.",
                DeprecationWarning,
            )

            if mode is not None:
                msg = "Can't pass both 'search' and 'mode' params."
                raise ParamsConflict(msg)

            mode = RegexpMode.SEARCH if search else RegexpMode.MATCH

        if mode is None:
            mode = RegexpMode.MATCH

        if isinstance(pattern, str):
            pattern = re.compile(pattern, flags=flags)

        regexp_func = getattr(pattern, mode)
        return self._extend(FunctionOperation(regexp_func))

    def func(self: MagicT, func: Callable[..., Any], *args: Any, **kwargs: Any) -> MagicT:
        return self._extend(FunctionOperation(func, *args, **kwargs))

    def cast(self: MagicT, func: Callable[[Any], Any]) -> MagicT:
        return self._extend(CastOperation(func))

    def extract(self: MagicT, magic: "MagicT") -> MagicT:
        return self._extend(ExtractOperation(magic))
