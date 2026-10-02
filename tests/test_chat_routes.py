from app.api.routes.chat import ChatRouteDependencies, create_chat_router
from app.schemas.chat import ChatRequest, normalize_conversation_id


def test_chat_request_normalizes_identity_fields():
    request = ChatRequest(message="hello", session_id="guest", conversation_id="   ")
    assert request.uid == "guest"
    assert request.cid == "default"
    assert normalize_conversation_id(" abc ") == "abc"


def test_chat_router_preserves_operations():
    noop = lambda *args, **kwargs: None
    deps = ChatRouteDependencies(*([noop] * 11))
    router = create_chat_router(deps)
    operations = sorted(
        (method, route.path)
        for route in router.routes
        for method in (route.methods or set())
        if method not in {"HEAD", "OPTIONS"}
    )
    assert operations == [
        ("GET", "/api/chat/jobs/{request_id}"),
        ("POST", "/api/chat/message"),
        ("POST", "/api/chat/message/stream"),
        ("POST", "/api/v1/chat"),
        ("POST", "/api/v1/session/clear"),
    ]
