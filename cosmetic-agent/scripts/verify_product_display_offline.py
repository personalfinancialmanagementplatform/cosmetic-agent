"""Bounded product-display checks; block network/model SDKs and skip .env."""
import importlib.abc
import os
from pathlib import Path
import signal
import socket
import sys
from types import ModuleType
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root));sys.dont_write_bytecode=True
os.environ.update(PYTEST_DISABLE_PLUGIN_AUTOLOAD='1', PYTHON_DOTENV_DISABLED='1', PRODUCT_COPY_USE_LLM='0', PRODUCT_INGREDIENT_EXTRACTOR='deterministic', OTEL_TRACING_ENABLED='0')
def forbidden(*a,**k): raise AssertionError('External access prohibited in offline regression')
socket.socket.connect=socket.socket.connect_ex=socket.create_connection=socket.getaddrinfo=forbidden
class Deny(importlib.abc.MetaPathFinder):
 def find_spec(self,fullname,path=None,target=None):
  if fullname.split('.')[0] in {'torch','tensorflow','transformers','sentence_transformers','psycopg','zep_cloud'}: raise AssertionError('Forbidden SDK: '+fullname)
sys.meta_path.insert(0,Deny())
for name in ['openai','neo4j','dotenv','core.observability']:
 m=ModuleType(name);sys.modules[name]=m
sys.modules['openai'].OpenAI=forbidden
sys.modules['neo4j'].GraphDatabase=type('GraphDatabase',(),{'driver':staticmethod(forbidden)})
sys.modules['dotenv'].load_dotenv=lambda *a,**k:None
sys.modules['core.observability'].observe_pipeline_stage=lambda *a,**k:None
signal.signal(signal.SIGALRM,lambda *_:(_ for _ in ()).throw(TimeoutError('30s offline deadline')));signal.alarm(30)
import pytest
selection = sys.argv[1:]
if selection and (len(selection) != 1 or not selection[0].startswith('test_') or not selection[0].replace('_', '').isalnum()):
 raise SystemExit('Pass at most one test function name')
target = str(root/'tests/test_product_display_offline.py') + ('::'+selection[0] if selection else '')
raise SystemExit(pytest.main(['-q','-p','no:cacheprovider','-c','/dev/null','--confcutdir='+str(root),target]))
