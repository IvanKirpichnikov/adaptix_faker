from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

from adaptix import bound
from adaptix.provider import Mediator, Provider

from ._adaptix import (
    GenericParamLoc,
    InpCrown,
    InpDictCrown,
    InpFieldCrown,
    InpListCrown,
    LocatedRequest,
    Pred,
    ValueProvider,
    input_field_to_loc,
    method_handler,
    model_input,
)
from ._context import GenerationContext, RecursionLimit
from ._providers import BaseFakerProvider, FakerRequest, Generate
from ._settings import RecursionRequest

OMIT = object()


@dataclass(frozen=True)
class FillDefaultsRequest(LocatedRequest[bool]):
    pass


def fill_defaults(pred: Pred, enabled: bool) -> Provider:
    return bound(pred, ValueProvider(FillDefaultsRequest, enabled))


def _field(request: FakerRequest, generate: Generate | None, is_required: bool) -> Generate:
    def generate_field(ctx: GenerationContext) -> Any:
        if ctx._override is not None:
            value = ctx._override(request.loc_stack)
            if value is not OMIT:
                return value
        try:
            return OMIT if generate is None else generate(ctx)
        except RecursionLimit:
            if is_required:
                raise
            return OMIT

    return generate_field


class ModelProvider(BaseFakerProvider):
    def __init__(self, resolve: Callable[[FakerRequest], Generate], recursion: tuple[int, float]):
        self._resolve = resolve
        self._recursion = recursion

    def _defer(self, mediator: Mediator, request: FakerRequest, depth: int) -> Generate:
        stack = request.loc_stack
        while True:
            setting = mediator.mandatory_provide(RecursionRequest(stack))
            if setting is not None or not isinstance(stack.last, GenericParamLoc):
                break
            stack = stack.reversed_slice(1)
        max_depth, probability = setting or self._recursion
        generate: Generate | None = None
        decision = object()

        def recurse(ctx: GenerationContext) -> Any:
            nonlocal generate
            # Repeated items on the same field share a single continuation decision.
            if depth > max_depth or not (
                request._weighted or ctx.get_or_create(decision, lambda c: c.random.random() < probability)
            ):
                path = ".".join(loc.field_id for loc in request.loc_stack if hasattr(loc, "field_id"))
                raise RecursionLimit(f"Cannot terminate {request.last_loc.type!r} at {path}")
            if generate is None:
                # Resolve this exact path once using a new mediator, only if reached.
                generate = self._resolve(replace(request, _expand=True))
            return generate(ctx)

        return recurse

    @method_handler
    def provide(self, mediator: Mediator, request: FakerRequest) -> Generate:
        depth = sum(loc.type == request.last_loc.type for loc in request.loc_stack) - 1
        if depth and not request._expand:
            return self._defer(mediator, request, depth)

        shape, root = model_input(mediator, request.loc_stack)
        fill = mediator.mandatory_provide(FillDefaultsRequest(request.loc_stack))

        def compile_field(field_id: str) -> Generate:
            field = shape.fields_dict[field_id]
            child = FakerRequest(request.loc_stack.append_with(input_field_to_loc(field)))
            generate = None
            if fill or field.is_required:
                generate = mediator.mandatory_provide(
                    child, lambda _: f"Cannot generate field {field_id!r} of type {field.type!r}"
                )
            return _field(child, generate, field.is_required)

        generate_model = _compile_crown(root, compile_field)
        return lambda ctx: generate_model(ctx._for_model())


def _compile_crown(crown: InpCrown, compile_field: Callable[[str], Generate]) -> Generate:
    if isinstance(crown, InpFieldCrown):
        return compile_field(crown.id)
    if isinstance(crown, InpDictCrown):
        items = [(key, _compile_crown(node, compile_field)) for key, node in crown.map.items()]
        return lambda ctx: {key: value for key, gen in items if (value := gen(ctx)) is not OMIT}
    if isinstance(crown, InpListCrown):
        elements = [_compile_crown(node, compile_field) for node in crown.map]
        return lambda ctx: [gen(ctx) for gen in elements]
    return lambda ctx: None
