"""Persist only skin workflow state, scoped to authenticated owner/conversation."""
from functools import wraps
from agents.skin_tracking.session_store import runtime_session_store

CONFIRM = {"確認", "確定", "是", "對", "好", "ok", "yes", "confirm_yes"}


def persistent_service_send(function):
    @wraps(function)
    def wrapped(self, user_id, session_id, message):
        with self.sessions.guard(session_id, user_id):
            entry = self.sessions.get(session_id, user_id)
            if entry and entry.last_response.get("done") and message.strip().lower() in CONFIRM:
                return dict(entry.last_response)
            return function(self, user_id, session_id, message)
    return wrapped


def _identity(root):
    return "root:" + str(root.conversation_id), str(root.user_id)


def restore_root_skin(root):
    store = runtime_session_store()
    # Unit tests without configured Redis keep their existing injected state.
    if not store.persistent:
        return
    sid, uid = _identity(root)
    entry = store.get(sid, uid)
    root.state.skin_session = entry.state if entry and entry.state else None
    root.state.is_waiting_skin_tracking = bool(root.state.skin_session)
    if root.state.skin_session:
        root.state.active_flow = "skin_record"


def clear_root_skin(root):
    store = runtime_session_store()
    if store.persistent:
        store.delete(*_identity(root))


def persistent_root_skin(function):
    @wraps(function)
    def wrapped(self, user_input, action=None):
        store = runtime_session_store()
        if not store.persistent:
            return function(self, user_input, action)
        sid, uid = _identity(self)
        with store.guard(sid, uid):
            entry = store.get(sid, uid)
            if entry and entry.last_response.get("_completed") and (action == "record_confirm" or user_input.strip().lower() in CONFIRM):
                return {k: v for k, v in entry.last_response.items() if k != "_completed"}
            self.state.skin_session = entry.state if entry and entry.state else None
            result = function(self, user_input, action)
            response = dict(result, _completed=self.state.skin_session is None)
            store.put(sid, uid, self.state.skin_session or {}, response)
            return result
    return wrapped
