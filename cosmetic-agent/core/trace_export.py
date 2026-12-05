"""Export timings and correlation IDs without URLs, SQL, or exception payloads."""
from __future__ import annotations

import re

from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export import SpanExporter
from opentelemetry.trace import Status


def sanitized_span(span: ReadableSpan) -> ReadableSpan:
    attributes = {}
    for key, value in (span.attributes or {}).items():
        if key in {"blink.duration_ms", "http.status_code", "http.response.status_code"}:
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                attributes[key] = value
        elif key in {"blink.pipeline", "blink.stage", "blink.status", "db.system", "db.system.name"}:
            if isinstance(value, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{0,79}", value):
                attributes[key] = value
        elif key in {"http.method", "http.request.method"}:
            if value in {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}:
                attributes[key] = value
    if "blink.pipeline" in attributes and "blink.stage" in attributes:
        name = f"blink.{attributes['blink.pipeline']}.{attributes['blink.stage']}"
    elif "http.request.method" in attributes or "http.method" in attributes:
        name = str(attributes.get("http.request.method", attributes.get("http.method"))) + " request"
    elif "db.system" in attributes or "db.system.name" in attributes:
        name = "database operation"
    else:
        name = "blink.operation"
    resource = Resource({key: value for key, value in span.resource.attributes.items()
                         if key in {"service.name", "service.version", "deployment.environment"}})
    return ReadableSpan(name=name, context=span.context, parent=span.parent,
                        resource=resource, attributes=attributes, events=(), links=(),
                        kind=span.kind, status=Status(span.status.status_code),
                        start_time=span.start_time, end_time=span.end_time,
                        instrumentation_scope=span.instrumentation_scope)


class MetadataOnlyExporter(SpanExporter):
    def __init__(self, delegate: SpanExporter):
        self.delegate = delegate

    def export(self, spans):
        return self.delegate.export(tuple(sanitized_span(span) for span in spans))

    def shutdown(self):
        return self.delegate.shutdown()

    def force_flush(self, timeout_millis=30000):
        return self.delegate.force_flush(timeout_millis)
