from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from types import NoneType
from typing import Any, Union
from uuid import UUID

from adaptix import P, bound
from adaptix.provider import CannotProvide, Mediator, Provider

from ._adaptix import (
    DumperRequest,
    LocatedRequest,
    LocatedRequestMethodsProvider,
    Pred,
    ValueProvider,
    method_handler,
    strip_tags,
    try_normalize_type,
)
from ._context import GenerationContext
from ._generators import GENERATORS, Generator

Generate = Callable[[GenerationContext], Any]


@dataclass(frozen=True)
class FakerRequest(LocatedRequest[Generate]):
    """Resolve a function that creates loader input at this location."""

    _weighted: bool = False
    _expand: bool = False


class BaseFakerProvider(LocatedRequestMethodsProvider):
    """Base for class-based generation rules."""


def fake_provider(pred: Pred) -> Callable[[Generate], Provider]:
    def decorate(generate: Generate) -> Provider:
        return bound(pred, ValueProvider(FakerRequest, generate))

    return decorate


def _dumped(mediator: Mediator, request: FakerRequest, generate: Generate) -> Generate:
    dump = mediator.mandatory_provide(DumperRequest(request.loc_stack))
    return lambda ctx: dump(generate(ctx))


class _TypedProvider(BaseFakerProvider):
    def __init__(self, generate: Generate):
        self._generate = generate

    @method_handler
    def provide(self, mediator: Mediator, request: FakerRequest) -> Generate:
        return _dumped(mediator, request, self._generate)


def fake(pred: Pred, generator: Generator) -> Provider:
    return bound(pred, _TypedProvider(generator._generate))


_SCALARS = {
    str: "word",
    Any: "word",
    int: "integer",
    float: "float",
    bool: "boolean",
    bytes: "bytes",
    Decimal: "decimal",
    UUID: "uuid",
    date: "date",
    datetime: "datetime",
    time: "time",
    timedelta: "timedelta",
}


class ScalarProvider(BaseFakerProvider):
    @method_handler
    def provide(self, mediator: Mediator, request: FakerRequest) -> Generate:
        tp = request.last_loc.type
        norm = try_normalize_type(tp)
        base = strip_tags(norm).source
        if base != tp:
            return mediator.mandatory_provide(request.with_loc_stack(request.loc_stack.replace_last_type(base)))
        if tp is None or tp is NoneType:
            return lambda ctx: None
        if tp not in _SCALARS:
            raise CannotProvide
        return _dumped(mediator, request, GENERATORS[_SCALARS[tp]])


def _named(name: str, tp: type):
    # A union branch occupies its own GenericParamLoc after the named field.
    return (P[name] & P[tp]) | (P[name][tp] & P[Union][tp])


NAME_RULES = [
    bound(_named(name, str), _TypedProvider(generate))
    for name, generate in GENERATORS.items()
    if name not in _SCALARS.values() and name != "date_of_birth"
]
NAME_RULES.append(bound(_named("date_of_birth", date), _TypedProvider(GENERATORS["date_of_birth"])))
NAME_RULES.extend(
    bound(_named(rf".+_{name}", str), _TypedProvider(GENERATORS[name])) for name in ("email", "first_name", "last_name")
)
