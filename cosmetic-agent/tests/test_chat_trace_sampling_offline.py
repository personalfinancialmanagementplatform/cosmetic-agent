"""No app startup, database, model import, network export, or real requests."""
import socket
import unittest
from unittest.mock import patch
from opentelemetry.trace import SpanKind, SpanContext, TraceFlags, NonRecordingSpan, set_span_in_context
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from core.trace_sampling import ChatTraceSampler

class ChatSamplingTest(unittest.TestCase):
    def setUp(self):
        guard=patch.object(socket.socket,'connect',side_effect=AssertionError('offline only'))
        guard.start();self.addCleanup(guard.stop)
        self.sampler=ChatTraceSampler(.1,1.)
        self.tid=(1<<128)-2
    def decision(self,path,kind=SpanKind.SERVER,parent=None,key='http.route'):
        return self.sampler.should_sample(parent,self.tid,'test',kind,{key:path}).decision.is_sampled()
    def test_both_chat_entrypoints_always_sample(self):
        for path in ('/api/chat/message','/api/chat/message/stream'):
            self.assertTrue(self.decision(path))
    def test_other_routes_keep_existing_rate_and_no_prefix_match(self):
        for path in ('/livez','/api/chat/history','/api/chat/message/stream-extra'):
            self.assertFalse(self.decision(path))
        self.assertFalse(self.decision('/api/chat/message',SpanKind.CLIENT))
    def test_supported_semantic_attributes_and_query_string(self):
        for key in ('http.route','url.path','http.target'):
            self.assertTrue(self.decision('/api/chat/message/stream?unused=1',key=key))
    def test_chat_overrides_unsampled_upstream_and_children_inherit(self):
        parent=set_span_in_context(NonRecordingSpan(SpanContext(self.tid,17,True,TraceFlags(0))))
        self.assertTrue(self.decision('/api/chat/message/stream',parent=parent))
        self.assertFalse(self.decision('/api/chat/history',parent=parent))
        memory=InMemorySpanExporter();provider=TracerProvider(sampler=self.sampler, resource=Resource({"service.name":"offline-test"}))
        provider.add_span_processor(SimpleSpanProcessor(memory))
        try:
            tracer=provider.get_tracer('offline')
            with tracer.start_as_current_span('chat',context=parent,kind=SpanKind.SERVER,attributes={'http.route':'/api/chat/message/stream'}) as span:
                with tracer.start_as_current_span('child') as child:
                    self.assertTrue(child.is_recording())
                    self.assertEqual(child.get_span_context().trace_id,span.get_span_context().trace_id)
            self.assertEqual(len(memory.get_finished_spans()),2)
        finally:provider.shutdown()
    def test_real_fastapi_invalid_body_is_sampled_without_handler_execution(self):
        from fastapi import FastAPI, Body
        from scripts.offline_asgi import OfflineASGIClient
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
        app=FastAPI();called=[]
        @app.post('/api/chat/message/stream')
        def chat(payload:dict=Body(...)):
            called.append(True);raise AssertionError('must never run')
        memory=InMemorySpanExporter();provider=TracerProvider(sampler=self.sampler, resource=Resource({"service.name":"offline-test"}))
        provider.add_span_processor(SimpleSpanProcessor(memory))
        FastAPIInstrumentor.instrument_app(app,tracer_provider=provider)
        try:
            with OfflineASGIClient(app) as client:
                response=client.post('/api/chat/message/stream',content='{',headers={'content-type':'application/json','traceparent':f'00-{self.tid:032x}-0000000000000011-00'})
            self.assertEqual(response.status_code,422);self.assertFalse(called)
            servers=[s for s in memory.get_finished_spans() if s.kind==SpanKind.SERVER]
            self.assertEqual(len(servers),1)
            self.assertEqual(servers[0].attributes['http.route'],'/api/chat/message/stream')
            self.assertTrue(servers[0].context.trace_flags.sampled)
        finally:provider.shutdown()

if __name__=='__main__':unittest.main()
