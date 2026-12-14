import re
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from ipaddress import IPv4Address
from random import Random
from uuid import UUID

import pytest
from adaptix import Retort

from adaptix_faker import FakerRetort, GenerationContext, GenerationError
from adaptix_faker._generators import GENERATORS

faker = FakerRetort(seed=42)


def test_configure_and_unique():
    one = faker.integer.configure(min=1, max=1)
    assert one.batch(2) == [1, 1]
    assert one.unique() == 1
    with pytest.raises(GenerationError):
        one.unique()
    assert faker.integer(min=2, max=2) == 2


def test_configured_stream_and_settings_are_isolated():
    first, second = FakerRetort(seed=42), FakerRetort(seed=42)
    parent = first.integer.configure(min=10, max=10)
    child = parent.configure(max=20)

    assert all(10 <= value <= 20 for value in child.batch(10))
    assert parent.batch(3) == [10, 10, 10]
    assert parent(max=11) in (10, 11)
    assert parent() == 10
    assert parent.unique() == parent.configure().unique() == 10
    assert first.integer.batch(10) == second.integer.batch(10)


def test_equal_seeds_produce_equal_sequences():
    first = FakerRetort(seed=42, locale={"en_US": 2, "ru_RU": 1})
    second = FakerRetort(seed=42, locale={"en_US": 2, "ru_RU": 1})

    for name in GENERATORS:
        assert getattr(first, name).batch(5) == getattr(second, name).batch(5)


def test_empty_batch_preserves_stream():
    first, second = FakerRetort(seed=42), FakerRetort(seed=42)
    assert first.city.batch(0) == []
    with pytest.raises(ValueError):
        first.city.batch(-1)
    assert first.city.batch(10) == second.city.batch(10)


def test_retort_clone_preserves_independent_streams():
    original = FakerRetort(seed=42)
    clone = original.extend(recipe=())
    assert clone.integer.batch(5) == original.integer.batch(5)


def test_configured_generator_uses_receiving_context():
    configured = FakerRetort(seed=42, locale="en_US").first_name.configure()
    value = configured._generate(GenerationContext(Random(42), "ru_RU"))
    assert re.fullmatch(r"[А-Яа-яЁё]+", value)


@pytest.mark.parametrize(
    "locale",
    [
        "invalid",
        {},
        {"invalid": 1},
        {"en_US": -1},
        {"en_US": float("inf")},
        {"en_US": float("nan")},
        {"en_US": "invalid"},
        {"en_US": 0, "ru_RU": 0},
    ],
)
def test_invalid_locale_or_weights(locale):
    with pytest.raises(ValueError):
        FakerRetort(locale=locale)


def test_large_finite_locale_weights():
    retort = FakerRetort(seed=42, locale={"en_US": 1.7e308, "ru_RU": 1.7e308})
    assert set(retort.country.batch(20)) == {"United States", "Россия"}


@pytest.mark.parametrize(
    ("locale", "country", "alphabet", "postcode"),
    [
        ("en_US", "United States", r"[A-Za-z .]+", r"[0-9]{5}"),
        ("ru_RU", "Россия", r"[А-Яа-яЁё .-]+", r"[0-9]{6}"),
        ({"en_US": 0, "ru_RU": 2}, "Россия", r"[А-Яа-яЁё .-]+", r"[0-9]{6}"),
    ],
)
def test_localized_person_and_place(locale, country, alphabet, postcode):
    retort = FakerRetort(seed=42, locale=locale)
    assert retort.country() == country
    for value in (retort.city(), retort.first_name(), retort.last_name(), retort.word()):
        assert re.fullmatch(alphabet, value)
    assert re.fullmatch(postcode, retort.postcode())
    assert country in retort.address()
    assert re.fullmatch(r"[a-z]+\.[a-z]+@example\.(com|net|org)", retort.email())


def test_person_and_place_values_share_context_records():
    context = GenerationContext(Random(42), "ru_RU")
    email = GENERATORS["email"](context)
    address = GENERATORS["address"](context)

    first_name = GENERATORS["first_name"](context)
    last_name = GENERATORS["last_name"](context)
    assert GENERATORS["name"](context) == GENERATORS["full_name"](context) == f"{first_name} {last_name}"
    assert email.split("@")[0] == GENERATORS["username"](context)
    for name in ("city", "country", "street", "postcode"):
        assert GENERATORS[name](context) in address
    assert GENERATORS["address"](context) == address


def test_context_memoizes_each_key_once():
    context = GenerationContext(Random(42), "en_US")
    other = GenerationContext(context.random, context.locale)
    marker = object()

    def factory(received_context):
        assert received_context is context
        return marker

    assert context.get_or_create("key", factory) is marker
    assert context.get_or_create("key", lambda ctx: None) is marker
    assert other.get_or_create("key", lambda ctx: None) is None
    assert other.get_or_create("key", lambda ctx: marker) is None


def test_named_values_have_python_types():
    retort = FakerRetort(seed=42)
    assert isinstance(retort, Retort)
    assert type(retort.integer()) is int
    assert type(retort.float()) is float
    assert type(retort.boolean()) is bool
    assert type(retort.bytes()) is bytes
    assert isinstance(retort.decimal(), Decimal)
    assert retort.uuid().version == 4
    assert isinstance(retort.uuid(), UUID)
    assert type(retort.date()) is date
    assert isinstance(retort.datetime(), datetime)
    assert isinstance(retort.time(), time)
    assert isinstance(retort.timedelta(), timedelta)
    assert retort.date_of_birth() < date(2008, 1, 1)
    assert re.fullmatch(r"example\.(com|net|org)", retort.domain())
    assert retort.url().startswith("https://example.")
    assert IPv4Address(retort.ipv4())
    assert retort.phone_number().startswith("+1 ")
    assert retort.sentence().endswith(".")
    assert retort.text().endswith(".")
