from dataclasses import dataclass
from enum import Enum
from typing import Annotated, Generic, Literal, TypeVar

import pytest
from adaptix import P

from adaptix_faker import (
    BaseFakerProvider,
    FakerRequest,
    FakerRetort,
    GenerationError,
    collection_size,
    fake_provider,
    for_predicate,
    method_handler,
    none_probability,
    recursion,
    weighted_choice,
)


@dataclass
class Node:
    value: int
    children: "list[Node]"


@dataclass
class Pair:
    left: Node
    right: Node


@dataclass
class Link:
    child: "Link | None"


@dataclass
class Required:
    child: "Required"


@dataclass
class A:
    value: int


@dataclass
class B:
    value: int


def test_bound():
    r = FakerRetort(max_depth=1, recursion_probability=1, collection_size=(1, 1))
    assert r.fake(Node).children[0].children == []
    pair = r.fake(Pair)
    assert pair.left is not pair.right
    assert len(pair.left.children) == len(pair.right.children) == 1


def test_ambiguous():
    r = FakerRetort(recipe=[weighted_choice(A | B, {B: 1})])
    assert isinstance(r.fake(A | B), A)


def test_recursion_settings_and_path():
    @fake_provider(P[Node].children.generic_arg(0, Node).value)
    def descendant(ctx):
        return -10

    r = FakerRetort(
        max_depth=0,
        recipe=[
            recursion(P[Node].children, max_depth=1, probability=1),
            collection_size(P.children, min=2, max=2),
            descendant,
        ],
    )
    root = r.fake(Node)
    assert root.value != -10
    assert root.children == [Node(-10, []), Node(-10, [])]
    assert root.children[0] is not root.children[1]
    result = r.fake(Node, overrides={P[Node].children[Node].value: -20})
    assert result.children == [Node(-20, []), Node(-20, [])]


def test_recursive_optional():
    assert FakerRetort(recursion_probability=0, none_probability=0).fake(Link) == Link(None)
    assert FakerRetort(recursion_probability=1, max_depth=2, none_probability=1).fake(Link) == Link(Link(Link(None)))
    assert FakerRetort(max_depth=0, recursion_probability=1).fake(Link) == Link(None)
    r = FakerRetort(recursion_probability=0, max_depth=1, recipe=[weighted_choice(P.child, {Link: 1})])
    assert r.fake(Link) == Link(Link(None))


@dataclass
class TaggedLink:
    child: "Annotated[TaggedLink, 'tag'] | None"


def test_tagged_recursion():
    r = FakerRetort(recursion_probability=1, none_probability=1, max_depth=1)
    assert r.fake(TaggedLink) == TaggedLink(TaggedLink(None))


@dataclass
class Branch:
    next: "Branch | int"


@dataclass
class Default:
    next: "Default" = None


def test_recursion_terminators():
    r = FakerRetort(recursion_probability=1, max_depth=1)
    assert isinstance(r.fake(Branch).next.next, int)
    assert r.fake_data(Default) == {"next": {}}
    assert FakerRetort(recursion_probability=0).fake(Node).children == []


def test_impossible():
    with pytest.raises(GenerationError, match=r"Required.*child"):
        FakerRetort(max_depth=1, recursion_probability=1).fake(Required)


class Color(Enum):
    RED = "r"
    GREEN = "g"


@dataclass
class Options:
    color: Color
    size: Literal["S", "L"]
    email: str | None
    work_email: str | None
    score: int | str


def test_local_choices():
    r = FakerRetort(
        none_probability=1,
        recipe=[
            weighted_choice(P.color, {Color.GREEN: 1}),
            weighted_choice(P.size, {"S": 0, "L": 1}),
            none_probability(P.email, 0),
            weighted_choice(P.score, {str: 1}),
        ],
    )
    obj = r.fake(Options, seed=4)
    assert obj.color is Color.GREEN and obj.size == "L"
    assert obj.work_email is None and "@" in obj.email
    assert isinstance(obj.score, str)
    assert r.fake_data(Options, seed=4)["color"] == "g"
    assert FakerRetort(none_probability=0).fake(Options).work_email.count("@") == 1
    assert FakerRetort(none_probability=1).fake(int | None) is None


T = TypeVar("T")


@dataclass
class Box(Generic[T]):
    value: T


def test_containers():
    @fake_provider(P[Box].value.generic_arg(1, int))
    def second(ctx):
        return -1

    r = FakerRetort(collection_size=(3, 3), recipe=[second])
    assert r.fake(Box[tuple[Literal[0], int]]) == Box((0, -1))
    for tp in (list[int], set[int], frozenset[int], dict[int, str], tuple[int, ...], list[Annotated[int, "a"]]):
        value = r.fake(tp, seed=4)
        assert len(value) == 3 and all(isinstance(item, int) for item in value)
        assert value == r.load(r.fake_data(tp, seed=4), tp)
    assert FakerRetort(collection_size=(0, 0)).fake(list[int]) == []


@pytest.mark.parametrize("tp", [dict[Literal["only"], int], set[Literal[0]], frozenset[Literal[False]]])
def test_duplicate_exhaustion(tp):
    with pytest.raises(GenerationError, match="distinct"):
        FakerRetort(collection_size=(2, 2)).fake(tp)


