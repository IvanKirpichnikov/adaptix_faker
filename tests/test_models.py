from dataclasses import InitVar, dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any, Final
from uuid import UUID

import pytest
from adaptix import NameStyle, P, ProviderNotFoundError, datetime_by_timestamp, loader, name_mapping

from adaptix_faker import (
    BaseFakerProvider,
    FakerRequest,
    FakerRetort,
    GenerationContext,
    fake,
    fake_provider,
    fill_defaults,
    for_predicate,
    method_handler,
)


@dataclass
class City:
    index: int


@dataclass
class User:
    id: int
    name: str
    city: City


@fake_provider(P[City].index)
def generate_index(ctx: GenerationContext) -> int:
    return ctx.random.randint(100000, 999999)


faker = FakerRetort(recipe=[generate_index, name_mapping(User, map={"city": "address"})])


def test_mapped_override():
    data = faker.fake_data(User, overrides={P[User].city.index: 7}, seed=1)
    assert data["address"]["index"] == 7
    assert faker.fake(User, seed=1).city.index != 7


def test_override_without_generator():
    @dataclass
    class File:
        path: Path

    f = FakerRetort()
    assert f.fake(File, overrides={P.path: "/tmp"}) == File(Path("/tmp"))
    assert f.fake_data(File, overrides={P[File].path: "/other"}) == {"path": "/other"}
    with pytest.raises(ProviderNotFoundError, match="field 'path'.*Path"):
        f.fake(File)
    with pytest.raises(ProviderNotFoundError, match="field 'path'.*Path"):
        f.fake_data(File, overrides={P.name: "ignored"})


def test_isolated_seed():
    a, b = FakerRetort(seed=42), FakerRetort(seed=42)
    assert a.fake(User, seed=1) == a.fake(User, seed=1)
    assert a.fake(User) == b.fake(User)


def test_recipe_order_and_loader():
    @for_predicate(P[User].name)
    class NameProvider(BaseFakerProvider):
        @method_handler
        def generate(self, mediator, request: FakerRequest):
            return lambda ctx: "first"

    @fake_provider(P.name)
    def second(ctx):
        return "second"

    a = FakerRetort(recipe=[NameProvider(), second, loader(P.name, str.upper)])
    assert a.fake_data(User)["name"] == "first"
    assert a.fake(User).name == "FIRST"
    assert a.extend(recipe=[second]).fake(User).name == "SECOND"
    assert a.fake(User, overrides={P.name: "third", P[str]: "fourth"}).name == "THIRD"
    assert a.fake(User).name == "FIRST"


def test_binding_and_coherence():
    @dataclass
    class Person:
        contact_email: str
        username: str
        name: str
        first_name: str
        last_name: str
        file_name: str
        alias: str
        author_first_name: str
        author_last_name: str
        birthday: date

    donor = FakerRetort(seed=14)
    receiver = FakerRetort(locale="ru_RU", recipe=[fake(P.alias, donor.name), fake(P.birthday, donor.date)])
    person = receiver.fake(Person, seed=1)
    assert person.contact_email.startswith(person.username + "@")
    assert person.alias == person.name == f"{person.first_name} {person.last_name}"
    assert not person.name.isascii()
    assert (person.author_first_name, person.author_last_name) == (person.first_name, person.last_name)
    assert " " not in person.file_name
    assert person == receiver.load(receiver.fake_data(Person, seed=1), Person)
    assert donor.name() == FakerRetort(seed=14).name()


def test_input_layout():
    @dataclass
    class Details:
        name: bool
        tax_code: int
        city: City

    f = FakerRetort(
        recipe=[
            name_mapping(Details, name_style=NameStyle.CAMEL, map={"city": ("addresses", 1)}),
            name_mapping(City, as_list=True),
        ]
    )
    raw = f.fake_data(Details, seed=12)
    model = f.fake(Details, seed=12)
    assert isinstance(model.name, bool)
    assert raw == {"name": model.name, "taxCode": model.tax_code, "addresses": [None, [model.city.index]]}
    assert model == f.load(raw, Details)


