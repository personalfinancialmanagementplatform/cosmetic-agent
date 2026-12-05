"""Bounded, restart-safe Zep synchronization. No model/GPU calls."""
from copy import deepcopy
import logging
import os
from threading import Event, Thread

log = logging.getLogger('blink.zep_sync')
_wake = Event()


def notify_sync_worker():
    _wake.set()


def enabled():
    return os.getenv('ZEP_SYNC_OUTBOX_ENABLED', '0') == '1' and os.getenv('AUTH_STORAGE_BACKEND', 'postgres') == 'postgres'


def deliver(client, payload):
    """At-least-once delivery with read-before-retry reconciliation.

    Zep v3 offers no verified exactly-once contract. A stable metadata marker
    detects an already accepted message after a lost response. SDK retries are
    disabled: only the durable outbox owns retry count and delay.
    """
    from zep_cloud.types import Message
    options = {'timeout_in_seconds': 3, 'max_retries': 0}
    uid, tid = payload['user_id'], payload['thread_id']
    message = payload['message']
    user = None
    try:
        response = client.thread.get(thread_id=tid, lastn=200, request_options=options)
        messages = getattr(response, 'messages', None) or []
    except Exception as error:
        if getattr(error, 'status_code', None) != 404:
            raise
        try:
            user = client.user.get(user_id=uid, request_options=options)
        except Exception as user_error:
            if getattr(user_error, 'status_code', None) != 404:
                raise
            try:
                client.user.add(user_id=uid, request_options=options)
            except Exception as create_error:
                if getattr(create_error, 'status_code', None) not in (400, 409):
                    raise
                # Do not assume every 400 means "already exists"; prove existence.
                user = client.user.get(user_id=uid, request_options=options)
        try:
            client.thread.create(thread_id=tid, user_id=uid, request_options=options)
        except Exception as thread_error:
            if getattr(thread_error, 'status_code', None) not in (400, 409):
                raise
            response = client.thread.get(thread_id=tid, lastn=200, request_options=options)
            messages = getattr(response, 'messages', None) or []
        else:
            messages = []
    marker = message['metadata']['blink_message_id'] if message else None
    if message and not any((getattr(m, 'metadata', None) or {}).get('blink_message_id') == marker for m in messages):
        client.thread.add_messages(thread_id=tid, messages=[Message(
            role=message['role'], name=uid if message['role'] == 'user' else 'Assistant',
            content=message['content'], metadata=message['metadata'],
        )], request_options=options)
    if user is None:
        user = client.user.get(user_id=uid, request_options=options)
    metadata = deepcopy(getattr(user, 'metadata', None) or {})
    entry = deepcopy(payload['index_entry'])
    entries = list(metadata.get('conversations') or [])
    previous = next((e for e in entries if e.get('conversation_id') == entry['conversation_id']), {})
    if previous.get('title_source') == 'manual' and entry.get('title_source') != 'manual':
        entry.update(title=previous.get('title'), title_source='manual')
    entries = [e for e in entries if e.get('conversation_id') != entry['conversation_id']]
    entries.append(entry)
    metadata['conversations'] = sorted(entries, key=lambda e: e.get('updated_at', ''), reverse=True)[:100]
    if payload['profile'] is not None:
        metadata['profile'] = payload['profile']
    client.user.update(user_id=uid, metadata=metadata, request_options=options)


class ZepSyncWorker:
    def __init__(self, repository, client_factory):
        self.repository = repository
        self.client_factory = client_factory
        self.stop_event = Event()
        self.thread = None

    def run_once(self):
        job = self.repository.claim()
        if job is None:
            return False
        try:
            deliver(self.client_factory(), job['payload'])
        except Exception as error:
            # Never serialize provider exceptions, message bodies or account IDs.
            status = self.repository.finish(job, type(error).__name__)
            report = log.error if status == 'dead' else log.warning
            report('Zep outbox delivery deferred', extra={'error_type': type(error).__name__, 'sync_status': status})
        else:
            self.repository.finish(job)
        return True

    def _run(self):
        while not self.stop_event.is_set():
            try:
                busy = self.run_once()
                delay = 0.2 if busy else self.repository.next_delay()
            except Exception as error:
                log.warning('Zep outbox worker deferred', extra={'error_type': type(error).__name__})
                delay = 30
            # Local commits wake this process immediately. A bounded recovery
            # sweep also finds jobs left by a crashed process, without keeping
            # a free Neon compute awake with constant idle polling.
            _wake.wait(delay)
            _wake.clear()

    def start(self):
        if enabled() and self.thread is None:
            self.thread = Thread(target=self._run, name='zep-outbox', daemon=True)
            self.thread.start()

    def stop(self):
        self.stop_event.set()
        _wake.set()
        if self.thread is not None:
            self.thread.join(timeout=40)


def install_zep_sync(app):
    from core.lifespan import register_lifespan
    from database.postgres.connection import close_postgres_pool
    from database.postgres.repositories.chat_memory import chat_memory_repository
    from tools.getzep.zep_connection import get_zep_client
    worker = ZepSyncWorker(chat_memory_repository, get_zep_client)
    app.state.zep_sync_worker = worker
    def shutdown():
        worker.stop()
        close_postgres_pool()
    register_lifespan(app, startup=worker.start, shutdown=shutdown)
