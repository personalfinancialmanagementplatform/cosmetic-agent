"""Read-only member inputs. No analysis refresh, profile mirroring or telemetry."""
from contextlib import contextmanager
from uuid import UUID

from database.postgres.connection import postgres_connection
from app.services.agent_harness import bounded_timeout


@contextmanager
def member_read_transaction():
    # Connection establishment is bounded by the existing connection boundary.
    with postgres_connection() as connection:
        connection.execute('SET TRANSACTION READ ONLY')
        timeout_ms = max(1, int(bounded_timeout(3.0) * 1000))
        connection.execute("SELECT set_config('statement_timeout', %s, true)", (str(timeout_ms),))
        yield connection


class MemberContextRepository:
    def read_profile(self, user_id, *, personal_question=False):
        subject = UUID(str(user_id))
        # Personal fields are selected only for a deterministic question about
        # the authenticated member's own profile, never for general model context.
        projection = '''jsonb_build_object(
            'skinType', p.profile_data->'skinType',
            'allergens', p.profile_data->'allergens',
            'otherAllergen', p.profile_data->'otherAllergen',
            'customerType', p.profile_data->'customerType') AS profile_data'''
        if personal_question:
            projection = 'p.profile_data, p.display_name, p.gender, p.birthday'
        with member_read_transaction() as connection:
            row = connection.execute(f'''SELECT {projection}
                FROM users u LEFT JOIN user_profiles p ON p.user_id=u.id
                WHERE u.id=%s AND u.deleted_at IS NULL AND u.status='active' ''', (subject,)).fetchone()
            if row is None:
                raise LookupError('member_not_available')
            profile = dict(row.get('profile_data') or {})
            if personal_question:
                profile.update(name=row.get('display_name') or '', gender=row.get('gender') or '',
                    birthday=row['birthday'].isoformat() if row.get('birthday') else '')
                email = connection.execute('''SELECT email FROM user_emails
                    WHERE user_id=%s AND verified_at IS NOT NULL
                    ORDER BY is_primary DESC, created_at ASC LIMIT 1''', (subject,)).fetchone()
                profile['email'] = email['email'] if email else ''
            if not profile.get('customerType'):
                quiz = connection.execute('''SELECT result_data->>'primary_type' AS primary_type,
                        result_data->>'customerType' AS customer_type
                    FROM quiz_attempts WHERE user_id=%s AND status='completed'
                    ORDER BY completed_at DESC NULLS LAST, started_at DESC LIMIT 1''', (subject,)).fetchone()
                profile['customerType'] = (quiz or {}).get('primary_type') or (quiz or {}).get('customer_type') or ''
            return profile

    def read_preferences(self, user_id):
        with member_read_transaction() as connection:
            row = connection.execute('''SELECT pref.preferred_categories, pref.disliked_ingredients,
                    pref.budget_min, pref.budget_max, pref.preferences_data
                FROM users u LEFT JOIN user_preferences pref ON pref.user_id=u.id
                WHERE u.id=%s AND u.deleted_at IS NULL AND u.status='active' ''', (UUID(str(user_id)),)).fetchone()
            if row is None:
                raise LookupError('member_not_available')
            return dict(row)
