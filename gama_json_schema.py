# -*- coding: utf-8 -*-
"""Minimal stdlib JSON Schema validator (subset used by headless --json-schema).

Supported: type (str or list), enum, const, properties, required, additionalProperties
(bool or schema), items (schema or tuple list), minItems/maxItems, minimum/maximum,
exclusiveMinimum/exclusiveMaximum, minLength/maxLength, pattern, allOf/anyOf/oneOf/not.
Unknown keywords are ignored (not an error).
"""
from __future__ import annotations

import json
import re

__all__ = ["extract_json", "validate_schema", "parse_and_validate",
           "check_schema_supported", "SUPPORTED_KEYWORDS"]

SUPPORTED_KEYWORDS = (
    "type", "enum", "const", "properties", "required", "additionalProperties",
    "items", "minItems", "maxItems", "minimum", "maximum", "exclusiveMinimum",
    "exclusiveMaximum", "minLength", "maxLength", "pattern", "allOf", "anyOf",
    "oneOf", "not",
)
_META_KEYWORDS = ("$schema", "$id", "title", "description", "default", "examples")


def check_schema_supported(schema, path="$", _depth=0):
    """Fail-closed: reject unsupported JSON Schema keywords ($ref/$defs/format/...)."""
    if _depth > 50:
        return ["%s: schema too deep" % path]
    if isinstance(schema, bool) or schema is None:
        return []
    if not isinstance(schema, dict):
        return ["%s: schema must be an object or boolean" % path]
    errs = []
    for k, v in schema.items():
        if k not in SUPPORTED_KEYWORDS and k not in _META_KEYWORDS:
            errs.append("%s: unsupported schema keyword %r" % (path, k))
        if k == "properties" and isinstance(v, dict):
            for pk, pv in v.items():
                errs.extend(check_schema_supported(pv, "%s.%s" % (path, pk), _depth + 1))
        elif k == "additionalProperties" and isinstance(v, dict):
            errs.extend(check_schema_supported(v, path + ".additionalProperties", _depth + 1))
        elif k == "items":
            if isinstance(v, dict):
                errs.extend(check_schema_supported(v, path + ".items", _depth + 1))
            elif isinstance(v, list):
                for i, sv in enumerate(v):
                    errs.extend(check_schema_supported(sv, "%s.items[%d]" % (path, i), _depth + 1))
        elif k in ("allOf", "anyOf", "oneOf") and isinstance(v, list):
            for i, sv in enumerate(v):
                errs.extend(check_schema_supported(sv, "%s.%s[%d]" % (path, k, i), _depth + 1))
        elif k == "not":
            errs.extend(check_schema_supported(v, path + ".not", _depth + 1))
    return errs


def extract_json(text):
    """Best-effort JSON extraction (whole text, fenced block, balanced scan)."""
    if not isinstance(text, str) or not text.strip():
        return None
    t = text.strip()
    try:
        return json.loads(t)
    except Exception:
        pass
    m = re.search(r"```(?:json)?\s*(.+?)```", t, re.S | re.I)
    if m:
        try:
            return json.loads(m.group(1).strip())
        except Exception:
            pass
    for opener, closer in (("{", "}"), ("[", "]")):
        start = t.find(opener)
        while start >= 0:
            depth, in_str, esc = 0, False, False
            done = False
            for i in range(start, len(t)):
                ch = t[i]
                if in_str:
                    if esc:
                        esc = False
                    elif ch == "\\":
                        esc = True
                    elif ch == '"':
                        in_str = False
                    continue
                if ch == '"':
                    in_str = True
                elif ch == opener:
                    depth += 1
                elif ch == closer:
                    depth -= 1
                    if depth == 0:
                        try:
                            return json.loads(t[start:i + 1])
                        except Exception:
                            done = True
                        break
            if not done and depth > 0:
                break
            start = t.find(opener, start + 1)
    return None


def _json_eq(a, b):
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    if type(a) is not type(b):
        return False
    if isinstance(a, list):
        return len(a) == len(b) and all(_json_eq(x, y) for x, y in zip(a, b))
    if isinstance(a, dict):
        return set(a) == set(b) and all(_json_eq(a[k], b[k]) for k in a)
    return a == b


def _type_ok(value, typ):
    if typ == "object":
        return isinstance(value, dict)
    if typ == "array":
        return isinstance(value, list)
    if typ == "string":
        return isinstance(value, str)
    if typ == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if typ == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if typ == "boolean":
        return isinstance(value, bool)
    if typ == "null":
        return value is None
    return True


