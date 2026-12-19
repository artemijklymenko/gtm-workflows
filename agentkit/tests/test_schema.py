import pytest

from agentkit.schema import SchemaError, is_valid, validate


def check_valid_object_has_no_errors():
    s = {"type": "object", "required": ["a"], "properties": {"a": {"type": "string"}}}
    assert validate({"a": "x"}, s) == []


def check_missing_required_field_named():
    s = {"type": "object", "required": ["a"]}
    assert "missing required field 'a'" in validate({}, s)[0]


def check_wrong_type_reports_path():
    s = {"type": "object", "properties": {"a": {"type": "array", "items": {"type": "integer"}}}}
    errs = validate({"a": [1, "x"]}, s)
    assert errs == ["$.a[1]: expected integer, got string"]


def test_boolean_is_not_a_number_or_integer():
    assert validate(True, {"type": "number"})
    assert validate(False, {"type": "integer"})
    assert validate(1, {"type": "boolean"})


def check_integer_accepts_whole_float_and_rejects_fraction():
    assert is_valid(3.0, {"type": "integer"})
    assert not is_valid(3.5, {"type": "integer"})


def check_nan_and_infinity_are_not_numbers():
    assert not is_valid(float("nan"), {"type": "number"})
    assert not is_valid(float("inf"), {"type": "number"})


def check_enum():
    assert is_valid("a", {"enum": ["a", "b"]})
    assert "not one of" in validate("c", {"type": "string", "enum": ["a", "b"]})[0]


def test_nullable_accepts_null_and_value():
    s = {"type": "string", "nullable": True}
    assert is_valid(None, s) and is_valid("x", s)
    assert not is_valid(None, {"type": "string"})
    assert not is_valid(5, s)


def check_type_list_with_null():
    assert is_valid(None, {"type": ["string", "null"]})


def check_nullable_enum_accepts_null():
    assert is_valid(None, {"type": "string", "enum": ["a"], "nullable": True})


def check_additional_properties_false():
    s = {"type": "object", "properties": {"a": {"type": "string"}}, "additionalProperties": False}
    assert "unexpected field 'b'" in validate({"a": "x", "b": 1}, s)[0]
    assert is_valid({"a": "x", "b": 1}, {"type": "object", "properties": {"a": {"type": "string"}}})


def check_string_and_number_bounds():
    assert validate("ab", {"type": "string", "minLength": 3})
    assert validate("abcd", {"type": "string", "maxLength": 3})
    assert validate(5, {"type": "number", "minimum": 6})
    assert validate(5, {"type": "number", "maximum": 4})
    assert is_valid(5, {"type": "number", "minimum": 5, "maximum": 5})


def check_array_bounds():
    assert validate([], {"type": "array", "minItems": 1})
    assert validate([1, 2], {"type": "array", "maxItems": 1})


def check_all_errors_reported_not_just_first():
    s = {"type": "object", "required": ["a", "b"], "properties": {"c": {"type": "string"}}}
    assert len(validate({"c": 1}, s)) == 3


def check_empty_schema_accepts_anything():
    assert validate({"x": 1}, {}) == []


def check_unknown_type_is_a_schema_error():
    with pytest.raises(SchemaError):
        validate(1, {"type": "decimal"})


def check_schema_must_be_dict():
    with pytest.raises(SchemaError):
        validate(1, ["type"])


def check_top_level_wrong_type_stops_early():
    assert validate([], {"type": "object", "required": ["a"]}) == ["$: expected object, got array"]


def test_schema_reports_every_error_with_a_path(tmp_path):
    """Schema reports every error with a path."""
    for check in (
            check_valid_object_has_no_errors,
            check_missing_required_field_named,
            check_wrong_type_reports_path,
            check_all_errors_reported_not_just_first,
            check_top_level_wrong_type_stops_early,
            check_empty_schema_accepts_anything,
    ):
        check()


def test_schema_number_rules(tmp_path):
    """Schema number rules."""
    for check in (
            check_integer_accepts_whole_float_and_rejects_fraction,
            check_nan_and_infinity_are_not_numbers,
    ):
        check()


def test_schema_enum_and_null_rules(tmp_path):
    """Schema enum and null rules."""
    for check in (
            check_enum,
            check_type_list_with_null,
            check_nullable_enum_accepts_null,
    ):
        check()


def test_schema_bounds_and_extra_fields(tmp_path):
    """Schema bounds and extra fields."""
    for check in (
            check_additional_properties_false,
            check_string_and_number_bounds,
            check_array_bounds,
    ):
        check()


def test_schema_mistakes_are_programming_errors(tmp_path):
    """Schema mistakes are programming errors."""
    for check in (
            check_unknown_type_is_a_schema_error,
            check_schema_must_be_dict,
    ):
        check()


def test_enum_does_not_let_a_boolean_pass_for_a_number_or_the_other_way_round():
    assert validate(False, {"enum": [0, 1]}) != []
    assert validate(True, {"enum": [0, 1]}) != []
    assert validate(1, {"enum": [True]}) != []
    assert validate(1, {"enum": [0, 1]}) == [] and validate(True, {"enum": [True]}) == []
    assert validate({"flag": 1}, {"type": "object", "properties": {"flag": {"enum": [True, False]}}}) != []
