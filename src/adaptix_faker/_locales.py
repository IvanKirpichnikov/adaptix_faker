import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from fractions import Fraction
from random import Random

Locale = str | Mapping[str, float]
LocaleSelector = Callable[[Random], str]


@dataclass(frozen=True)
class Person:
    first_name: str
    last_name: str
    username: str


@dataclass(frozen=True)
class Place:
    country: str
    city: str
    street: str
    postcode: str


@dataclass(frozen=True)
class LocaleData:
    people: tuple[Person, ...]
    places: tuple[Place, ...]
    words: tuple[str, ...]
    address_format: str


LOCALES = {
    "en_US": LocaleData(
        people=(
            Person("Alice", "Morgan", "alice.morgan"),
            Person("James", "Reed", "james.reed"),
            Person("Emma", "Chen", "emma.chen"),
            Person("Noah", "Brooks", "noah.brooks"),
            Person("Olivia", "Garcia", "olivia.garcia"),
            Person("Ethan", "Patel", "ethan.patel"),
            Person("Maya", "Johnson", "maya.johnson"),
            Person("Lucas", "Rivera", "lucas.rivera"),
        ),
        places=(
            Place("United States", "Boston", "Beacon Street", "02108"),
            Place("United States", "Chicago", "State Street", "60602"),
            Place("United States", "New York", "Broadway", "10007"),
            Place("United States", "Seattle", "Pine Street", "98101"),
            Place("United States", "San Francisco", "Market Street", "94103"),
            Place("United States", "Portland", "Burnside Street", "97209"),
        ),
        words=("garden", "harbor", "morning", "bridge", "forest", "river", "winter", "trail", "market", "meadow"),
        address_format="{house_number} {street}, {city} {postcode}, {country}",
    ),
    "ru_RU": LocaleData(
        people=(
            Person("Анна", "Волкова", "anna.volkova"),
            Person("Михаил", "Соколов", "mikhail.sokolov"),
            Person("Елена", "Морозова", "elena.morozova"),
            Person("Иван", "Орлов", "ivan.orlov"),
            Person("Мария", "Петрова", "maria.petrova"),
            Person("Алексей", "Кузнецов", "aleksei.kuznetsov"),
            Person("Ольга", "Лебедева", "olga.lebedeva"),
            Person("Дмитрий", "Васильев", "dmitrii.vasiliev"),
        ),
        places=(
            Place("Россия", "Москва", "Тверская улица", "125009"),
            Place("Россия", "Санкт-Петербург", "Невский проспект", "191186"),
            Place("Россия", "Казань", "улица Баумана", "420111"),
            Place("Россия", "Владивосток", "Светланская улица", "690091"),
            Place("Россия", "Екатеринбург", "проспект Ленина", "620014"),
            Place("Россия", "Нижний Новгород", "Большая Покровская улица", "603000"),
        ),
        words=("сад", "пристань", "утро", "мост", "лес", "река", "зима", "тропа", "рынок", "луг"),
        address_format="{postcode}, {country}, {city}, {street}, {house_number}",
    ),
}


def _validate_locale(name: str) -> None:
    if name not in LOCALES:
        raise ValueError(f"Unknown locale {name!r}. Expected one of {', '.join(LOCALES)}.")


def _validate_locale_weight(name: str, weight: float) -> None:
    if not isinstance(weight, (int, float)) or weight < 0 or (isinstance(weight, float) and not math.isfinite(weight)):
        raise ValueError(f"Weight for locale {name!r} must be a finite nonnegative number.")


def make_locale_selector(locale: Locale) -> LocaleSelector:
    if isinstance(locale, str):
        _validate_locale(locale)
        return lambda rng: locale

    entries = tuple(locale.items())
    for name, weight in entries:
        _validate_locale(name)
        _validate_locale_weight(name, weight)
    if not any(weight for _, weight in entries):
        raise ValueError("At least one locale must have a positive weight.")

    names, weights = zip(*entries)
    # Scale before summing so large finite weights cannot overflow random.choices.
    largest = Fraction(max(weights))
    scaled = tuple(float(Fraction(weight) / largest) for weight in weights)
    return lambda rng: rng.choices(names, weights=scaled)[0]
