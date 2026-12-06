"""Subject-bound, field-minimized adapters for internal member MCP tools."""
import math
from uuid import UUID

from app.services.mcp_registry import DEFAULT_MCP_REGISTRY
from database.postgres.repositories.member_context import MemberContextRepository
from tools.user.profile_context_bridge import ProfileContextBridge

PROFILE_FIELDS = ('skinType', 'allergens', 'otherAllergen', 'customerType')
PREFERENCE_LIST_FIELDS = ('preferred_categories', 'preferred_brands', 'avoided_brands',
                          'preferred_effects', 'preferred_textures')


class MemberReadUnavailable(RuntimeError):
    code = 'member_context_unavailable'


def strings(value):
    if value is None:
        return []
    if not isinstance(value, (list, tuple)) or any(not isinstance(x, str) for x in value):
        raise ValueError('invalid_member_list')
    # Never silently truncate exclusion lists: invalid stored data must fail closed.
    values = list(dict.fromkeys(x.strip() for x in value if x.strip()))
    if len(values) > 100 or any(len(x) > 256 for x in values):
        raise ValueError('oversized_member_list')
    return values


def money(value):
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError('invalid_budget')
    value = float(value)
    if not math.isfinite(value) or value < 0:
        raise ValueError('invalid_budget')
    return value


class MemberReadTools:
    """Construct from verified API/session subject, never a model-supplied user ID.

    No global/user cache: a new instance is used each turn; the preference result
    may be reused within that turn without a second database read or tool call.
    """
    def __init__(self, subject, *, repository=None, registry=DEFAULT_MCP_REGISTRY):
        self.subject = str(subject or 'anonymous')
        self.guest = self.subject == 'anonymous' or self.subject.startswith('guest-')
        if not self.guest:
            UUID(self.subject)
        self.repository = repository or MemberContextRepository()
        self.registry = registry
        self._preference_result = None

    def _call(self, tool, payload, handler, requested_subject=None):
        if requested_subject is not None and str(requested_subject) != self.subject:
            raise PermissionError('member_subject_mismatch')
        def read():
            try:
                return handler()
            except Exception:
                # Do not expose SQL, credentials, stored private data or raw errors.
                raise MemberReadUnavailable('member_context_unavailable') from None
        return self.registry.call(agent_id='root-orchestrator', server_id='blink-member-profile',
            tool_id=tool, payload={'user_id': self.subject, **payload}, handler=read).output

    def profile(self, question='', *, requested_subject=None):
        bridge = ProfileContextBridge(self.subject)
        self_question = bridge.answer_profile_question(question, {}) is not None
        def read():
            full = {} if self.guest else self.repository.read_profile(self.subject, personal_question=self_question)
            profile = {}
            for field in PROFILE_FIELDS:
                value = full.get(field)
                if field == 'allergens':
                    profile[field] = strings(value)
                else:
                    if value is not None and not isinstance(value, str):
                        raise ValueError('invalid_member_text')
                    profile[field] = (value or '').strip()
            return {'profile': profile, 'answer': bridge.answer_profile_question(question, full) if self_question else None}
        return self._call('profile.read', {'question': question} if self_question else {}, read, requested_subject)

    def preferences(self, *, requested_subject=None):
        if requested_subject is not None and str(requested_subject) != self.subject:
            raise PermissionError('member_subject_mismatch')
        if self._preference_result is not None:
            # Do not let caller mutation change the per-turn cached data.
            import copy
            return copy.deepcopy(self._preference_result)
        def read():
            row = {} if self.guest else self.repository.read_preferences(self.subject)
            extra = row.get('preferences_data') or {}
            if not isinstance(extra, dict):
                raise ValueError('invalid_preferences')
            context = {key: strings(row.get(key) if key == 'preferred_categories' else
                extra.get(key, extra.get('texture_preferences') if key == 'preferred_textures' else None))
                for key in PREFERENCE_LIST_FIELDS}
            context.update(budget_min=money(row.get('budget_min')), budget_max=money(row.get('budget_max')))
            if context['budget_min'] is not None and context['budget_max'] is not None and context['budget_min'] > context['budget_max']:
                raise ValueError('invalid_budget_range')
            dislikes = strings(row.get('disliked_ingredients'))
            hints = list(dict.fromkeys(x for key in PREFERENCE_LIST_FIELDS for x in context[key]))
            return {'preferences': hints, 'disliked_ingredients': dislikes, 'context': context}
        result = self._call('preference.read', {}, read, requested_subject)
        import copy
        self._preference_result = copy.deepcopy(result)
        return result
