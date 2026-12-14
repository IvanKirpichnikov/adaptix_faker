import builtins
import datetime as dt
from collections.abc import Callable, Iterable, Mapping
from copy import copy
from decimal import Decimal
from random import Random
from typing import Any, TypeVar
from uuid import UUID

from adaptix import P, ProviderNotFoundError, Retort
from adaptix.provider import Provider, create_loc_stack_checker

from ._adaptix import LocStack, Pred, TypeHintLoc, ValueProvider
from ._context import GenerationContext
from ._generators import GENERATORS, Generator
from ._locales import Locale, make_locale_selector
from ._model import OMIT, FillDefaultsRequest, ModelProvider
from ._providers import NAME_RULES, FakerRequest, Generate, ScalarProvider, fake_provider
from ._settings import (
    NoneProbabilityRequest,
    RecursionRequest,
    SizeRequest,
    WeightsRequest,
    check_probability,
    check_recursion,
    check_size,
)
from ._types import CompoundProvider

T = TypeVar("T")


def _constant(value: Any) -> Generate:
    return lambda ctx: value


class FakerRetort(Retort):
    recipe = [*NAME_RULES, ScalarProvider(), CompoundProvider()]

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
        fill_defaults: bool = True,
        collection_size: tuple[int, int] = (1, 5),
        none_probability: builtins.float = 0.2,
        max_depth: int = 5,
        recursion_probability: builtins.float = 0.3,
        recipe: Iterable[Provider] = (),
    ) -> None:
        self._fill_defaults = fill_defaults
        self._size = check_size(collection_size)
        self._none_probability = check_probability(none_probability)
        self._recursion = check_recursion(max_depth, recursion_probability)
        self._random = Random(seed)
        self._select_locale = make_locale_selector(locale)
        super().__init__(recipe=recipe)

    def _calculate_derived(self) -> None:
        super()._calculate_derived()
        self._data_cache: dict[Any, Generate] = {}
        self._faker_cache: dict[Any, Callable[[], Any]] = {}
        # Retort.extend and Retort.replace shallow-copy before calculating derived state.
        self._random = copy(self._random)
        for name, function in GENERATORS.items():
            setattr(self, name, Generator(function, self._random, self._select_locale))

    def _new_context(self, seed: int | None = None) -> GenerationContext:
        random = self._random if seed is None else Random(seed)
        return GenerationContext(random, self._select_locale(random), _select_locale=self._select_locale)

    def _get_recipe_tail(self):
        return (
            *super()._get_recipe_tail(),
            ValueProvider(FillDefaultsRequest, self._fill_defaults),
            ValueProvider(SizeRequest, self._size),
            ValueProvider(NoneProbabilityRequest, self._none_probability),
            ValueProvider(WeightsRequest, None),
            ValueProvider(RecursionRequest, None),
            ModelProvider(self._resolve, self._recursion),
        )

    def _resolve(self, request: FakerRequest) -> Generate:
        return self._facade_provide(request, error_message=f"Cannot generate input for type {request.last_loc.type!r}")

    def _get_data_generator(self, tp: Any) -> Generate:
        if tp not in self._data_cache:
            self._data_cache[tp] = self._resolve(FakerRequest(LocStack(TypeHintLoc(type=tp))))
        return self._data_cache[tp]

    def fake_data(self, tp: Any, *, seed: int | None = None, overrides: Mapping[Pred, Any] | None = None) -> Any:
        if not overrides:
            return self._get_data_generator(tp)(self._new_context(seed))

        rules = [(create_loc_stack_checker(pred), value) for pred, value in overrides.items()]
        try:
            generate = self._get_data_generator(tp)
        except ProviderNotFoundError:
            # A field may have a loader but no generator. Retry with field-only
            # providers in an isolated recipe so no overrides enter our caches.
            generate = self.extend(
                recipe=[fake_provider(P[".*"] & checker)(_constant(value)) for checker, value in rules]
            )._get_data_generator(tp)

        mediator = self._create_mediator(FakerRequest(LocStack(TypeHintLoc(type=tp))))

        def lookup(stack: LocStack) -> Any:
            for checker, value in rules:
                if checker.check_loc_stack(mediator, stack):
                    return value
            return OMIT

        ctx = self._new_context(seed)
        ctx._override = lookup
        return generate(ctx)

    def fake(self, tp: type[T], *, seed: int | None = None, overrides: Mapping[Pred, Any] | None = None) -> T:
        return self.get_loader(tp)(self.fake_data(tp, seed=seed, overrides=overrides))

    def get_faker(self, tp: type[T]) -> Callable[[], T]:
        if tp not in self._faker_cache:
            generate = self._get_data_generator(tp)
            load = self.get_loader(tp)
            self._faker_cache[tp] = lambda: load(generate(self._new_context()))
        return self._faker_cache[tp]
