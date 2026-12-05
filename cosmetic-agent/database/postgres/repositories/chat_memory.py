"""Atomic local memory and transactional Zep outbox. No network calls here."""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from uuid import UUID, uuid4

from database.postgres.connection import postgres_connection, postgres_jsonb
from database.postgres.repositories.conversation import PostgresConversationRepository


class MessageIdentityConflict(ValueError):
    """The same owner/conversation/request/role was reused with different content."""


class ChatMemoryRepository:
    def state(self, user_id, conversation_id):
        with postgres_connection(autocommit=True) as conn:
            row = conn.execute("""
                SELECT s.history, COALESCE((
                    SELECT latest.profile FROM chat_memory_state latest
                    JOIN conversations lc ON lc.id = latest.conversation_id
                    WHERE lc.user_id = c.user_id ORDER BY latest.updated_at DESC LIMIT 1
                ), s.profile) AS profile, s.index_entry FROM chat_memory_state s
                JOIN conversations c ON c.id = s.conversation_id
                WHERE c.user_id = %s AND c.client_conversation_id = %s
            """, (UUID(user_id), conversation_id)).fetchone()
        return dict(row) if row else None

    def indexes(self, user_id):
        with postgres_connection(autocommit=True) as conn:
            rows = conn.execute("""
                SELECT s.index_entry FROM chat_memory_state s
                JOIN conversations c ON c.id = s.conversation_id
                WHERE c.user_id = %s ORDER BY s.updated_at DESC LIMIT 100
            """, (UUID(user_id),)).fetchall()
        return [row['index_entry'] for row in rows]

    def append(self, *, user_id, conversation_id, request_id, role, content,
               metadata, profile, baseline, index_entry):
        owner = UUID(user_id)
        if not request_id or role not in {'user', 'assistant'} or not content.strip():
            raise ValueError('message identity, role and content required')
        key = hashlib.sha256(json.dumps([str(owner), conversation_id, request_id, role],
                                       ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()
        now = datetime.now(timezone.utc).isoformat()
        message = {'id': key, 'role': role, 'content': content.strip(),
                   'metadata': {**metadata, 'blink_message_id': key, 'created_at': now},
                   'created_at': now, 'quick_replies': metadata.get('quick_replies', []),
                   'cards': metadata.get('cards', []),
                   'products': deepcopy(metadata.get('products') or [])}
        with postgres_connection() as conn:
            # One transaction owns conversation creation, message, local snapshot and job.
            conv = conn.execute("""
                INSERT INTO conversations(user_id, client_conversation_id, zep_session_id)
                VALUES (%s, %s, %s)
                ON CONFLICT (user_id, client_conversation_id)
                    WHERE client_conversation_id IS NOT NULL
                DO UPDATE SET last_message_at = now() RETURNING id, zep_session_id
            """, (owner, conversation_id, PostgresConversationRepository.thread_id(str(owner), conversation_id))).fetchone()
            cid = conv['id']
            # Read after the conversation row lock: a concurrent retry's commit
            # is now visible even at READ COMMITTED isolation.
            state = conn.execute("""
                WITH ensured AS (
                    INSERT INTO chat_memory_state(conversation_id, history, profile, index_entry)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (conversation_id) DO UPDATE
                        SET conversation_id = EXCLUDED.conversation_id
                    RETURNING *
                ) SELECT ensured.*, (SELECT payload FROM zep_sync_outbox WHERE event_key = %s) AS previous
                FROM ensured
            """, (cid, postgres_jsonb(baseline[-200:]), postgres_jsonb(profile), postgres_jsonb(index_entry), key)).fetchone()
            if state['previous']:
                old = state['previous']['message']
                if old['content'] != message['content']:
                    raise MessageIdentityConflict('Idempotency key reused with different message')
                return old
            if state['sync_paused'] and state['sync_pause_until'] and state['sync_pause_until'] > datetime.now(timezone.utc):
                raise RuntimeError('Conversation deletion in progress')
            entry = deepcopy(state['index_entry']) or {'conversation_id': conversation_id, 'created_at': now}
            entry.update(updated_at=now, has_user_message=True)
            if role == 'user' and entry.get('title_source') != 'manual' and entry.get('title', '新對話') in ('', '新對話'):
                entry['title'] = ' '.join(content.split())[:24]
            entry.setdefault('title', '新對話')
            history = [*state['history'], message][-200:]
            payload = {'user_id': str(owner), 'thread_id': conv['zep_session_id'],
                       'message': message, 'profile': profile, 'index_entry': entry}
            # Three writes in one SQL round trip, committed together.
            conn.execute("""
                WITH saved_message AS (
                    INSERT INTO conversation_messages(conversation_id, role, content, request_id, metadata)
                    VALUES (%s, %s, %s, %s, %s) ON CONFLICT DO NOTHING RETURNING id
                ), saved_state AS (
                    UPDATE chat_memory_state SET history = %s, profile = %s, index_entry = %s,
                        updated_at = now() WHERE conversation_id = %s RETURNING conversation_id
                ) INSERT INTO zep_sync_outbox(conversation_id, event_key, payload)
                SELECT conversation_id, %s, %s FROM saved_state
            """, (cid, role, content.strip(), request_id, postgres_jsonb(message['metadata']),
                  postgres_jsonb(history), postgres_jsonb(profile), postgres_jsonb(entry), cid,
                  key, postgres_jsonb(payload)))
        return message

    def rename(self, user_id, conversation_id, title):
        with postgres_connection() as conn:
            row = conn.execute("""
                SELECT s.*, c.zep_session_id FROM chat_memory_state s
                JOIN conversations c ON c.id = s.conversation_id
                WHERE c.user_id = %s AND c.client_conversation_id = %s FOR UPDATE OF s
            """, (UUID(user_id), conversation_id)).fetchone()
            if row is None:
                return None
            if row['sync_paused'] and row['sync_pause_until'] and row['sync_pause_until'] > datetime.now(timezone.utc):
                raise RuntimeError('Conversation deletion in progress')
            entry = {**row['index_entry'], 'title': title, 'title_source': 'manual'}
            conn.execute("UPDATE chat_memory_state SET index_entry = %s WHERE conversation_id = %s",
                         (postgres_jsonb(entry), row['conversation_id']))
            payload = {'user_id': user_id, 'thread_id': row['zep_session_id'],
                       'message': None, 'index_entry': entry, 'profile': None}
            conn.execute("""
                INSERT INTO zep_sync_outbox(conversation_id, event_key, payload)
                VALUES (%s, %s, %s)
            """, (row['conversation_id'], 'rename:' + uuid4().hex, postgres_jsonb(payload)))
        return entry

    def claim(self):
        """One unfinished event per account, FIFO even across conversations/workers.

        A dead event intentionally blocks that account until reviewed/requeued;
        newer metadata must not overtake an older unsent snapshot.
        """
        with postgres_connection() as conn:
            # Serialize the short claim/delete-pause decisions, never external calls.
            conn.execute('SELECT pg_advisory_xact_lock(721031204)')
            conn.execute("""
                UPDATE zep_sync_outbox SET status = 'dead', last_error_type = 'LeaseExpired',
                    lease_token = NULL, lease_until = NULL
                WHERE status = 'processing' AND lease_until < now() AND attempts >= 5
            """)
            row = conn.execute("""
                SELECT o.id, o.payload FROM zep_sync_outbox o
                JOIN conversations c ON c.id = o.conversation_id
                JOIN chat_memory_state s ON s.conversation_id = c.id
                WHERE (NOT s.sync_paused OR s.sync_pause_until < now()) AND o.attempts < 5 AND (
                    (o.status = 'pending' AND o.available_at <= now()) OR
                    (o.status = 'processing' AND o.lease_until < now()))
                AND NOT EXISTS (
                    SELECT 1 FROM zep_sync_outbox earlier
                    JOIN conversations ec ON ec.id = earlier.conversation_id
                    WHERE ec.user_id = c.user_id AND earlier.id < o.id
                        AND earlier.status <> 'sent')
                ORDER BY o.id FOR UPDATE OF o SKIP LOCKED LIMIT 1
            """).fetchone()
            if not row:
                return None
            token = uuid4()
            conn.execute("""
                UPDATE zep_sync_outbox SET status = 'processing', attempts = attempts + 1,
                    lease_token = %s, lease_until = now() + interval '120 seconds'
                WHERE id = %s
            """, (token, row['id']))
            return {**dict(row), 'lease_token': token}

    def finish(self, job, error_type=None):
        with postgres_connection() as conn:
            row = conn.execute("""
                UPDATE zep_sync_outbox SET
                    status = CASE WHEN %s::text IS NULL THEN 'sent' WHEN attempts >= 5 THEN 'dead' ELSE 'pending' END,
                    sent_at = CASE WHEN %s::text IS NULL THEN now() ELSE NULL END,
                    last_error_type = %s, lease_token = NULL, lease_until = NULL,
                    available_at = now() + make_interval(secs => LEAST(300, 5 * power(2, attempts)::int))
                WHERE id = %s AND status = 'processing' AND lease_token = %s RETURNING status
            """, (error_type, error_type, error_type, job['id'], job['lease_token'])).fetchone()
        return row['status'] if row else None

    def next_delay(self):
        with postgres_connection() as conn:
            row = conn.execute("""
                WITH first_job AS (
                    SELECT DISTINCT ON (c.user_id) o.status, o.available_at, o.lease_until,
                        s.sync_paused, s.sync_pause_until
                    FROM zep_sync_outbox o JOIN conversations c ON c.id = o.conversation_id
                    JOIN chat_memory_state s ON s.conversation_id = c.id
                    WHERE o.status <> 'sent' ORDER BY c.user_id, o.id
                ) SELECT MIN(EXTRACT(EPOCH FROM (GREATEST(
                    CASE WHEN status = 'processing' THEN lease_until ELSE available_at END,
                    CASE WHEN sync_paused THEN sync_pause_until ELSE now() END
                ) - now()))) AS seconds FROM first_job WHERE status <> 'dead'
            """).fetchone()
        return max(1, min(600, float(row['seconds'] if row['seconds'] is not None else 600)))

    def pause_for_delete(self, user_id, conversation_id, paused=True):
        with postgres_connection() as conn:
            conn.execute('SELECT pg_advisory_xact_lock(721031204)')
            active = conn.execute("""
                SELECT 1 FROM zep_sync_outbox o JOIN conversations c ON c.id = o.conversation_id
                WHERE c.user_id = %s AND o.status = 'processing' LIMIT 1
            """, (UUID(user_id),)).fetchone()
            if paused and active:
                raise RuntimeError('Memory synchronization in progress; retry deletion shortly')
            conn.execute("""
                UPDATE chat_memory_state s SET sync_paused = %s, sync_pause_until = now() + interval '5 minutes' FROM conversations c
                WHERE s.conversation_id = c.id AND c.user_id = %s
            """, (paused, UUID(user_id)))


chat_memory_repository = ChatMemoryRepository()
