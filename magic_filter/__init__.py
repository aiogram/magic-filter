from . import operations
from .attrdict import AttrDict
from .magic import MagicFilter, MagicT, RegexpMode
from .operations.base import REJECTED

__all__ = (
    "__version__",
    "operations",
    "MagicFilter",
    "MagicT",
    "RegexpMode",
    "F",
    "AttrDict",
    "REJECTED",
)

__version__ = "1"

F = MagicFilter()
