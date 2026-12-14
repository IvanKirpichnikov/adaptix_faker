"""Private interfaces of the pinned Adaptix release."""

from adaptix._internal.morphing.model.basic_gen import get_skipped_fields
from adaptix._internal.morphing.model.crown_definitions import (
    InpCrown,
    InpDictCrown,
    InpFieldCrown,
    InpListCrown,
    InputNameLayoutRequest,
)
from adaptix._internal.morphing.model.loader_provider import ModelLoaderProvider
from adaptix._internal.morphing.request_cls import DumperRequest
from adaptix._internal.morphing.utils import try_normalize_type
from adaptix._internal.provider.fields import input_field_to_loc
from adaptix._internal.provider.loc_stack_filtering import LocStack, Pred
from adaptix._internal.provider.located_request import LocatedRequest, LocatedRequestMethodsProvider, for_predicate
from adaptix._internal.provider.location import GenericParamLoc, TypeHintLoc
from adaptix._internal.provider.methods_provider import method_handler
from adaptix._internal.provider.shape_provider import InputShapeRequest, provide_generic_resolved_shape
from adaptix._internal.provider.value_provider import ValueProvider
from adaptix._internal.type_tools import strip_tags
from adaptix.provider import Mediator

__all__ = [
    "DumperRequest",
    "GenericParamLoc",
    "try_normalize_type",
    "InpCrown",
    "InpDictCrown",
    "InpFieldCrown",
    "InpListCrown",
    "LocStack",
    "LocatedRequest",
    "LocatedRequestMethodsProvider",
    "Pred",
    "TypeHintLoc",
    "ValueProvider",
    "for_predicate",
    "input_field_to_loc",
    "method_handler",
    "model_input",
    "strip_tags",
]


def model_input(mediator: Mediator, stack: LocStack):
    shape = provide_generic_resolved_shape(mediator, InputShapeRequest(stack))
    layout = mediator.mandatory_provide(InputNameLayoutRequest(loc_stack=stack, shape=shape))
    ModelLoaderProvider()._validate_params(shape, layout, get_skipped_fields(shape, layout))
    return shape, layout.crown