def test_defaults_and_exclusions():
    @dataclass
    class Profile:
        city: City = field(default_factory=lambda: City(-1))
        hidden: int = -1

    f = FakerRetort(fill_defaults=False, recipe=[name_mapping(Profile, skip="hidden")])
    overrides = {P[Profile].city.index: 1, P.hidden: 2}
    assert f.fake_data(Profile, overrides=overrides) == {}
    assert f.fake(Profile).city is not f.fake(Profile).city
    assert f.fake(Profile, overrides={P.city: {"index": 3}}) == Profile(City(3))
    g = f.extend(recipe=[fill_defaults(Profile, True)])
    assert g.fake_data(Profile, overrides=overrides) == {"city": {"index": 1}}
    assert FakerRetort(recipe=[name_mapping(Profile, only="city")]).fake(Profile).hidden == -1


@pytest.mark.parametrize(
    "tp", [int, str, float, bool, bytes, Decimal, UUID, date, datetime, time, timedelta, type(None)]
)
def test_scalars(tp):
    data = faker.fake_data(tp, seed=4)
    assert type(faker.fake(tp, seed=4)) is tp
    assert faker.load(data, tp) == faker.fake(tp, seed=4)
    if tp in (date, datetime, time, bytes, UUID, Decimal):
        assert isinstance(data, str)


def test_any_and_annotated():
    assert isinstance(faker.fake(Any), str)
    assert faker.fake(Annotated[int, "id"], seed=1) == faker.fake(int, seed=1)


@pytest.mark.parametrize("tagged", [Final[int], InitVar[int]])
def test_tagged_field(tagged):
    @dataclass
    class Item:
        value: tagged

    data = faker.fake_data(Item, seed=1)
    assert data == {"value": faker.fake(int, seed=1)}
    assert faker.fake(Item, seed=1) == Item(**data)


def test_cache():
    f = FakerRetort(seed=9)
    generate = f.get_faker(User)
    before = len(f._call_cache)
    results = [generate() for _ in range(1000)]
    assert len({user.id for user in results}) > 1
    assert len({id(user.city) for user in results}) == 1000
    assert len(f._call_cache) == before
    assert f.get_faker(User) is generate


def test_model_context_scope():
    @dataclass
    class Pair:
        left: City
        right: City

    contexts = []

    @fake_provider(P.index)
    def mark(ctx):
        contexts.append(ctx)
        return ctx.get_or_create("index", lambda _: len(contexts))

    f = FakerRetort(locale={"ru_RU": 1, "en_US": 1}, recipe=[mark])
    assert f.fake(Pair, seed=10) == Pair(City(1), City(2))
    assert contexts[0].random is contexts[1].random
    assert contexts[0].locale == contexts[1].locale


def test_invalid_layout():
    f = FakerRetort(recipe=[name_mapping(User, skip="city")])
    with pytest.raises(ProviderNotFoundError, match="Required fields .*city.* skipped"):
        f.fake_data(User)


def test_raw_provider_and_configured_binding():
    @fake_provider(date)
    def raw_date(ctx):
        return "2022-01-02"

    integer = FakerRetort().integer.configure(min=8, max=8)
    f = FakerRetort(recipe=[raw_date, fake(P.index, integer)])
    assert f.fake(date) == date(2022, 1, 2)
    assert f.fake_data(City) == {"index": 8}


def test_scoped_dumper():
    @dataclass
    class Event:
        created_at: datetime
        updated_at: datetime
        scheduled: datetime

    f = FakerRetort(
        recipe=[
            datetime_by_timestamp(P.created_at | P.updated_at),
            fake(P.updated_at, faker.datetime),
        ]
    )
    raw = f.fake_data(Event, seed=9)
    assert isinstance(raw["created_at"], (float, int))
    assert isinstance(raw["updated_at"], (float, int))
    assert isinstance(raw["scheduled"], str)
    assert f.load(raw, Event) == f.fake(Event, seed=9)
