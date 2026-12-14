# Adaptix Faker

По аннотациям типов `FakerRetort` создаёт объекты для тестов и входные данные
для загрузчика Adaptix. Например, можно сгенерировать пользователя вместе
с городом, зафиксировать его идентификатор и отдельно проверить загрузку
из словаря.

## Установка

Из корня репозитория в окружении Python 3.10+ выполните

```sh
python -m pip install ./faker
```

Пакет использует внутренние интерфейсы Adaptix, поэтому версия закреплена
на `adaptix==3.0.0b12`. Данные встроены в пакет. Python Faker и доступ
к внешним сервисам для генерации не нужны.

## Первый тест

```python
from dataclasses import dataclass

from adaptix import P
from adaptix_faker import FakerRetort, GenerationContext, fake_provider


@dataclass
class City:
    index: int


@dataclass
class User:
    id: int
    name: str
    email: str
    city: City


@fake_provider(P[City].index)
def generate_index(ctx: GenerationContext) -> int:
    return ctx.random.randint(100000, 999999)


faker = FakerRetort(seed=42, locale="ru_RU", recipe=[generate_index])
user = faker.fake(User, overrides={P[User].id: 42})
assert user.id == 42
assert 100000 <= user.city.index <= 999999

data = faker.fake_data(User, seed=7)
assert faker.load(data, User) == faker.fake(User, seed=7)
generate_user = faker.get_faker(User)
another_user = generate_user()
users = faker.fake(list[User])

age = faker.integer.configure(min=18, max=65)
ages = age.batch(10)
assert all(18 <= value <= 65 for value in ages)
city = faker.city()
first_distinct_city = faker.city.unique()
```

`fake_data(T)` возвращает вход загрузчика. Для модели это обычно словарь.
Правила `name_mapping` из Adaptix меняют ключи, вложенность и формат,
включая представление модели списком. Для простого типа результатом может
быть одно значение. По умолчанию даты и время записываются строками ISO,
UUID и Decimal передаются строками, байты кодируются в Base64.

`fake(T)` загружает эти данные в объект типа `T`. Для серии вызовов удобно
сохранить `get_faker(T)`. Экземпляр кеширует функции генерации, каждый
вызов создаёт новые данные.

`seed` в конструкторе задаёт начальное состояние. Разовый `seed` в `fake`
или `fake_data` действует и на вложенные поля, сохраняя основную
последовательность. Для повторения теста нужны те же версии, настройки,
порядок вызовов и правила. У конструкторов и фабрик значений по умолчанию
могут быть собственные источники случайности.

## Поля и правила

Сначала применяется первое подходящее значение из `overrides`, затем
провайдеры в порядке `recipe`. Далее учитываются точное имя поля и тип,
суффиксы `_email`, `_first_name`, `_last_name` у строк и, наконец, сам тип.
Поэтому `name: bool` получает логическое значение, а `city: City` остаётся
вложенной моделью.

Предикаты используют имена полей до переименования. Значения `overrides`
задавайте в формате входа загрузчика. Правило `P[User].city.index` действует,
только если генератор дошёл до индекса. Если родитель может отсутствовать,
передайте всю ветвь через `overrides={P[User].city: {"index": 123456}}`.
Поля, исключённые из входа через `skip` или `only`, остаются исключёнными.

В примере выше декоратор `@fake_provider` превращает функцию в провайдер
входных данных. Для готового генератора используйте `fake`, для правила
с параметрами можно написать класс. Следующий пример продолжает первый.

```python
from adaptix_faker import BaseFakerProvider, FakerRequest, fake, for_predicate, method_handler


@for_predicate(P[City].index)
class IndexProvider(BaseFakerProvider):
    def __init__(self, prefix: int):
        self.prefix = prefix

    @method_handler
    def provide(self, mediator, request: FakerRequest):
        def generate(ctx: GenerationContext) -> int:
            return self.prefix * 1000 + ctx.random.randrange(1000)

        return generate


local = FakerRetort(
    seed=42,
    recipe=[IndexProvider(125), fake(P[User].id, faker.integer.configure(min=1, max=99))],
)
result = local.fake(User)
assert 125000 <= result.city.index <= 125999
assert 1 <= result.id <= 99
```

Обработчик `FakerRequest` возвращает функцию, которая при каждом вызове
создаёт входное значение. Для своего загрузчика предусмотрите подходящий
формат в этой функции. Используйте `ctx.random` и `ctx.locale`. Вызов
`ctx.get_or_create(key, factory)` сохраняет результат `factory(ctx)` для
текущей модели. Привязка через `fake` берёт контекст принимающего
`FakerRetort` и преобразует значение Python в данные через дампер Adaptix.

