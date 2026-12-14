from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction
from math import isfinite
from typing import Any

from adaptix import bound
from adaptix.provider import Provider

from ._adaptix import LocatedRequest, Pred, ValueProvider


@dataclass(frozen=True)
class SizeRequest(LocatedRequest[tuple[int, int]]):
    pass


@dataclass(frozen=True)
class NoneProbabilityRequest(LocatedRequest[float]):
    pass


@dataclass(frozen=True)
class WeightsRequest(LocatedRequest[Mapping[Any, float] | None]):
    pass


@dataclass(frozen=True)
class RecursionRequest(LocatedRequest[tuple[int, float] | None]):
    pass


def check_size(size: tuple[int, int]) -> tuple[int, int]:
    if (
        not isinstance(size, tuple)
        or len(size) != 2
        or not all(type(n) is int for n in size)
        or not 0 <= size[0] <= size[1]
    ):
        raise ValueError("Expected integer collection bounds with 0 <= min <= max.")
    return size


def check_probability(p: float) -> float:
    if not isinstance(p, (int, float)) or not 0 <= p <= 1:
        raise ValueError("Probability must be between 0 and 1.")
    return p


def check_recursion(max_depth: int, probability: float) -> tuple[int, float]:
    if type(max_depth) is not int or max_depth < 0:
        raise ValueError("Maximum depth must be a nonnegative integer.")
    return max_depth, check_probability(probability)


def collection_size(pred: Pred, *, min: int, max: int) -> Provider:
    return bound(pred, ValueProvider(SizeRequest, check_size((min, max))))


def none_probability(pred: Pred, p: float) -> Provider:
    return bound(pred, ValueProvider(NoneProbabilityRequest, check_probability(p)))


def recursion(pred: Pred, *, max_depth: int, probability: float) -> Provider:
    return bound(pred, ValueProvider(RecursionRequest, check_recursion(max_depth, probability)))


def weighted_choice(pred: Pred, weights: Mapping[Any, float]) -> Provider:
    if not isinstance(weights, Mapping) or not any(weights.values()):
        raise ValueError("At least one weight must be positive.")
    for weight in weights.values():
        if not isinstance(weight, (int, float)) or weight < 0 or (isinstance(weight, float) and not isfinite(weight)):
            raise ValueError("Weights must be finite nonnegative numbers.")
    largest = Fraction(max(weights.values()))
    scaled = {key: float(Fraction(value) / largest) for key, value in weights.items()}
    return bound(pred, ValueProvider(WeightsRequest, scaled))
