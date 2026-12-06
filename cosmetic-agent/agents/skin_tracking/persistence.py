"""Persist owner-bound skin drafts and confirmed-operation receipts."""
from datetime import date
from functools import wraps
from uuid import uuid4

from agents.skin_tracking.session_store import runtime_session_store, SkinSessionUnavailable

_CONFIRM = {"確認", "確定", "是", "對", "好", "ok", "yes", "confirm_yes"}


def prepare_pending_state(state):
    if not isinstance(state, dict):
        return state
    state = dict(state)
    if state.get("phase") == "confirm" and state.get("pending_action") not in {"update", "delete"}:
        state["confirmation_key"] = state.get("confirmation_key") or str(uuid4())
        state["confirmation_date"] = state.get("confirmation_date") or date.today().isoformat()
    elif state.get("phase") != "confirm":
        state["confirmation_key"] = state["confirmation_date"] = None
    return state


def persistent_service_send(function):
    @wraps(function)
    def wrapped(self, user_id, session_id, message):
        with self.sessions.guard(session_id, user_id):
            entry = self.sessions.get(session_id, user_id)
            if entry and entry.last_response.get("done") and message.strip().lower() in _CONFIRM:
                return dict(entry.last_response)
            if entry and self.sessions.persistent and entry.state:
                prepared = prepare_pending_state(entry.state)
                if prepared != entry.state:
                    self.sessions.put(session_id, user_id, prepared, entry.last_response)
            return function(self, user_id, session_id, message)
    return wrapped


def _root_identity(root):
    memory_user = getattr(getattr(root, "memory", None), "user_id", root.user_id)
    if str(memory_user) != str(root.user_id):
        raise SkinSessionUnavailable("skin session identity mismatch")
    return "root:" + str(root.conversation_id), str(root.user_id)


def restore_root_skin(root):
    store = runtime_session_store()
    if not store.persistent:
        return
    sid, uid = _root_identity(root)
    entry = store.get(sid, uid)
    if entry and entry.state:
        root.state.skin_session = entry.state
        root.state.is_waiting_skin_tracking = True
        root.state.active_flow = "skin_record"
    elif entry and entry.last_response.get("_completed"):
        # Allow an explicit repeated confirmation to reach the receipt path
        # after restart without fabricating a new editable draft.
        root.state.is_waiting_skin_tracking = True
        root.state.active_flow = "skin_record"


def clear_root_skin(root):
    store = runtime_session_store()
    if store.persistent:
        sid, uid = _root_identity(root)
        with store.guard(sid, uid):
            store.delete(sid, uid)


def persistent_root_skin(function):
    @wraps(function)
    def wrapped(self, user_input, action=None):
        store = runtime_session_store()
        if not store.persistent:
            return function(self, user_input, action)
        sid, uid = _root_identity(self)
        with store.guard(sid, uid):
            entry = store.get(sid, uid)
            if entry and entry.last_response.get("_completed") and (action == "record_confirm" or user_input.strip().lower() in _CONFIRM):
                self.state.skin_session = None
                self.state.is_waiting_skin_tracking = False
                if self.state.active_flow == "skin_record":
                    self.state.active_flow = "auto"
                return {k: v for k, v in entry.last_response.items() if k != "_completed"}
            if entry and entry.state:
                prepared = prepare_pending_state(entry.state)
                if prepared != entry.state:
                    store.put(sid, uid, prepared, entry.last_response)
                self.state.skin_session = prepared
            elif self.state.skin_session:
                # Adopt a pre-existing in-memory draft before executing any
                # confirmation, including sessions created before this upgrade.
                self.state.skin_session = prepare_pending_state(self.state.skin_session)
                store.put(sid, uid, self.state.skin_session, {"_completed": False})
            result = function(self, user_input, action)
            if result.get("stage") in {"skin_tracking_error", "skin_tracking_session_error"}:
                if entry and entry.state:
                    self.state.skin_session = entry.state
                    self.state.is_waiting_skin_tracking = True
                return result
            self.state.skin_session = prepare_pending_state(self.state.skin_session)
            store.put(sid, uid, self.state.skin_session or {},
                      dict(result, _completed=self.state.skin_session is None))
            return result
    return wrapped
