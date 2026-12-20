import json
import subprocess
import sys
import textwrap
from decimal import Decimal
from typing import Annotated, Dict, List, Optional

from pydantic import BeforeValidator, Field

from sartorial.schema import Schema
from sartorial.serialization import Serializable
from sartorial.types import JSONSchemaFormatted


def test_custom_type_schema():
    class CustomTypeA(JSONSchemaFormatted, Serializable):
        __schema_format__ = "custom-a"

        def __init__(self, value) -> None:
            if not isinstance(value, str):
                value = str(value)
            self.value = value

        def __str__(self) -> str:
            return self.value

    class Model(Schema):
        custom: CustomTypeA
        custom_list: List[CustomTypeA]
        custom_dict: Dict[str, CustomTypeA]
        i: int
        f: float
        s: str
        d: Decimal

    schema = Model.to_schema_dict()
    NewModel = Schema.from_schema_dict(schema)
    assert NewModel.__annotations__ == Model.__annotations__
    n = NewModel(
        custom="value",
        i=1,
        f=1.0,
        s="string",
        d=1.005678,
        custom_list=["v1", "v2"],
        custom_dict={"k1": "v1", "k2": "v2"},
    )
    assert isinstance(n.custom, CustomTypeA)
    assert n.custom.value == "value"
    assert isinstance(n.d, Decimal)
    assert n.d == Decimal("1.005678")
    assert isinstance(n.custom_list[0], CustomTypeA)
    assert n.custom_list[0].value == "v1"
    assert isinstance(n.custom_dict["k1"], CustomTypeA)
    assert n.custom_dict["k1"].value == "v1"


def test_aliases():
    class SubModel(Schema):
        snake_case: str = Field(alias="snakeCase")

    class Model(Schema):
        s: str
        sub_model: Optional[SubModel] = Field(default=None, alias="subModel")

    by_name = Model(s="string", sub_model=SubModel(snake_case="value"))
    by_alias = Model.from_dict({"s": "string", "subModel": {"snakeCase": "value"}})
    assert by_name == by_alias
    assert by_name.sub_model.snake_case == "value"
    assert by_name.model_extra == {}

    assert by_name.to_dict() == {"s": "string", "subModel": {"snakeCase": "value"}}
    assert by_name.to_dict(by_alias=False) == {
        "s": "string",
        "sub_model": {"snake_case": "value"},
    }
    assert json.loads(by_name.to_json()) == by_name.to_dict()
    assert json.loads(by_name.to_json(by_alias=False)) == by_name.to_dict(
        by_alias=False
    )
    assert Model.from_json(by_name.to_json()) == by_name
    assert Model.from_json(by_name.to_json(by_alias=False)) == by_name

    by_name.sub_model = None
    assert by_name.to_dict() == {"s": "string", "subModel": None}


def test_exclude_none():
    class SubModel(Schema):
        snake_case: Optional[str] = Field(default=None, alias="snakeCase")

    class Model(Schema):
        s: str
        i: Optional[int] = None
        sub_model: Optional[SubModel] = Field(default=None, alias="subModel")

    m = Model(s="string")
    assert m.to_dict() == {"s": "string", "i": None, "subModel": None}
    assert m.to_dict(exclude_none=True) == {"s": "string"}
    assert json.loads(m.to_json(exclude_none=True)) == {"s": "string"}
    m.sub_model = SubModel()
    assert m.to_dict(exclude_none=True) == {"s": "string", "subModel": {}}


def test_alias_in_json_schema():
    class CustomTypeB(JSONSchemaFormatted, Serializable):
        __schema_format__ = "custom-b"

        def __init__(self, value) -> None:
            self.value = str(value)

        def __str__(self) -> str:
            return self.value

    class Model(Schema):
        custom: CustomTypeB
        custom_value: CustomTypeB = Field(alias="customValue")
        custom_list: List[CustomTypeB] = Field(alias="customList")

    props = {"type": "string", "format": "custom-b"}
    assert Model.to_schema_dict()["properties"] == {
        "custom": props,
        "customValue": props,
        "customList": {"type": "array", "items": props},
    }
    assert Model.model_json_schema(by_alias=False)["properties"] == {
        "custom": props,
        "custom_value": props,
        "custom_list": {"type": "array", "items": props},
    }


def test_inherited_field_keeps_validators():
    def none_as_empty(value):
        return [] if value is None else value

    EmptyIfNone = Annotated[List[int], BeforeValidator(none_as_empty)]

    class Model(Schema):
        i: EmptyIfNone = Field(default_factory=list)

    class SubModel(Model):
        s: Optional[str] = None

    class SubSubModel(SubModel):
        pass

    for cls in (Model, SubModel, SubSubModel):
        assert cls(i=None).i == []
        assert cls(i=[1]).i == [1]


def test_no_warning_for_new_default_in_subclass():
    code = textwrap.dedent(
        """
        from typing import Optional

        from sartorial.schema import Schema

        class Model(Schema):
            s: Optional[str] = None

        class SubModel(Model):
            s: Optional[str] = "string"

        assert Model().s is None
        assert SubModel().s == "string"
        """
    )
    result = subprocess.run(
        [sys.executable, "-W", "error::UserWarning", "-c", code],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
