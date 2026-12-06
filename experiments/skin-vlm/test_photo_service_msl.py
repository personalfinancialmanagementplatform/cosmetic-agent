"""MSL (MedSigLIP twin) hand-off tests with local fake servers; no GPU, model, or private photos."""
import base64,contextlib,hashlib,http.client,io,json,tempfile,threading,time,unittest
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
import photo_service as service

TWIN={'status':'ok','source':'experimental_msl','face':{'severity':34.35,'refer':False},
    'regions':[{'id':'forehead','severity':20.0,'count':1.2,'visible':True}],'landmarks':None,
    'image':{'width':640,'height':480},'inference_seconds':.9}


class FakeEngine:
    def __init__(self):self.calls=0;self.status='needs_confirmation'
    def analyze_bytes(self,data,note=''):
        self.calls+=1;return dict(status=self.status,source='experimental_vlm',raw_output='private model output')
    def analyze(self,sample,note=''):
        self.calls+=1;return dict(status=self.status,source='experimental_vlm')


class FakeMSL(BaseHTTPRequestHandler):
    """Records what the photo service forwards; behaviour is set on the server object."""
    def log_message(self,*args):pass
    def do_POST(self):
        server=self.server
        body=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        server.bodies.append(body);server.qwen_lock_held.append(service.LOCK.locked())
        if server.mode=='slow':time.sleep(.6)
        status,payload={'wrapped':(200,{'twin':dict(TWIN,private_path='/tmp/x')}),'bare':(200,TWIN),
            'error':(500,{'error':'boom'}),'slow':(200,{'twin':TWIN})}.get(server.mode,(200,None))
        data=b'not json' if server.mode=='garbage' else json.dumps(payload).encode()
        try:
            self.send_response(status);self.send_header('Content-Type','application/json')
            self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
        except OSError:pass


