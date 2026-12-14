import builtins
import datetime as dt
from collections.abc import Iterable
from copy import copy
from decimal import Decimal
from random import Random
from uuid import UUID

from adaptix import Retort
from adaptix.provider import Provider

from ._context import GenerationContext
from ._generators import GENERATORS, Generator
from ._locales import Locale, make_locale_selector


class FakerRetort(Retort):
    integer: Generator[int]
    float: Generator[builtins.float]
    boolean: Generator[bool]
    bytes: Generator[builtins.bytes]
    decimal: Generator[Decimal]
    uuid: Generator[UUID]
    date: Generator[dt.date]
    datetime: Generator[dt.datetime]
    time: Generator[dt.time]
    timedelta: Generator[dt.timedelta]
    date_of_birth: Generator[dt.date]
    first_name: Generator[str]
    last_name: Generator[str]
    name: Generator[str]
    full_name: Generator[str]
    username: Generator[str]
    email: Generator[str]
    phone_number: Generator[str]
    city: Generator[str]
    country: Generator[str]
    street: Generator[str]
    postcode: Generator[str]
    address: Generator[str]
    domain: Generator[str]
    url: Generator[str]
    ipv4: Generator[str]
    word: Generator[str]
    sentence: Generator[str]
    text: Generator[str]

    def __init__(
        self,
        *,
        seed: int | None = None,
        locale: Locale = "en_US",
        recipe: Iterable[Provider] = (),
    ) -> None:
        self._random = Random(seed)
        self._select_locale = make_locale_selector(locale)
        super().__init__(recipe=recipe)

    def _calculate_derived(self) -> None:
        super()._calculate_derived()
        # Retort.extend and Retort.replace shallow-copy before calculating derived state.
        self._random = copy(self._random)
        for name, function in GENERATORS.items():
            setattr(self, name, Generator(function, self._random, self._select_locale))

    def _new_context(self, seed: int | None = None) -> GenerationContext:
        random = self._random if seed is None else Random(seed)
        return GenerationContext(random, self._select_locale(random))
