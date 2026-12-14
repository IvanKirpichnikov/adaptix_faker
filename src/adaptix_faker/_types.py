from collections.abc import Container
from enum import Enum
from types import NoneType
from typing import Any, Literal, Union, get_args, get_origin

from adaptix.provider import CannotProvide, Mediator

from ._adaptix import GenericParamLoc, method_handler, strip_tags, try_normalize_type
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
    branches = tuple(
        mediator.mandatory_provide(
            FakerRequest(
                request.loc_stack.append_with(GenericParamLoc(type=arg, generic_pos=index)),
                _weighted=weights is not None and weights[index] > 0,
            )
        )
        for index, arg in enumerate(args)
    )
    ancestors = [strip_tags(try_normalize_type(loc.type)) for loc in request.loc_stack]
    recursive = {i for i, arg in enumerate(args) if strip_tags(try_normalize_type(arg)) in ancestors}
    probability = mediator.mandatory_provide(NoneProbabilityRequest(request.loc_stack))

    def choose(ctx: GenerationContext, remaining: list[int]) -> int:
        if weights is not None:
            available = [weights[i] for i in remaining]
            if any(available):
                return ctx.random.choices(remaining, available)[0]
        if repeated := [i for i in remaining if i in recursive]:
            # The deferred model makes the continuation decision, even for Node | None.
            return ctx.random.choice(repeated)
        non_null = [i for i in remaining if args[i] is not NoneType]
        if len(non_null) < len(remaining) and (not non_null or ctx.random.random() < probability):
            return args.index(NoneType)
        return ctx.random.choice(non_null)

    def variant(ctx: GenerationContext) -> Any:
        remaining = list(range(len(args)))
        while True:
            index = choose(ctx, remaining)
            try:
                return branches[index](ctx)
            except RecursionLimit:
                remaining.remove(index)
                if not remaining:
                    raise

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
        mediator.mandatory_provide(
            FakerRequest(request.loc_stack.append_with(GenericParamLoc(type=arg, generic_pos=index)))
        )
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

            values: list[Any] = []
            for i in range(count):
                values.append(_distinct(ctx._for_item(i), generate, values, request.last_loc.type))
            if origin is frozenset:
                try:
                    return frozenset(values)
                except TypeError:
                    pass  # Model inputs can still be dictionaries.
            return values
        except RecursionLimit:
            return origin() if origin in (tuple, dict, frozenset) else []

    return collect


class CompoundProvider(BaseFakerProvider):
    @method_handler
    def union_size(self, mediator: Mediator, request: SizeRequest) -> tuple[int, int]:
        # A rule targeting the branch has already had priority over the enclosing field.
        if (
            isinstance(request.last_loc, GenericParamLoc)
            and try_normalize_type(request.loc_stack[-2].type).origin is Union
        ):
            return mediator.mandatory_provide(SizeRequest(request.loc_stack.reversed_slice(1)))
        raise CannotProvide

    @method_handler
    def provide(self, mediator: Mediator, request: FakerRequest) -> Generate:
        norm = try_normalize_type(request.last_loc.type)
        origin = norm.origin
        # Normalization rewrites Literal[None, ...] as a union, losing the literal weight keys.
        raw_origin: Any = get_origin(request.last_loc.type)
        if raw_origin is Literal:
            choices = get_args(request.last_loc.type)
        elif origin is Literal:
            choices = norm.args
        elif origin is None:
            choices = (None,)
        elif origin is Union:
            args = tuple(NoneType if arg.origin is None else arg.source for arg in norm.args)
            return _variant(mediator, request, args)
        elif origin in (list, tuple, set, frozenset, dict):
            args = tuple(arg if arg is Ellipsis else arg.source for arg in norm.args)
            return _collection(mediator, request, origin, args)
        elif isinstance(origin, type) and issubclass(origin, Enum):
            choices = tuple(origin)
        else:
            raise CannotProvide
        weights = _weights(mediator, request, choices)
        return _dumped(mediator, request, lambda ctx: ctx.random.choices(choices, weights)[0])
