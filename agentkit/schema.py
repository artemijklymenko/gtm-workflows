"""A small JSON-schema-like validator with no dependency.

Supported keywords: type (object, array, string, number, integer, boolean, null, or a list of those),
nullable, enum, required, properties, additionalProperties (false only), items, minLength, maxLength,
minimum, maximum, minItems, maxItems.

Protects against: model output with a missing field, a wrong type, a value outside the allowed set.
Does not protect against: a well-formed answer that is wrong. Use the evals for that.
"""
import math


class SchemaError(Exception):
    """The schema itself is wrong. A programming error, not a data error."""


TYPES = ("object", "array", "string", "number", "integer", "boolean", "null")


def _is_type(value, name):
    if name == "object":
        return isinstance(value, dict)
    if name == "array":
        return isinstance(value, list)
    if name == "string":
        return isinstance(value, str)
    if name == "boolean":
        return isinstance(value, bool)
    if name == "null":
        return value is None
    if isinstance(value, bool):
        return False                      # True is an int in Python and must not pass as a number
    if name == "integer":
        return isinstance(value, int) or (isinstance(value, float) and math.isfinite(value) and value == int(value))
    if name == "number":
        return isinstance(value, (int, float)) and math.isfinite(value)
    raise SchemaError(f"unknown type {name!r}")


def validate(data, schema, path="$"):
    """Return a list of error strings. An empty list means valid."""
    if not isinstance(schema, dict):
        raise SchemaError(f"schema at {path} must be a dict")
    errors = []
    types = schema.get("type")
    if isinstance(types, str):
        types = [types]
    if types is not None:
        for t in types:
            if t not in TYPES:
                raise SchemaError(f"unknown type {t!r} at {path}")
        if schema.get("nullable") and "null" not in types:
            types = list(types) + ["null"]
        if not any(_is_type(data, t) for t in types):
            return [f"{path}: expected {' or '.join(types)}, got {_name(data)}"]
    elif schema.get("nullable") and data is None:
        return []
    if data is None and schema.get("nullable"):
        return []
    if "enum" in schema and not any(v == data and isinstance(v, bool) == isinstance(data, bool) for v in schema["enum"]):
        errors.append(f"{path}: {data!r} is not one of {schema['enum']}")
    if isinstance(data, str):
        if "minLength" in schema and len(data) < schema["minLength"]:
            errors.append(f"{path}: shorter than {schema['minLength']} characters")
        if "maxLength" in schema and len(data) > schema["maxLength"]:
            errors.append(f"{path}: longer than {schema['maxLength']} characters")
    if isinstance(data, (int, float)) and not isinstance(data, bool):
        if "minimum" in schema and data < schema["minimum"]:
            errors.append(f"{path}: {data} is below {schema['minimum']}")
        if "maximum" in schema and data > schema["maximum"]:
            errors.append(f"{path}: {data} is above {schema['maximum']}")
    if isinstance(data, dict):
        props = schema.get("properties", {})
        for name in schema.get("required", []):
            if name not in data:
                errors.append(f"{path}: missing required field {name!r}")
        for name, value in data.items():
            if name in props:
                errors.extend(validate(value, props[name], f"{path}.{name}"))
            elif schema.get("additionalProperties") is False:
                errors.append(f"{path}: unexpected field {name!r}")
    if isinstance(data, list):
        if "minItems" in schema and len(data) < schema["minItems"]:
            errors.append(f"{path}: fewer than {schema['minItems']} items")
        if "maxItems" in schema and len(data) > schema["maxItems"]:
            errors.append(f"{path}: more than {schema['maxItems']} items")
        if "items" in schema:
            for i, item in enumerate(data):
                errors.extend(validate(item, schema["items"], f"{path}[{i}]"))
    return errors


def _name(value):
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    return {dict: "object", list: "array", str: "string", int: "integer", float: "number"}.get(type(value), type(value).__name__)


def is_valid(data, schema):
    """True when `data` matches `schema`."""
    return not validate(data, schema)
