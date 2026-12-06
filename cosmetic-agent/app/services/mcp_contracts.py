"""Bounded contracts for trusted, in-process MCP adapters (not remote auth)."""
from __future__ import annotations

import json
import math
import unicodedata
from datetime import date, datetime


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


ID = text(256)
STRINGS = array(text(), 100)
LIMIT = {'type': 'integer', 'minimum': 1, 'maximum': 50}
QUERY = {'query': text(), 'skin_type': text(64)}
RECORD = obj({
    'issue': {'type': 'string', 'enum': ['acne', 'dryness', 'redness', 'oiliness', 'itching', 'pigmentation', 'acne_scar', 'dark_spot', 'other']},
    'zone': {'type': 'string', 'enum': ['t_zone', 'left_cheek', 'right_cheek', 'chin']},
    'severity': {'type': 'integer', 'minimum': 1, 'maximum': 5},
    'note': text(2000, False), 'products': array(text(256), 30),
    'record_date': text(10),
    'tag_slugs': array(text(100), 100), 'detail_zones': array(text(100), 100),
    'onset_date': nullable(text(10)),
    'duration_days': nullable({'type': 'integer', 'minimum': 0}),
    'record_status': {'type': 'string', 'enum': ['recorded', 'stable']},
    'stability_source': nullable({'type': 'string', 'enum': ['user_reported', 'agent_confirmed']}),
}, ('issue', 'zone', 'severity'))

INPUTS = {
    'profile.read': obj({'user_id': ID, 'question': text(4000)}, ('user_id',)),
    'preference.read': obj({'user_id': ID}, ('user_id',)),
    'catalog.search': obj({'query': text(), 'limit': LIMIT}, ('query',)),
    'review.read': obj({'product_id': ID, 'limit': LIMIT}, ('product_id',)),
    'knowledge.search': obj(QUERY, ('query',)),
    'risk.check': obj(QUERY, ('query',)),
    'context.read': obj({'user_id': ID, 'purpose': text(100), 'period_days': {'type': 'integer', 'minimum': 1, 'maximum': 365}}, ('user_id',)),
    # Bytes are separately bounded/decoded by the authenticated HTTP route.
    'photo.observe': {'anyOf': [
        obj({'image_size_bytes': {'type': 'integer', 'minimum': 1, 'maximum': 3 * 1024 * 1024},
             'note_length': {'type': 'integer', 'minimum': 0, 'maximum': 500}}, ('image_size_bytes', 'note_length')),
        obj({'sample': {'type': 'boolean', 'const': True},
             'note_length': {'type': 'integer', 'minimum': 0, 'maximum': 500}}, ('sample', 'note_length'))]},
    'record.write': obj({'user_id': ID, 'confirmed': {'type': 'boolean', 'const': True},
                         'source': {'type': 'string', 'enum': ['user_reported', 'photo']},
                         'record': RECORD, 'observation_id': ID, 'idempotency_key': ID}, ('user_id', 'confirmed', 'source', 'record', 'idempotency_key')),
}

OBSERVATION = obj({
    'image_scope': {'type': 'string', 'enum': ['face', 'skin_closeup', 'non_skin', 'uncertain']},
    'observations': array(obj({
        'tag': {'type': 'string', 'enum': ['acne_like_bumps', 'redness', 'dark_marks', 'flaking']},
        'region': {'type': 'string', 'enum': ['forehead', 'cheek', 'nose', 'chin', 'eye_area', 'unknown']},
        'evidence': text(240)}, ('tag', 'region', 'evidence')), 12),
    'limitations': array(text(240), 8), 'follow_up_question': text(240, False),
}, ('image_scope', 'observations', 'limitations', 'follow_up_question'))
PHOTO = obj({
    'status': {'type': 'string', 'enum': ['needs_confirmation', 'needs_retake']},
    'source': text(100), 'requires_user_confirmation': {'type': 'boolean', 'const': True},
    'eligible_for_auto_save': {'type': 'boolean', 'const': False}, 'severity': {'type': 'null'},
    'observation': OBSERVATION,
    'quality': obj({'width': {'type': 'integer', 'minimum': 1}, 'height': {'type': 'integer', 'minimum': 1},
                    'brightness': {'type': 'number', 'minimum': 0, 'maximum': 255},
                    'reasons': array(text(100), 16), 'note': text(1000, False)}, ('width', 'height', 'reasons')),
    'inference_seconds': {'type': 'number', 'minimum': 0},
    'input_source': {'type': 'string', 'enum': ['user_photo', 'public_sample']},
}, ('status', 'requires_user_confirmation', 'eligible_for_auto_save', 'observation', 'quality'))
CONTEXT = obj({'raw': obj({}, extra=True), 'concern_hints': STRINGS, 'risk_flags': STRINGS,
               'trend_note': text(4000, False), 'preference_hints': STRINGS,
               'budget_max_hint': nullable({'type': 'number', 'minimum': 0})}, ('concern_hints', 'risk_flags'), extra=True)