class MSLHandOff(unittest.TestCase):
    def setUp(self):
        self.engine=FakeEngine()
        self.msl=ThreadingHTTPServer(('127.0.0.1',0),FakeMSL);self.msl.mode='wrapped';self.msl.bodies=[];self.msl.qwen_lock_held=[]
        self.msl.daemon_threads=True
        threading.Thread(target=self.msl.serve_forever,kwargs={'poll_interval':.01},daemon=True).start()
        self.patches=[patch.object(service,'ENGINE',self.engine),patch.object(service,'STATE',{'ready':True,'failed':False}),
            patch.object(service,'LOCK',threading.Lock()),patch.object(service,'MSL',('127.0.0.1',self.msl.server_address[1])),
            patch.object(service,'MSL_TIMEOUT',2.0)]
        for p in self.patches:p.start()
        self.server=service.PhotoHTTPServer(('127.0.0.1',0),max_connections=2,header_timeout=2,body_timeout=2)
        self.server.daemon_threads=False
        self.thread=threading.Thread(target=self.server.serve_forever,kwargs={'poll_interval':.01},daemon=True);self.thread.start()
        self.log=io.StringIO();self.redirect=contextlib.redirect_stdout(self.log);self.redirect.__enter__()
    def tearDown(self):
        self.redirect.__exit__(None,None,None)
        self.server.shutdown();self.server.server_close();self.thread.join(2)
        self.msl.shutdown();self.msl.server_close()
        for p in reversed(self.patches):p.stop()
    def raw_request(self,body):
        connection=http.client.HTTPConnection(*self.server.server_address,timeout=5)
        try:
            connection.request('POST','/analyze',json.dumps(body),{'Content-Type':'application/json'})
            response=connection.getresponse();return response.status,response.read()
        finally:connection.close()
    def request(self,body):
        status,data=self.raw_request(body);return status,json.loads(data)
    def upload(self,twin=True):
        body={'image_base64':base64.b64encode(b'public synthetic bytes').decode(),'note':'private user note'}
        if twin:body['twin']=True
        return body
    def assert_unavailable(self,result):
        self.assertEqual(result['twin'],{'status':'unavailable','source':'experimental_msl','face':None,'regions':[],'landmarks':None,'image':None})
        self.assertEqual(result['status'],'needs_confirmation');self.assertEqual(result['input_source'],'user_photo')

    def test_disabled_response_is_unchanged_and_msl_is_never_called(self):
        expected=json.dumps({'status':'needs_confirmation','source':'experimental_vlm','input_source':'user_photo'},ensure_ascii=False).encode()
        with patch.object(service,'MSL',None):
            for body in (self.upload(twin=True),self.upload(twin=False)):
                with self.subTest(body=sorted(body)):self.assertEqual(self.raw_request(body),(200,expected))
        for value in (None,'true',1):
            body=self.upload(twin=False)
            if value is not None:body['twin']=value
            with self.subTest(twin=value):self.assertEqual(self.raw_request(body),(200,expected),'Only twin: true requests MSL')
        self.assertEqual(self.msl.bodies,[]);self.assertNotIn('PHOTO_MSL',self.log.getvalue())

    def test_success_forwards_same_bytes_after_releasing_qwen_lock(self):
        for mode in ('wrapped','bare'):
            with self.subTest(mode=mode):
                self.msl.mode=mode;self.msl.bodies.clear()
                status,result=self.request(self.upload())
                self.assertEqual(status,200);self.assertEqual(result['twin'],TWIN)
                self.assertEqual(self.msl.bodies,[{'image_base64':self.upload()['image_base64']}],'Only the image, never the note')
                self.assertEqual(result['status'],'needs_confirmation');self.assertNotIn('raw_output',result)
        self.assertEqual(self.msl.qwen_lock_held,[False,False],'MSL must run after the Qwen GPU slot is released')
        self.assertNotIn('private user note',self.log.getvalue());self.assertNotIn(self.upload()['image_base64'],self.log.getvalue())
        self.assertIn('"outcome": "ok"',self.log.getvalue())

    def test_retake_and_invalid_model_output_still_run_msl(self):
        for qwen in ('needs_retake','invalid_model_output'):
            with self.subTest(qwen=qwen):
                self.engine.status=qwen;status,result=self.request(self.upload())
                self.assertEqual(status,200);self.assertEqual(result['status'],qwen);self.assertEqual(result['twin'],TWIN)

    def test_public_sample_sends_verified_server_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            sample=Path(directory)/'public_acne_ccby4.jpg';sample.write_bytes(b'public fixture bytes')
            digest=hashlib.sha256(sample.read_bytes()).hexdigest()
            with patch.object(service,'SAMPLE_PATH',sample),patch.object(service,'PUBLIC_SAMPLE_SHA256',digest):
                status,result=self.request({'sample':True,'twin':True})
                self.assertEqual(status,200);self.assertEqual(result['input_source'],'public_sample');self.assertEqual(result['twin'],TWIN)
                self.assertEqual(self.msl.bodies[-1],{'image_base64':base64.b64encode(b'public fixture bytes').decode()})
            with patch.object(service,'SAMPLE_PATH',sample),patch.object(service,'PUBLIC_SAMPLE_SHA256','0'*64):
                calls=len(self.msl.bodies);status,result=self.request({'sample':True,'twin':True})
                self.assertEqual(status,200);self.assertEqual(result['twin']['status'],'unavailable');self.assertEqual(len(self.msl.bodies),calls)

    def test_timeout_keeps_qwen_result(self):
        self.msl.mode='slow'
        with patch.object(service,'MSL_TIMEOUT',.2):
            start=time.monotonic();status,result=self.request(self.upload())
        self.assertEqual(status,200);self.assert_unavailable(result);self.assertLess(time.monotonic()-start,.55)
        self.assertIn('unavailable:TimeoutError',self.log.getvalue())

    def test_non_200_garbage_and_refused_connection_keep_qwen_result(self):
        for mode in ('error','garbage','null'):
            with self.subTest(mode=mode):
                self.msl.mode=mode;status,result=self.request(self.upload());self.assertEqual(status,200);self.assert_unavailable(result)
        self.assertIn('unavailable:http_500',self.log.getvalue())
        with patch.object(service,'MSL',('127.0.0.1',1)):
            status,result=self.request(self.upload())
        self.assertEqual(status,200);self.assert_unavailable(result)

    def test_qwen_errors_do_not_call_msl(self):
        self.assertEqual(self.request({'image_base64':'!invalid!'})[0],400)
        self.assertEqual(self.msl.bodies,[]);self.assertFalse(service.LOCK.locked())


class MSLConfiguration(unittest.TestCase):
    def test_only_loopback_origins_without_paths_enable_msl(self):
        self.assertEqual(service.msl_origin('http://127.0.0.1:8250'),('127.0.0.1',8250))
        self.assertEqual(service.msl_origin('http://127.0.0.1:8250/'),('127.0.0.1',8250))
        self.assertEqual(service.msl_origin('http://[::1]:8250'),('::1',8250))
        self.assertIsNone(service.msl_origin(''))
        for value in ['http://10.0.0.5:8250','http://localhost:8250','https://127.0.0.1:8250','http://127.0.0.1:8250/analyze',
                'http://127.0.0.1:8250?x=1','http://user:pw@127.0.0.1:8250','http://example.com:8250','http://127.0.0.1:99999',
                'http://127.0.0.1:8010','http://127.0.0.1:8025','127.0.0.1:8250']:
            with self.subTest(value=value),self.assertLogs(level='ERROR') as logs:
                self.assertIsNone(service.msl_origin(value))
                self.assertNotIn(value,'\n'.join(logs.output))

    def test_timeout_defaults_and_bounds(self):
        self.assertEqual(service.msl_timeout(''),20.0);self.assertEqual(service.msl_timeout('5'),5.0)
        for value in ['0','-1','61','abc','nan']:
            with self.subTest(value=value),self.assertLogs(level='ERROR'):self.assertEqual(service.msl_timeout(value),20.0)


if __name__=='__main__':unittest.main()
