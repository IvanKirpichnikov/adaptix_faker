from collections.abc import Callable, Hashable
from dataclasses import dataclass, field
from random import Random
from typing import TypeVar, cast

T = TypeVar("T")


class GenerationError(ValueError):
    """Generation could not produce a value satisfying the requested rules."""


@dataclass
class GenerationContext:
    random: Random
    locale: str
    _memo: dict[Hashable, object] = field(default_factory=dict, init=False, repr=False)

    def get_or_create(self, key: Hashable, factory: Callable[["GenerationContext"], T]) -> T:
        if key not in self._memo:
            self._memo[key] = factory(self)
        return cast(T, self._memo[key])
