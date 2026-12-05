"""In-memory tracing only: no app, models, database, exporter network or sleeps."""
import socket
import os
import logging
import unittest
from unittest.mock import patch

from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import Status, StatusCode

from core import tracing
from core.trace_export import MetadataOnlyExporter


class TraceExportTest(unittest.TestCase):
    def setUp(self):
        self.network = patch.object(socket.socket, "connect", side_effect=AssertionError("offline only"))
        self.network.start()
        self.addCleanup(self.network.stop)
        self.memory = InMemorySpanExporter()
        self.provider = TracerProvider(resource=Resource({"service.name": "offline-test", "host.name": "private-host"}))
        self.provider.add_span_processor(SimpleSpanProcessor(MetadataOnlyExporter(self.memory)))
        self.tracer = self.provider.get_tracer("test")
        self.addCleanup(self.provider.shutdown)

    def test_stages_share_parent_and_preserve_measured_duration(self):
        with patch.object(tracing, "_TRACER", self.tracer):
            with self.tracer.start_as_current_span("parent") as parent:
                context = parent.get_span_context()
                self.assertEqual(tracing.current_span_fields()["trace_id"], format(context.trace_id, "032x"))
                tracing.record_completed_stage(pipeline="knowledge", stage="retrieval", status="ok", duration=2)
                tracing.record_completed_stage(pipeline="knowledge", stage="generation", status="ok", duration=9)
        stages = self.memory.get_finished_spans()[:2]
        for span, seconds in zip(stages, (2, 9)):
            self.assertEqual(span.context.trace_id, context.trace_id)
            self.assertEqual(span.parent.span_id, context.span_id)
            self.assertEqual(span.end_time - span.start_time, seconds * 1_000_000_000)
            self.assertEqual(span.attributes["blink.duration_ms"], seconds * 1000)

    def test_export_removes_payloads_but_keeps_status_and_timing(self):
        with self.tracer.start_as_current_span("GET https://private.invalid?token=secret") as span:
            span.set_attributes({"http.method": "GET", "http.status_code": 503,
                                 "url.full": "https://private.invalid?token=secret",
                                 "db.statement": "SELECT private_email FROM users",
                                 "http.request.header.authorization": "secret",
                                 "blink.request_id": "personal@example.invalid"})
            span.record_exception(ValueError("secret"))
            span.set_status(Status(StatusCode.ERROR, "secret"))
        result = self.memory.get_finished_spans()[0]
        self.assertEqual(result.name, "GET request")
        self.assertEqual(dict(result.attributes), {"http.method": "GET", "http.status_code": 503})
        self.assertEqual(result.status.status_code, StatusCode.ERROR)
        self.assertIsNone(result.status.description)
        self.assertFalse(result.events)
        self.assertNotIn("host.name", result.resource.attributes)

    def test_reused_intent_is_not_reported_as_error(self):
        with patch.object(tracing, "_TRACER", self.tracer):
            tracing.record_completed_stage(pipeline="knowledge", stage="intent_parse", status="reused", duration=0.001)
            tracing.record_completed_stage(pipeline="knowledge", stage="generation", status="error", duration=0.001)
        reused, failed = self.memory.get_finished_spans()
        self.assertEqual(reused.status.status_code, StatusCode.UNSET)
        self.assertEqual(failed.status.status_code, StatusCode.ERROR)

    def test_logtail_cannot_copy_unfiltered_extra_attributes(self):
        with patch.dict(os.environ, {"BETTER_STACK_LOG_SOURCE_TOKEN": ""}):
            from core import observability
        with patch.dict(os.environ, {"BETTER_STACK_LOG_SOURCE_TOKEN": "mock-token",
                                    "BETTER_STACK_LOG_INGESTING_HOST": "https://collector.invalid"}):
            with patch("logtail.LogtailHandler.emit") as emit:
                logger = observability.configure_logging()
                remote = next(h for h in logger.handlers if getattr(h, "_blink_better_stack_handler", False))
                try:
                    record = logging.LogRecord("blink.test", logging.WARNING, "private-path", 1, "safe message", (), None)
                    record.unknown = {"secret": "never-export"}
                    with self.tracer.start_as_current_span("parent") as span:
                        remote.emit(record)
                        safe = emit.call_args.args[0]
                        self.assertEqual(safe.span["trace_id"], format(span.get_span_context().trace_id, "032x"))
                    self.assertFalse(hasattr(safe, "unknown"))
                    self.assertNotIn("never-export", safe.getMessage())
                    self.assertEqual(safe.pathname, "")
                finally:
                    logger.removeHandler(remote)
                    remote.close()


if __name__ == "__main__":
    unittest.main()
