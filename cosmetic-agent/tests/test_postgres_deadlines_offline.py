"""Real selector + simulated driver/pool failures, with all network blocked."""
import importlib.abc
import asyncio
import httpx
import os
from pathlib import Path
import signal
import socket
import sys
import unittest
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
os.environ['PYTHON_DOTENV_DISABLED']='1'
def forbidden(*a,**k):raise AssertionError('External access forbidden')
socket.socket.connect=socket.socket.connect_ex=socket.create_connection=socket.getaddrinfo=forbidden
class BlockExternal(importlib.abc.MetaPathFinder):
 def find_spec(self,fullname,path=None,target=None):
  if fullname.split('.')[0] in {'openai','neo4j','torch','transformers','sentence_transformers','zep_cloud','dotenv'}:raise AssertionError('External SDK forbidden: '+fullname)
sys.meta_path.insert(0,BlockExternal())
signal.signal(signal.SIGALRM,lambda *_:(_ for _ in ()).throw(TimeoutError('20s offline test ceiling')));signal.alarm(20)

from psycopg import OperationalError, ProgrammingError
from psycopg_pool import ConnectionPool, PoolTimeout
from psycopg.pq import TransactionStatus
from database.postgres.bounded_connection import BoundedConnection,PostgresIOTimeout
from database.postgres import connection as module
from fastapi import FastAPI
from app.api.database_errors import register_database_error_handlers

class ProbeConnection:
 def __init__(self, broken=False):
  self.autocommit=False;self.closed=False;self.io_timeout_seconds=8;self.broken=broken;self.calls=[]
 def execute(self,sql):
  self.calls.append((sql,self.autocommit,self.io_timeout_seconds))
  if self.broken:raise OperationalError('synthetic dead socket')
 def close(self):self.closed=True

