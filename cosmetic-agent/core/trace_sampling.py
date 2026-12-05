"""Chat-specific sampling; descendants inherit one consistent trace decision."""
from opentelemetry.sdk.trace.sampling import ParentBased, Sampler, TraceIdRatioBased
from opentelemetry.trace import SpanKind

CHAT_MESSAGE_ROUTES = frozenset({"/api/chat/message", "/api/chat/message/stream"})


class ChatTraceSampler(Sampler):
    def __init__(self, default_rate: float, chat_rate: float):
        self.default = ParentBased(root=TraceIdRatioBased(default_rate))
        self.chat = TraceIdRatioBased(chat_rate)

    def should_sample(self, parent_context, trace_id, name, kind=None,
                      attributes=None, links=None, trace_state=None):
        attrs = attributes or {}
        route = attrs.get("http.route") or attrs.get("url.path") or attrs.get("http.target", "")
        route = str(route).split("?", 1)[0]
        # Apply the override at the inbound chat boundary only. Child/database/
        # exporter spans retain their parent decision, including an upstream
        # unsampled parent overridden by this server's explicit chat policy.
        sampler = self.chat if kind == SpanKind.SERVER and route in CHAT_MESSAGE_ROUTES else self.default
        return sampler.should_sample(parent_context, trace_id, name, kind, attributes, links, trace_state)

    def get_description(self):
        return f"ChatTraceSampler(chat={self.chat.rate}, other={self.default.get_description()})"