def validate_schema(value, schema, path="$", _depth=0):
    """Return list of validation error strings (empty == valid)."""
    if _depth > 50:
        return ["%s: schema too deep" % path]
    if schema is True or schema is None:
        return []
    if schema is False:
        return ["%s: schema disallows any value" % path]
    if not isinstance(schema, dict):
        return ["%s: invalid schema node" % path]
    errs = []
    for k in schema:
        if k not in SUPPORTED_KEYWORDS and k not in _META_KEYWORDS:
            errs.append("%s: unsupported schema keyword %r" % (path, k))
    if "type" in schema:
        typ = schema.get("type")
        types = typ if isinstance(typ, list) else [typ]
        if not any(_type_ok(value, t) for t in types):
            return ["%s: expected type %s" % (path, typ)]
    if "const" in schema and not _json_eq(value, schema.get("const")):
        errs.append("%s: must equal %r" % (path, schema.get("const")))
    if "enum" in schema:
        if not isinstance(schema.get("enum"), list):
            errs.append("%s: schema enum must be a list" % path)
        elif not any(_json_eq(value, x) for x in schema["enum"]):
            errs.append("%s: must be one of %r" % (path, schema.get("enum")[:20]))
    if isinstance(value, dict):
        if "properties" in schema and not isinstance(schema.get("properties"), dict):
            errs.append("%s: schema properties must be an object" % path)
        props = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
        reqs = schema.get("required")
        if reqs is not None and not isinstance(reqs, list):
            errs.append("%s: schema required must be a list" % path)
        elif isinstance(reqs, list):
            for req in reqs:
                if isinstance(req, str) and req not in value:
                    errs.append("%s: missing required property %r" % (path, req))
        for k, v in value.items():
            if k in props:
                errs.extend(validate_schema(v, props[k], "%s.%s" % (path, k), _depth + 1))
            else:
                ap = schema.get("additionalProperties", True)
                if ap is False:
                    errs.append("%s: unexpected property %r" % (path, k))
                elif isinstance(ap, dict):
                    errs.extend(validate_schema(v, ap, "%s.%s" % (path, k), _depth + 1))
    if isinstance(value, list):
        if isinstance(schema.get("minItems"), int) and len(value) < schema["minItems"]:
            errs.append("%s: too few items (%d < %d)" % (path, len(value), schema["minItems"]))
        if isinstance(schema.get("maxItems"), int) and len(value) > schema["maxItems"]:
            errs.append("%s: too many items (%d > %d)" % (path, len(value), schema["maxItems"]))
        items = schema.get("items")
        if items is not None and not isinstance(items, (dict, list)):
            errs.append("%s: schema items must be an object/array" % path)
        elif isinstance(items, dict):
            for i, v in enumerate(value):
                errs.extend(validate_schema(v, items, "%s[%d]" % (path, i), _depth + 1))
        elif isinstance(items, list):
            for i, sub in enumerate(items[:len(value)]):
                errs.extend(validate_schema(value[i], sub, "%s[%d]" % (path, i), _depth + 1))
    if isinstance(value, str):
        if isinstance(schema.get("minLength"), int) and len(value) < schema["minLength"]:
            errs.append("%s: string too short" % path)
        if isinstance(schema.get("maxLength"), int) and len(value) > schema["maxLength"]:
            errs.append("%s: string too long" % path)
        if isinstance(schema.get("pattern"), str):
            try:
                if re.search(schema["pattern"], value) is None:
                    errs.append("%s: pattern mismatch" % path)
            except re.error:
                errs.append("%s: invalid schema pattern" % path)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            if schema.get("minimum") is not None and value < schema["minimum"]:
                errs.append("%s: below minimum" % path)
            if schema.get("maximum") is not None and value > schema["maximum"]:
                errs.append("%s: above maximum" % path)
            if schema.get("exclusiveMinimum") is not None and value <= schema["exclusiveMinimum"]:
                errs.append("%s: not above exclusiveMinimum" % path)
            if schema.get("exclusiveMaximum") is not None and value >= schema["exclusiveMaximum"]:
                errs.append("%s: not below exclusiveMaximum" % path)
        except TypeError:
            pass
    for _k in ("allOf", "anyOf", "oneOf"):
        if _k in schema and not isinstance(schema.get(_k), list):
            errs.append("%s: schema %s must be a list" % (path, _k))
    if isinstance(schema.get("allOf"), list):
        for sub in schema["allOf"]:
            errs.extend(validate_schema(value, sub, path, _depth + 1))
    if isinstance(schema.get("anyOf"), list) and schema["anyOf"]:
        if not any(not validate_schema(value, sub, path, _depth + 1) for sub in schema["anyOf"]):
            errs.append("%s: does not match anyOf" % path)
    if isinstance(schema.get("oneOf"), list) and schema["oneOf"]:
        if sum(1 for sub in schema["oneOf"] if not validate_schema(value, sub, path, _depth + 1)) != 1:
            errs.append("%s: must match exactly one of oneOf" % path)
    if "not" in schema and not validate_schema(value, schema["not"], path, _depth + 1):
        errs.append("%s: matches forbidden schema" % path)
    return errs


def parse_and_validate(text, schema):
    """Extract JSON from text and validate against schema; returns (obj, errors)."""
    serrs = check_schema_supported(schema)
    if serrs:
        return None, serrs
    obj = extract_json(text)
    if obj is None:
        return None, ["response is not valid JSON"]
    return obj, validate_schema(obj, schema)