class Deadlines(unittest.TestCase):
 def wire(self):
  reader,writer=os.pipe();self.addCleanup(os.close,reader);self.addCleanup(os.close,writer)
  conn=SimpleNamespace(pgconn=SimpleNamespace(socket=reader),io_timeout_seconds=.025,closed=False)
  conn.close=lambda:setattr(conn,'closed',True)
  return conn,writer
 def test_silent_socket_times_out_without_waiting_for_tcp(self):
  conn,_=self.wire();resumed=[]
  def stalled():
   while True:resumed.append((yield 1))
  gen=stalled()
  with self.assertRaises(PostgresIOTimeout):BoundedConnection.wait(conn,gen,interval=.005)
  self.assertTrue(conn.closed);self.assertIsNone(gen.gi_frame)
  self.assertTrue(resumed);self.assertTrue(all(x==0 for x in resumed))
 def test_readable_socket_returns_exact_driver_result(self):
  conn,writer=self.wire();os.write(writer,b'x')
  sentinel=object()
  def ready():
   event=yield 1
   self.assertEqual(event,1)
   return sentinel
  self.assertIs(BoundedConnection.wait(conn,ready()),sentinel);self.assertFalse(conn.closed)
 def test_timeout_during_commit_has_no_replay_or_cancel_network_call(self):
  conn,_=self.wire();starts=[]
  def commit_ack():
   starts.append('commit_sent')
   while True:yield 1
  with self.assertRaises(PostgresIOTimeout):BoundedConnection.wait(conn,commit_ack(),interval=.005)
  self.assertEqual(starts,['commit_sent']);self.assertTrue(conn.closed)
 def test_immediate_driver_result_does_not_need_selector_readiness(self):
  conn,_=self.wire()
  def completed():
   if False:yield 1
   return 42
  self.assertEqual(BoundedConnection.wait(conn,completed()),42)
 def test_server_sql_error_preserved_for_normal_rollback(self):
  conn,_=self.wire();error=ProgrammingError('synthetic server SQL error')
  def failed():
   if False:yield 1
   raise error
  with self.assertRaises(ProgrammingError) as caught:BoundedConnection.wait(conn,failed())
  self.assertIs(caught.exception,error);self.assertFalse(conn.closed)
 def test_interrupt_discards_connection_without_extra_cancel_query(self):
  conn,_=self.wire()
  def interrupted():
   if False:yield 1
   raise KeyboardInterrupt()
  with self.assertRaises(KeyboardInterrupt):BoundedConnection.wait(conn,interrupted())
  self.assertTrue(conn.closed)
 def test_probe_restores_mode_and_has_shorter_deadline(self):
  conn=ProbeConnection();module._check_connection(conn)
  self.assertEqual(conn.calls,[('',True,2.0)]);self.assertFalse(conn.autocommit)
  self.assertEqual(conn.io_timeout_seconds,8);self.assertFalse(conn.closed)
 def test_failed_probe_is_discarded_before_business_code(self):
  stale,healthy=ProbeConnection(True),ProbeConnection()
  pool=ConnectionPool(open=False,min_size=0,max_size=1,check=module._check_connection)
  with patch.object(pool,'_getconn_unchecked',side_effect=[stale,healthy]),patch.object(pool,'_putconn') as put,patch('psycopg_pool.pool.sleep'):
   import time
   chosen=pool._getconn_with_check_loop(time.monotonic()+5)
  self.assertIs(chosen,healthy);self.assertTrue(stale.closed)
  self.assertEqual(stale.calls,[('',True,2.0)])
  put.assert_called_once_with(stale,from_getconn=True)
 def test_existing_pool_is_reused_and_uses_bounded_class(self):
  fake=Mock()
  with patch.object(module,'_pool',None),patch.dict(os.environ,{'DATABASE_URL':'postgresql://offline.invalid/fixture'}),patch('psycopg_pool.ConnectionPool',return_value=fake) as factory:
   self.assertIs(module._connection_pool(),fake);self.assertIs(module._connection_pool(),fake)
   self.assertEqual(factory.call_count,1)
   kwargs=factory.call_args.kwargs
   self.assertIs(kwargs['connection_class'],BoundedConnection);self.assertIs(kwargs['check'],module._check_connection)
   self.assertEqual(kwargs['timeout'],5);self.assertEqual(kwargs['kwargs']['connect_timeout'],5)
   self.assertNotIn('options',kwargs['kwargs']) # Neon pooled endpoints reject these startup options.
   fake.open.assert_called_once_with(wait=False)
 def test_transaction_limits_are_local_and_autocommit_semantics_unchanged(self):
  for autocommit in (False,True):
   with self.subTest(autocommit=autocommit):
    conn=SimpleNamespace(autocommit=False,closed=False,info=SimpleNamespace(transaction_status=TransactionStatus.IDLE),execute=Mock(),commit=Mock(),rollback=Mock())
    @contextmanager
    def borrow():yield conn
    with patch.object(module,'_borrow_connection',borrow),patch.object(module,'_record_stage'):
     with module.postgres_connection(autocommit=autocommit):self.assertEqual(conn.autocommit,autocommit)
    self.assertEqual(conn.execute.call_count,0 if autocommit else 1)
    if not autocommit:
     sql=conn.execute.call_args.args[0]
     self.assertIn("SET LOCAL statement_timeout = '5s'",sql)
     self.assertIn("SET LOCAL lock_timeout = '2s'",sql)
     self.assertIs(conn.execute.call_args.kwargs['prepare'],False)
    self.assertFalse(conn.autocommit);conn.commit.assert_called_once()
 def test_database_failures_return_safe_503_with_no_retry(self):
  for error in (OperationalError('secret fixture connection string'),PostgresIOTimeout('fixture timeout'),PoolTimeout('fixture pool timeout')):
   with self.subTest(error=type(error).__name__):
    app=FastAPI();register_database_error_handlers(app);calls=[]
    @app.post('/fixture')
    async def fixture():calls.append(1);raise error
    async def request():
     async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://offline.test') as client:
      return await client.post('/fixture')
    response=asyncio.run(request())
    self.assertEqual(response.status_code,503);self.assertEqual(calls,[1])
    self.assertEqual(response.json(),{'detail':'資料庫暫時無法使用，請稍後再試'})
    self.assertEqual(response.headers['cache-control'],'no-store')

if __name__=='__main__':unittest.main(verbosity=2)