PAYLOAD = obj({'warnings': STRINGS, 'allowed_claims': STRINGS, 'banned_claims': STRINGS,
               'ingredient_benefits': obj({}, extra=True)}, extra=True)
KNOWLEDGE = obj({'status': {'type': 'string', 'enum': ['success', 'completed', 'error', 'degraded']},
                 'reply': text(100000, False), 'payload': PAYLOAD, 'error': text(10000, False)}, ('status',), extra=True)
OUTPUTS = {
    'profile.read': obj({'profile': nullable(obj({
        'skinType': text(64, False), 'allergens': array(text(256), 100),
        'otherAllergen': text(2000, False), 'customerType': text(100, False)})),
        'answer': nullable(text(10000, False))}, ('profile',)),
    'preference.read': obj({'preferences': STRINGS, 'disliked_ingredients': array(text(256), 100),
        'context': obj({**{key: array(text(256), 100) for key in
            ('preferred_categories','preferred_brands','avoided_brands','preferred_effects','preferred_textures')},
            'budget_min': nullable({'type':'number','minimum':0}),
            'budget_max': nullable({'type':'number','minimum':0})})}, ('preferences', 'disliked_ingredients')),
    'catalog.search': obj({'products': array(obj({}, extra=True), 100), 'warnings': STRINGS,
                           'total_candidates': {'type': 'integer', 'minimum': 0}}, ('products',), extra=True),
    'review.read': obj({'product_id': ID, 'reviews': array(obj({'summary': text(10000), 'source_url': text(2000)}, ('summary', 'source_url')), 50)}, ('product_id', 'reviews')),
    'knowledge.search': KNOWLEDGE,
    'risk.check': {'anyOf': [KNOWLEDGE, obj({'risk_level': {'type': 'string', 'enum': ['LOW', 'MEDIUM', 'HIGH', 'UNKNOWN']},
                  'conflict_ingredients': STRINGS, 'regulatory_flag': {'type': 'boolean'}, 'evidence_node_ids': STRINGS},
                  ('risk_level', 'conflict_ingredients', 'regulatory_flag', 'evidence_node_ids'))]},
    'context.read': nullable(CONTEXT),
    'photo.observe': PHOTO,
    'record.write': obj({'record_id': ID, 'written': {'type': 'boolean', 'const': True},
                         'message': text(2000),
                         'quick_replies': array(obj({'label': text(200), 'value': text(200)}, ('label', 'value')), 20),
                         'eligibility': obj({}, (), extra=True)}, ('record_id', 'written')),
}


def validate_output(tool_id, value):
    if tool_id == 'context.read':
        # The existing PostgreSQL bridge returns Python dates in raw.records.
        # Validate their wire representation without changing callers' objects.
        def wire(item, depth=0):
            if depth > 16:
                raise ContractError('maximum nesting depth exceeded')
            if isinstance(item, (date, datetime)):
                return item.isoformat()
            if isinstance(item, dict):
                return {key: wire(child, depth + 1) for key, child in item.items()}
            if isinstance(item, list):
                return [wire(child, depth + 1) for child in item]
            return item
        value = wire(value)
    bounded_json(value, max_bytes=2 * 1024 * 1024)
    validate(value, OUTPUTS[tool_id], 'output')
    if tool_id in {'knowledge.search', 'risk.check'} and value.get('status') in {'success', 'completed'}:
        if tool_id == 'risk.check' and not isinstance(value.get('payload'), dict):
            raise ContractError('output: successful risk check requires payload')
        if tool_id == 'knowledge.search' and not value.get('reply') and not isinstance(value.get('payload'), dict):
            raise ContractError('output: successful knowledge query requires reply or payload')
    if tool_id == 'photo.observe':
        observation = value['observation']
        skin = observation['image_scope'] in {'face', 'skin_closeup'}
        if value['status'] != ('needs_confirmation' if skin else 'needs_retake'):
            raise ContractError('output: inconsistent photo status')
        if not skin and observation['observations']:
            raise ContractError('output: rejected image cannot have findings')
        if skin and not observation['limitations']:
            raise ContractError('output: missing observation limitations')
        if value['quality']['reasons'] and (skin or observation['observations']):
            raise ContractError('output: quality rejection cannot have skin findings')
