from collections.abc import Container
from dataclasses import replace
from enum import Enum
from types import NoneType
from typing import Any, Literal, Union, get_args, get_origin

from adaptix.provider import CannotProvide, Mediator

from ._adaptix import GenericParamLoc, method_handler, try_normalize_type
from ._context import GenerationContext, GenerationError, RecursionLimit
from ._providers import BaseFakerProvider, FakerRequest, Generate, _dumped
from ._settings import NoneProbabilityRequest, SizeRequest, WeightsRequest


def _weights(mediator: Mediator, request: FakerRequest, choices: tuple) -> tuple[float, ...] | None:
    if not choices:
        raise GenerationError(f"No choices for {request.last_loc.type!r}.")
    weights = mediator.mandatory_provide(WeightsRequest(request.loc_stack))
    if weights is None:
        return None
    if NoneType in choices and None in weights:
        if NoneType in weights:
            raise ValueError("Specify only one weight for None.")
        weights = {NoneType if key is None else key: weight for key, weight in weights.items()}
    # Literal[True, 1] has two distinct choices even though True == 1.
    typed_choices = [(type(value), value) for value in choices]
    result = [0.0] * len(choices)
    for key, weight in weights.items():
        if (type(key), key) not in typed_choices:
            raise ValueError(f"{key!r} is not a choice for {request.last_loc.type!r}.")
        result[typed_choices.index((type(key), key))] = weight
    return tuple(result)


def _variant(mediator: Mediator, request: FakerRequest, args: tuple) -> Generate:
    weights = _weights(mediator, request, args)
    if weights is not None:
        request = replace(request, _weighted=True)
    branches = tuple(
        mediator.mandatory_provide(request.append_loc(GenericParamLoc(type=arg, generic_pos=index)))
        for index, arg in enumerate(args)
    )
    recursive = [i for i, arg in enumerate(args) if any(loc.type == arg for loc in request.loc_stack)]
    indices = list(range(len(args)))
    non_null = [i for i in indices if args[i] is not NoneType]
    probability = mediator.mandatory_provide(NoneProbabilityRequest(request.loc_stack))

    def variant(ctx: GenerationContext) -> Any:
        if weights is not None:
            index = ctx.random.choices(indices, weights)[0]
        elif recursive:
            # The deferred model makes the continuation decision, even for Node | None.
            index = ctx.random.choice(recursive)
        elif NoneType in args and ctx.random.random() < probability:
            index = args.index(NoneType)
        else:
            index = ctx.random.choice(non_null)
        remaining = indices.copy()
        while True:
            try:
                return branches[index](ctx)
            except RecursionLimit:
                remaining.remove(index)
                if not remaining:
                    raise
                index = ctx.random.choice(remaining)

    return variant


def _distinct(ctx: GenerationContext, generate: Generate, seen: Container, tp: Any) -> Any:
    for _ in range(1000):
        key = generate(ctx)
        try:
            if key not in seen:
                return key
        except TypeError as exc:
            raise GenerationError(f"Expected hashable keys for {tp!r}.") from exc
    raise GenerationError(f"Could not generate another distinct entry for {tp!r} in 1000 attempts.")


def _collection(mediator: Mediator, request: FakerRequest, origin: type, args: tuple) -> Generate:
    elements = [
        mediator.mandatory_provide(request.append_loc(GenericParamLoc(type=arg, generic_pos=index)))
        for index, arg in enumerate(args)
        if arg is not Ellipsis
    ]
    if origin is tuple and Ellipsis not in args:
        return lambda ctx: tuple(gen(ctx) for gen in elements)

    size = mediator.mandatory_provide(SizeRequest(request.loc_stack))
    generate = elements[0]

    def collect(ctx: GenerationContext) -> Any:
        count = ctx.random.randint(*size)
        try:
            if origin in (list, tuple):
                return origin(generate(ctx._for_item(i)) for i in range(count))

            if origin is dict:
                result: dict[Any, Any] = {}
                for i in range(count):
                    item = ctx._for_item(i)
                    key = _distinct(item, generate, result, request.last_loc.type)
                    result[key] = elements[1](item)
                return result

            # Set members may still be unhashable model inputs until loading.
            values: list[Any] = []
            for i in range(count):
                values.append(_distinct(ctx._for_item(i), generate, values, request.last_loc.type))
            return values
        except RecursionLimit:
            return () if origin is tuple else {} if origin is dict else []

    return collect


class CompoundProvider(BaseFakerProvider):
    @method_handler
    def provide(self, mediator: Mediator, request: FakerRequest) -> Generate:
        norm = try_normalize_type(request.last_loc.type)
        origin = norm.origin
        # Normalization rewrites Literal[None, ...] as a union, losing the literal weight keys.
        if get_origin(request.last_loc.type) is Literal:
            choices = get_args(request.last_loc.type)
        elif origin is Union:
            return _variant(mediator, request, tuple(arg.source for arg in norm.args))
        elif origin in (list, tuple, set, frozenset, dict):
            args = tuple(arg if arg is Ellipsis else arg.source for arg in norm.args)
            return _collection(mediator, request, origin, args)
        elif isinstance(origin, type) and issubclass(origin, Enum):
            choices = tuple(origin)
        else:
            raise CannotProvide
        weights = _weights(mediator, request, choices)
        return _dumped(mediator, request, lambda ctx: ctx.random.choices(choices, weights)[0])