def test_list_contexts():
    @dataclass
    class Address:
        locale: str

    @dataclass
    class Person:
        name: str
        nested: Address
        locale: str

    @fake_provider(P.locale)
    def locale(ctx):
        return ctx.locale

    r = FakerRetort(
        seed=3,
        collection_size=(24, 24),
        locale={"en_US": 1, "ru_RU": 1},
        recipe=[locale],
    )
    people = r.fake(list[Person], seed=2)
    assert people == r.fake(list[Person], seed=2)
    assert {person.locale for person in people} == {"en_US", "ru_RU"}
    assert all(person.name.isascii() == (person.locale == "en_US") for person in people)
    assert all(person.locale == person.nested.locale for person in people)
    assert len({person.name for person in people}) > 2


@pytest.mark.parametrize(
    "kwargs",
    [
        {"collection_size": (-1, 2)},
        {"collection_size": (2, 1)},
        {"collection_size": (1.0, 2)},
        {"max_depth": -1},
        {"none_probability": 2},
        {"recursion_probability": -1},
    ],
)
def test_invalid_options(kwargs):
    with pytest.raises(ValueError):
        FakerRetort(**kwargs)


@pytest.mark.parametrize("weights", [{}, {int: -1}, {int: 0}, {int: float("nan")}, {int: float("inf")}, {bool: 1}])
def test_invalid_weights(weights):
    with pytest.raises(ValueError):
        FakerRetort(recipe=[weighted_choice(int | str, weights)]).fake(int | str)


def test_literal_with_none():
    assert FakerRetort().fake(Literal[None]) is None
    r = FakerRetort(recipe=[weighted_choice(Literal[1, None], {1: 1})])
    assert r.fake(Literal[1, None]) == 1


def test_merged_literals():
    tp = Literal["a"] | Literal["b"]
    assert FakerRetort().fake(tp) in ("a", "b")
    assert FakerRetort(recipe=[weighted_choice(tp, {"b": 1})]).fake(tp) == "b"


def test_optional_nullable_literal():
    tp = Literal[1, 2, None] | None
    assert FakerRetort(none_probability=0).fake(tp) in (1, 2)
    assert FakerRetort(none_probability=1).fake(tp) is None
    assert FakerRetort().fake(Literal[None] | None) is None


def test_frozenset_keys():
    tp = dict[frozenset[int], int]
    r = FakerRetort(collection_size=(2, 2))
    data = r.fake_data(tp, seed=4)
    assert len(data) == 2
    assert r.load(data, tp) == r.fake(tp, seed=4)
    assert all(isinstance(key, frozenset) and len(key) == 2 for key in r.load(data, tp))


def test_unhashable_key():
    with pytest.raises(GenerationError, match="hashable"):
        FakerRetort().fake_data(dict[A, str])


@dataclass
class Tree:
    value: int
    left: "Tree | None"
    right: "Tree | None"


def test_deferred_resolution():
    paths = []

    @for_predicate(P[Tree].value)
    class Record(BaseFakerProvider):
        @method_handler
        def generate(self, mediator, request: FakerRequest):
            paths.append(request.loc_stack)
            return lambda ctx: 1

    r = FakerRetort(max_depth=20, recursion_probability=0, recipe=[Record()])
    assert r.fake(Tree) == Tree(1, None, None)
    assert len(paths) == 1
    r = FakerRetort(max_depth=1, recursion_probability=1, recipe=[Record()])
    assert r.fake(Tree) == r.fake(Tree)
    assert len(paths) == 4


def test_weighted_optional():
    r = FakerRetort(none_probability=0, recipe=[weighted_choice(str | None, {None: 1})])
    assert r.fake(str | None) is None
    r = FakerRetort(none_probability=1, recipe=[weighted_choice(str | None, {str: 1})])
    assert isinstance(r.fake(str | None), str)


def test_optional_collection_size():
    @dataclass
    class Item:
        tags: list[int] | None

    r = FakerRetort(
        none_probability=0,
        collection_size=(0, 0),
        recipe=[collection_size(P.tags, min=2, max=2)],
    )
    assert len(r.fake(Item).tags) == 2
    branch = r.extend(recipe=[collection_size(P.tags[list], min=1, max=1)])
    assert len(branch.fake(Item).tags) == 1


@dataclass
class Nested:
    children: "list[Nested] | None"


def test_weighted_collection_recursion():
    r = FakerRetort(
        recursion_probability=0,
        collection_size=(1, 1),
        recipe=[weighted_choice(P.children, {list[Nested]: 1})],
    )
    assert r.fake_data(Nested) == {"children": []}


@dataclass
class Variant:
    child: "Variant | int | str"


def test_weighted_recursive_fallback():
    r = FakerRetort(max_depth=0, recipe=[weighted_choice(P.child, {Variant: 1, int: 1})])
    assert isinstance(r.fake_data(Variant, seed=8)["child"], int)
    assert all(isinstance(r.fake(Variant, seed=seed).child, int) for seed in range(20))


@dataclass
class Option:
    child: "Option | int | None"


@pytest.mark.parametrize("weighted", [False, True])
def test_recursive_fallback_none_probability(weighted):
    recipe = [weighted_choice(P.child, {Option: 1})] if weighted else []
    never = FakerRetort(max_depth=0, none_probability=0, recipe=recipe)
    always = FakerRetort(max_depth=0, none_probability=1, recipe=recipe)
    for seed in range(10):
        assert isinstance(never.fake(Option, seed=seed).child, int)
        assert always.fake(Option, seed=seed).child is None
