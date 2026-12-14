from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from adaptix import bound
from adaptix.provider import Mediator, Provider

from ._adaptix import (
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
from ._context import GenerationContext
from ._providers import BaseFakerProvider, FakerRequest, Generate

OMIT = object()


@dataclass(frozen=True)
class FillDefaultsRequest(LocatedRequest[bool]):
    pass


def fill_defaults(pred: Pred, enabled: bool) -> Provider:
    return bound(pred, ValueProvider(FillDefaultsRequest, enabled))


def _field(request: FakerRequest, generate: Generate | None) -> Generate:
    def generate_field(ctx: GenerationContext) -> Any:
        if ctx._override is not None:
            value = ctx._override(request.loc_stack)
            if value is not OMIT:
                return value
        return OMIT if generate is None else generate(ctx)

    return generate_field


class ModelProvider(BaseFakerProvider):
    @method_handler
    def provide(self, mediator: Mediator, request: FakerRequest) -> Generate:
        shape, root = model_input(mediator, request.loc_stack)
        fill = mediator.mandatory_provide(FillDefaultsRequest(request.loc_stack))

        def compile_field(field_id: str) -> Generate:
            field = shape.fields_dict[field_id]
            child = request.append_loc(input_field_to_loc(field))
            generate = mediator.mandatory_provide(child) if fill or field.is_required else None
            return _field(child, generate)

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
