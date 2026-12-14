from collections.abc import Callable
from copy import copy
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from math import isfinite
from random import Random
from typing import Any, Generic, TypeVar
from uuid import UUID

from ._context import GenerationContext, GenerationError
from ._locales import LOCALES, LocaleSelector, Person, Place

T = TypeVar("T")
_UNIQUE_ATTEMPTS = 1000
_DOMAINS = ("example.com", "example.net", "example.org")


class Generator(Generic[T]):
    def __init__(
        self,
        function: Callable[..., T],
        random: Random,
        select_locale: LocaleSelector,
        options: dict[str, Any] | None = None,
    ) -> None:
        self._function = function
        self._random = random
        self._select_locale = select_locale
        self._options = {} if options is None else dict(options)
        self._seen: set[T] = set()

    def _generate(self, ctx: GenerationContext, **kwargs: Any) -> T:
        return self._function(ctx, **(self._options | kwargs))

    def __call__(self, **kwargs: Any) -> T:
        return self._generate(GenerationContext(self._random, self._select_locale(self._random)), **kwargs)

    def configure(self, **kwargs: Any) -> "Generator[T]":
        return Generator(self._function, copy(self._random), self._select_locale, self._options | kwargs)

    def batch(self, n: int) -> list[T]:
        if n < 0:
            raise ValueError("Batch size must be nonnegative.")
        return [self() for _ in range(n)]

    def unique(self) -> T:
        for _ in range(_UNIQUE_ATTEMPTS):
            value = self()
            if value not in self._seen:
                self._seen.add(value)
                return value
        raise GenerationError(f"Could not generate a unique value after {_UNIQUE_ATTEMPTS} attempts.")


def generate_integer(ctx: GenerationContext, *, min: int = 0, max: int = 9999) -> int:
    return ctx.random.randint(min, max)


def generate_float(ctx: GenerationContext, *, min: float = 0, max: float = 1000) -> float:
    if not isfinite(min) or not isfinite(max) or min > max:
        raise ValueError("Expected finite bounds with min less than or equal to max.")
    if min <= 0 <= max:
        fraction = ctx.random.random()
        return (1 - fraction) * min + fraction * max
    return ctx.random.uniform(min, max)


def generate_boolean(ctx: GenerationContext, *, probability: float = 0.5) -> bool:
    if not 0 <= probability <= 1:
        raise ValueError("Probability must be between 0 and 1.")
    return ctx.random.random() < probability


def generate_bytes(ctx: GenerationContext, *, length: int = 8) -> bytes:
    return ctx.random.randbytes(length)


def generate_decimal(ctx: GenerationContext) -> Decimal:
    whole, cents = divmod(ctx.random.randint(0, 100000), 100)
    return Decimal(f"{whole}.{cents:02d}")


def generate_uuid(ctx: GenerationContext) -> UUID:
    return UUID(int=ctx.random.getrandbits(128), version=4)


def generate_date(
    ctx: GenerationContext,
    *,
    start: date = date(2000, 1, 1),
    end: date = date(2030, 12, 31),
) -> date:
    return date.fromordinal(ctx.random.randint(start.toordinal(), end.toordinal()))


def generate_time(ctx: GenerationContext) -> time:
    hour, seconds = divmod(ctx.random.randrange(86400), 3600)
    minute, second = divmod(seconds, 60)
    return time(hour, minute, second)


def generate_datetime(ctx: GenerationContext) -> datetime:
    return datetime.combine(generate_date(ctx), generate_time(ctx))


def generate_timedelta(ctx: GenerationContext) -> timedelta:
    return timedelta(seconds=ctx.random.randrange(30 * 86400))


def generate_date_of_birth(ctx: GenerationContext) -> date:
    return generate_date(ctx, start=date(1940, 1, 1), end=date(2005, 12, 31))


def _person(ctx: GenerationContext) -> Person:
    return ctx.get_or_create(Person, lambda context: context.random.choice(LOCALES[context.locale].people))


def generate_first_name(ctx: GenerationContext) -> str:
    return _person(ctx).first_name


def generate_last_name(ctx: GenerationContext) -> str:
    return _person(ctx).last_name


def generate_name(ctx: GenerationContext) -> str:
    person = _person(ctx)
    return f"{person.first_name} {person.last_name}"


def generate_username(ctx: GenerationContext) -> str:
    return _person(ctx).username


def generate_email(ctx: GenerationContext) -> str:
    return f"{generate_username(ctx)}@{generate_domain(ctx)}"


def generate_phone_number(ctx: GenerationContext) -> str:
    if ctx.locale == "en_US":
        area = ctx.random.choice(("202", "312", "415"))
        return f"+1 {area}-555-01{ctx.random.randrange(100):02}"
    return f"+7 (000) {ctx.random.randrange(1000):03}-{ctx.random.randrange(100):02}-{ctx.random.randrange(100):02}"


def _place(ctx: GenerationContext) -> Place:
    return ctx.get_or_create(Place, lambda context: context.random.choice(LOCALES[context.locale].places))


def generate_city(ctx: GenerationContext) -> str:
    return _place(ctx).city


def generate_country(ctx: GenerationContext) -> str:
    return LOCALES[ctx.locale].country


def generate_street(ctx: GenerationContext) -> str:
    return _place(ctx).street


def generate_postcode(ctx: GenerationContext) -> str:
    return _place(ctx).postcode


def generate_address(ctx: GenerationContext) -> str:
    return ctx.get_or_create(_format_address, _format_address)


def _format_address(ctx: GenerationContext) -> str:
    place = _place(ctx)
    return LOCALES[ctx.locale].address_format.format(
        house_number=ctx.random.randint(1, 150),
        street=place.street,
        city=place.city,
        postcode=place.postcode,
        country=generate_country(ctx),
    )


def generate_domain(ctx: GenerationContext) -> str:
    return ctx.random.choice(_DOMAINS)


def generate_url(ctx: GenerationContext) -> str:
    return f"https://{generate_domain(ctx)}/items/{ctx.random.randrange(10000)}"


def generate_ipv4(ctx: GenerationContext) -> str:
    network = ctx.random.choice(("192.0.2", "198.51.100", "203.0.113"))
    return f"{network}.{ctx.random.randint(1, 254)}"


def generate_word(ctx: GenerationContext) -> str:
    return ctx.random.choice(LOCALES[ctx.locale].words)


def generate_sentence(ctx: GenerationContext) -> str:
    return " ".join(generate_word(ctx) for _ in range(ctx.random.randint(4, 9))).capitalize() + "."


def generate_text(ctx: GenerationContext) -> str:
    return " ".join(generate_sentence(ctx) for _ in range(ctx.random.randint(3, 5)))


GENERATORS: dict[str, Callable[..., Any]] = {
    "integer": generate_integer,
    "float": generate_float,
    "boolean": generate_boolean,
    "bytes": generate_bytes,
    "decimal": generate_decimal,
    "uuid": generate_uuid,
    "date": generate_date,
    "datetime": generate_datetime,
    "time": generate_time,
    "timedelta": generate_timedelta,
    "date_of_birth": generate_date_of_birth,
    "first_name": generate_first_name,
    "last_name": generate_last_name,
    "name": generate_name,
    "full_name": generate_name,
    "username": generate_username,
    "email": generate_email,
    "phone_number": generate_phone_number,
    "city": generate_city,
    "country": generate_country,
    "street": generate_street,
    "postcode": generate_postcode,
    "address": generate_address,
    "domain": generate_domain,
    "url": generate_url,
    "ipv4": generate_ipv4,
    "word": generate_word,
    "sentence": generate_sentence,
    "text": generate_text,
}
