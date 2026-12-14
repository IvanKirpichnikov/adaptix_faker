from collections.abc import Callable, Hashable
from dataclasses import dataclass, field
from random import Random
from typing import Any, TypeVar, cast

from ._adaptix import LocStack

T = TypeVar("T")


class GenerationError(ValueError):
    """Generation could not produce a value satisfying the requested rules."""


class RecursionLimit(GenerationError):
    """Propagate a blocked path to the nearest legal termination point."""


@dataclass
class GenerationContext:
    random: Random
    locale: str
    _override: Callable[[LocStack], Any] | None = field(default=None, repr=False)
    _select_locale: Callable[[Random], str] | None = field(default=None, repr=False)
    _memo: dict[Hashable, object] = field(default_factory=dict, init=False, repr=False)

    def _for_model(self) -> "GenerationContext":
        return GenerationContext(self.random, self.locale, self._override)

    def _for_item(self, index: int) -> "GenerationContext":
        if self._select_locale is None:
            return self
        locale = self.locale if index == 0 else self._select_locale(self.random)
        return GenerationContext(self.random, locale, self._override)

    def get_or_create(self, key: Hashable, factory: Callable[["GenerationContext"], T]) -> T:
        if key not in self._memo:
            self._memo[key] = factory(self)
        return cast(T, self._memo[key])
