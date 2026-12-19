"""Read-only view of a filter's operation chain, for tools that analyse filters."""

from typing import Optional, Tuple

from magic_filter.magic import MagicFilter
from magic_filter.operations import BaseOperation

__all__ = ("operations",)


def operations(magic: MagicFilter) -> Optional[Tuple[BaseOperation, ...]]:
    """
    The operations ``magic.resolve`` folds over, in order.

    Returns ``None`` when ``type(magic)`` overrides ``resolve``: the chain then
    does not describe what the filter does, and a consumer must treat the filter
    as opaque.

    The tuple is the filter's own, not a copy. It is immutable; the operations in
    it are immutable by contract (see :class:`BaseOperation`) and must not be
    changed, because the filter caches the runner it builds from them.

    Guaranteed within a major version:

    - the built-in operation classes keep their names and their public
      (non-underscore) attributes;
    - the resolve semantics hold: ``REJECTED``, ``important`` and the switch
      modes of ``F[:]`` / ``F[...]`` (``SwitchModeToAll`` / ``SwitchModeToAny``).

    Not guaranteed: which operation classes a given ``F`` expression produces.
    Consumers must dispatch on the exact type (``ImportantCombinationOperation``
    subclasses ``CombinationOperation``, for example) and treat anything they do
    not recognise as opaque.
    """
    if type(magic).resolve is not MagicFilter.resolve:
        return None
    return magic._operations
