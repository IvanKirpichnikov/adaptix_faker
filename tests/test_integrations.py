import re
from dataclasses import dataclass
from pathlib import Path
from typing import Generic, NamedTuple, TypedDict, TypeVar

import pytest

from adaptix_faker import FakerRetort


@dataclass
class Record:
    id: int


class Row(NamedTuple):
    id: int


class MappingRecord(TypedDict):
    id: int


class Item:
    def __init__(self, id: int):
        self.id = id


T = TypeVar("T")


@dataclass
class Box(Generic[T]):
    id: T


def check_model(model):
    r = FakerRetort(seed=42)
    assert isinstance(r.fake_data(model), dict)
    assert isinstance(r.fake(model).id, int)


@pytest.mark.parametrize("model", [Record, Row, Item, Box[int]])
def test_integration(model):
    check_model(model)


def test_typed_dict():
    r = FakerRetort(seed=42)
    assert isinstance(r.fake_data(MappingRecord), dict)
    assert isinstance(r.fake(MappingRecord)["id"], int)


def test_attrs():
    attrs = pytest.importorskip("attrs", minversion="21.3")

    @attrs.define
    class Contact:
        id: int

    check_model(Contact)


def test_pydantic():
    pydantic = pytest.importorskip("pydantic", minversion="2.1")

    class Contact(pydantic.BaseModel):
        id: int

    check_model(Contact)


def test_msgspec():
    msgspec = pytest.importorskip("msgspec", minversion="0.14")

    class Contact(msgspec.Struct):
        id: int

    check_model(Contact)


def test_sqlalchemy():
    pytest.importorskip("sqlalchemy", minversion="2")
    from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

    class Base(DeclarativeBase):
        pass

    class Contact(Base):
        __tablename__ = "contact"
        id: Mapped[int] = mapped_column(primary_key=True)

    check_model(Contact)


def test_place_is_chosen_on_first_location_field():
    @dataclass
    class CountryFirst:
        country: str
        id: int
        city: str
        address: str

    @dataclass
    class CityFirst:
        city: str
        id: int
        country: str
        address: str

    r = FakerRetort(locale={"ru_RU": 1, "en_US": 1})
    data = r.fake_data(CountryFirst, seed=7)
    assert data == r.fake_data(CityFirst, seed=7)
    assert data["country"] in data["address"]
    assert data["city"] in data["address"]


def test_readme_examples():
    readme = Path(__file__).parents[1] / "README.md"
    examples = re.findall(r"```python\n(.*?)\n```", readme.read_text(encoding="utf-8"), flags=re.DOTALL)
    assert examples
    exec(compile("\n".join(examples), str(readme), "exec"), {})