## Настройки FakerRetort

| Параметр | По умолчанию | Как изменить для отдельного пути в recipe |
| --- | --- | --- |
| `fill_defaults` | `True`, заполнять и необязательные поля | `fill_defaults(User, False)` |
| `collection_size` | `(1, 5)`, обе границы включены | `collection_size(P.items, min=2, max=4)` |
| `none_probability` | `0.2` для обычного `T \| None` | `none_probability(P.note, 0)` |
| `max_depth`, `recursion_probability` | `5` повторений типа на пути, вероятность продолжения `0.3` | `recursion(P.children, max_depth=2, probability=1)` |

Функции из последнего столбца импортируются из `adaptix_faker`.
При `fill_defaults=False` загрузчик и конструктор сами подставляют
значения по умолчанию. Явное переопределение поля сохраняет приоритет.

Для `Union`, `Literal` и `Enum` доступен `weighted_choice`. Например,
`weighted_choice(P.code, {int: 3, str: 1})` выбирает генератор целого
числа в среднем в трёх случаях из четырёх для поля `code: int | str`.
Ключи весов для `Literal` — сами значения, для `Enum` — члены перечисления.
Неуказанные варианты получают нулевой вес. Веса должны быть конечными
и неотрицательными, хотя бы один положительным. Если две ветви принимают
одинаковые данные, итоговый тип определяет порядок загрузчиков Adaptix.

## Локали и отдельные значения

По умолчанию используется `locale="en_US"`. Также доступны `"ru_RU"` и
смесь с весами, например `locale={"ru_RU": 3, "en_US": 1}`. Каждая запись
верхнего списка получает свою локаль, вложенные модели наследуют её.
В пределах одной модели имя, фамилия, логин и почта относятся к одному
человеку. Город, страна, улица, индекс и адрес берутся из одной записи
о месте. Вложенная модель и отдельный вызов генератора получают собственные
записи. Замена поля через `overrides` не пересчитывает остальные поля.

Именованные генераторы возвращают значения Python.

- Числа и другие простые значения — `integer`, `float`, `decimal`, `boolean`, `bytes`, `uuid`.
- Даты и время — `date`, `time`, `datetime`, `timedelta`, `date_of_birth`.
- Люди и адреса — `first_name`, `last_name`, `name`, `full_name`, `phone_number`, `city`, `country`, `street`, `postcode`, `address`.
- Сеть и текст — `username`, `email`, `domain`, `url`, `ipv4`, `word`, `sentence`, `text`.

Параметры можно передать на один вызов, например `faker.integer(min=1, max=10)`.
Метод `configure` создаёт отдельный генератор с копией состояния, `batch(n)`
возвращает список из `n` значений. Метод `unique()` помнит только результаты
вызовов `unique()` у этого генератора. Каталоги небольшие, поэтому запас
уникальных городов или имён быстро заканчивается.

## Границы поддержки

- Поддерживаются dataclass, TypedDict, NamedTuple, классы с аннотированным
  конструктором и обобщённые модели с указанными параметрами типа.
  Для attrs, Pydantic 2, msgspec и SQLAlchemy 2 установите соответствующую
  библиотеку. Объекты SQLAlchemy создаются в памяти без обращения к базе.
- Для `Any` генерируется строка, для `Annotated` используется базовый тип.
  Для ограничений Pydantic и пользовательских валидаторов задавайте
  правила явно.
- Для коллекций указывайте типы элементов. Поддерживаются `list`, `tuple`,
  `dict`, `set`, `frozenset`. Уникальность ключей и элементов множества
  проверяется до загрузки. Загрузчик может объединить разные значения.
  После 1000 неудачных попыток получить очередное уникальное значение
  возникает `GenerationError`. Такой же предел действует для `unique()`.
- Для рекурсивных моделей в Python 3.10 заключайте в кавычки всю аннотацию,
  например `children: "list[Node]"`. Для рекурсивного поля `Node | None`
  продолжение определяет `recursion_probability`. Явные веса важнее
  вероятностей. На пределе глубины генератор завершает ветвь через `None`,
  пустую коллекцию, другой вариант или пропуск необязательного поля.
  Если это невозможно, возникает `GenerationError` с типом и путём.
- Примеры проверены на Python 3.10 и 3.11. На Python 3.15 RC в исходной
  версии Adaptix 3.0.0b12 при построении загрузчиков моделей встречается
  ошибка `Key sentinel is duplicated`.

## Запуск тестов

Чтобы проверить все интеграции, из корня репозитория выполните

```sh
python -m pip install './faker[test]'
python -m pytest faker/tests -q
```
