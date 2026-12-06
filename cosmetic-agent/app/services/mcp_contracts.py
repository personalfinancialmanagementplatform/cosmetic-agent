"""Bounded contracts for trusted, in-process MCP adapters (not remote auth)."""
from __future__ import annotations

import json
import math
import unicodedata
from datetime import date, datetime
from decimal import Decimal


class ContractError(ValueError):
    pass


def meaningful(value):
    return ''.join(c for c in value if not c.isspace() and unicodedata.category(c) != 'Cf')


def bounded_json(value, *, max_bytes=65536, max_depth=16):
    def walk(item, depth):
        if depth > max_depth:
            raise ContractError('maximum nesting depth exceeded')
        if isinstance(item, dict):
            for key, child in item.items():
                if not isinstance(key, str):
                    raise ContractError('object keys must be strings')
                walk(child, depth + 1)
        elif isinstance(item, list):
            for child in item:
                walk(child, depth + 1)
        elif item is not None and type(item) not in (str, bool, int, float):
            raise ContractError('value must be JSON compatible')
        elif type(item) is float and not math.isfinite(item):
            raise ContractError('number must be finite')
    walk(value, 0)
    try:
        size = len(json.dumps(value, ensure_ascii=False, allow_nan=False).encode('utf-8'))
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise ContractError('invalid JSON value') from None
    if size > max_bytes:
        raise ContractError('maximum JSON size exceeded')


def validate(value, schema, path='value'):
    """Implement the JSON Schema keywords used below; reject values, not coerce."""
    if 'anyOf' in schema:
        for candidate in schema['anyOf']:
            try:
                validate(value, candidate, path)
                return
            except ContractError:
                pass
        raise ContractError(f'{path}: no matching shape')
    kind = schema.get('type')
    checks = {'object': lambda: isinstance(value, dict), 'array': lambda: isinstance(value, list),
              'string': lambda: isinstance(value, str), 'integer': lambda: type(value) is int,
              'number': lambda: type(value) in (int, float), 'boolean': lambda: type(value) is bool,
              'null': lambda: value is None}
    if kind and not checks[kind]():
        raise ContractError(f'{path}: expected {kind}')
    if 'enum' in schema and value not in schema['enum']:
        raise ContractError(f'{path}: unsupported value')
    if 'const' in schema and (type(value) is not type(schema['const']) or value != schema['const']):
        raise ContractError(f'{path}: incorrect constant')
    if isinstance(value, dict):
        fields = schema.get('properties', {})
        if any(key not in value for key in schema.get('required', ())):
            raise ContractError(f'{path}: required field missing')
        for key, item in value.items():
            if key in fields:
                validate(item, fields[key], f'{path}.{key}')
            elif schema.get('additionalProperties') is False:
                raise ContractError(f'{path}: unknown field')
    elif isinstance(value, list):
        if len(value) > schema.get('maxItems', 10000):
            raise ContractError(f'{path}: too many items')
        for item in value:
            validate(item, schema.get('items', {}), f'{path}[]')
    elif isinstance(value, str):
        if len(value) > schema.get('maxLength', 1000000):
            raise ContractError(f'{path}: string too long')
        if len(meaningful(value)) < schema.get('minLength', 0):
            raise ContractError(f'{path}: empty text')
    elif type(value) in (int, float):
        if value < schema.get('minimum', -math.inf) or value > schema.get('maximum', math.inf):
            raise ContractError(f'{path}: number out of range')


def text(limit=4000, required=True):
    return {'type': 'string', 'maxLength': limit, 'minLength': int(required)}


def obj(fields, required=(), extra=False):
    return {'type': 'object', 'properties': fields, 'required': list(required), 'additionalProperties': extra}


def array(items, limit=100):
    return {'type': 'array', 'items': items, 'maxItems': limit}


def nullable(schema):
    return {'anyOf': [schema, {'type': 'null'}]}



ID = text(128)
STRINGS = array(text(2000), 100)
QUERY = obj({'query': text(4000)}, ('query',))
# These are the current main adapters, not external MCP endpoints.
INPUTS = {
    'member.context': obj({'user_id': ID, 'query': text(4000)}, ('user_id', 'query')),
    'member.preferences': obj({'user_id': ID}, ('user_id',)),
    'skin.history': obj({'user_id': ID, 'purpose': text(100)}, ('user_id', 'purpose')),
    'product.search': QUERY,
    'knowledge.query': QUERY,
    'knowledge.safety': QUERY,
    'skin.record': obj({'user_id': ID, 'message': text(4000), 'action': nullable(text(64))}, ('user_id', 'message')),
}
CONTEXT = obj({'concern_hints': STRINGS, 'risk_flags': STRINGS}, ('concern_hints', 'risk_flags'), extra=True)
OUTPUTS = {
    # Existing profile preparation mutates Root state and returns None. Do not
    # serialize its full profile (email, birthday, etc.) through the registry.
    'member.context': {'type': 'null'},
    'member.preferences': obj({
        **{k: array(text(256), 100) for k in ('preferred_categories', 'preferred_brands',
            'avoided_brands', 'preferred_effects', 'preferred_textures', 'avoid_ingredients')},
        'budget_min': nullable({'type': 'number', 'minimum': 0}),
        'budget_max': nullable({'type': 'number', 'minimum': 0}),
    }, extra=True),
    'skin.history': nullable(CONTEXT),
    'product.search': obj({'products': array(obj({}, extra=True), 100), 'warnings': STRINGS}, ('products',), extra=True),
    'knowledge.query': obj({'reply': text(100000), 'status': text(64)}, extra=True),
    'knowledge.safety': obj({'status': {'type': 'string', 'enum': ['success', 'completed', 'error', 'degraded']},
        'payload': obj({'warnings': STRINGS}, extra=True)}, ('status',), extra=True),
    'skin.record': obj({'reply': text(100000), 'done': {'type': 'boolean'},
        'session': nullable(obj({}, extra=True)), 'status': text(64)}, ('reply', 'done', 'session'), extra=True),
}


def validate_output(tool_name, value):
    def wire(item, depth=0):
        if depth > 16:
            raise ContractError('maximum nesting depth exceeded')
        if isinstance(item, Decimal):
            if not item.is_finite():
                raise ContractError("number must be finite")
            return float(item)
        if isinstance(item, (date, datetime)):
            return item.isoformat()
        if isinstance(item, dict):
            return {key: wire(child, depth + 1) for key, child in item.items()}
        if isinstance(item, list):
            return [wire(child, depth + 1) for child in item]
        return item
    value = wire(value)
    bounded_json(value, max_bytes=2 * 1024 * 1024)
    validate(value, OUTPUTS[tool_name], 'output')
    if tool_name == 'knowledge.query' and value.get('status') not in {'error', 'degraded'}:
        if not isinstance(value.get('reply'), str) or not meaningful(value['reply']):
            raise ContractError('successful knowledge result requires reply')
    if tool_name == 'knowledge.safety' and value.get('status') in {'success', 'completed'}:
        if not isinstance(value.get('payload'), dict):
            raise ContractError('successful safety check requires payload')

    if tool_name == 'skin.record' and not value['done'] and not isinstance(value['session'], dict):
        raise ContractError('unfinished skin flow requires resumable session')
