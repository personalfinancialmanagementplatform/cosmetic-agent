"""Focused offline mail/auth regression. No env, network, database or models."""
import importlib.abc
import os
from pathlib import Path
import signal
import socket
import sys
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ['PYTHON_DOTENV_DISABLED'] = '1'
def denied(*a, **k): raise AssertionError('External access prohibited')
socket.socket.connect = socket.socket.connect_ex = socket.create_connection = socket.getaddrinfo = denied
class BlockExternal(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'torch','tensorflow','transformers','sentence_transformers','psycopg','psycopg_pool','neo4j','openai','zep_cloud','dotenv'}:
            raise AssertionError('External SDK prohibited: ' + fullname)
sys.meta_path.insert(0, BlockExternal())
signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError('30s offline deadline')))
signal.alarm(30)

from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from uuid import UUID, uuid4
from fastapi import FastAPI
from scripts.offline_asgi import OfflineASGIClient
from database.postgres.repositories.password_auth import PostgresPasswordAuthRepository
from database.postgres.repositories.password_reset import PostgresPasswordResetRepository
from database.postgres.repositories.email_registration import PostgresEmailRegistrationRepository
from database.repositories.password_auth import PasswordAuthValidationError, UsernameUnavailableError
from database.repositories.password_reset import InvalidPasswordResetCodeError, PasswordResetUnavailableError, PasswordResetRateLimitedError, PasswordResetError
from database.repositories.email_registration import InvalidEmailRegistrationCodeError
from tools.auth.password_reset_mailer import RecordingPasswordResetMailer
from tools.auth.postgres_password_recovery import PostgresPasswordRecoveryService, PasswordRecoveryDeliveryError, PasswordRecoveryNotConfiguredError
from tools.auth.postgres_email_registration import PostgresEmailRegistrationService, EmailRegistrationDeliveryError
from app.api.routes import auth, email_registration, password_recovery

class FakeDatabase:
    """Transaction fake with explicit query coverage; unexpected SQL fails."""
    def __init__(self):
        self.user_id = uuid4(); self.challenge_id = uuid4()
        self.opens = 0; self.sql = []; self.fail_credentials = False; self.username_taken = False
        self.owner_available = True; self.recent = 0; self.registered = False
        self.state = {'challenge': None, 'password': None, 'revoked': False, 'users': 0}
    @contextmanager
    def connect(self):
        self.opens += 1; before = deepcopy(self.state)
        try: yield self
        except Exception:
            self.state = before
            raise
    def execute(self, sql, params=()):
        sql = ' '.join(sql.split()); self.sql.append((sql, params)); row = None
        if sql.startswith('SELECT pg_advisory'): pass
        elif sql.startswith('SELECT ue.user_id'):
            row = {'user_id': self.user_id, 'email':'member@example.test'} if self.owner_available else None
        elif sql.startswith('SELECT count(*)'): row = {'count': self.recent}
        elif sql.startswith('INSERT INTO password_reset_challenges') or sql.startswith('INSERT INTO email_registration_challenges'):
            self.challenge_id = params[0]
            self.state['challenge'] = {'id':params[0], 'user_id':self.user_id, 'email':'member@example.test', 'code_hash':params[2], 'max_attempts':params[3], 'expires_at':params[4], 'attempt_count':0, 'consumed_at':None}
        elif 'FROM password_reset_challenges WHERE id' in sql or 'FROM email_registration_challenges WHERE id' in sql: row = deepcopy(self.state['challenge'])
        elif sql.startswith('SELECT id FROM users'): row = {'id': self.user_id} if self.owner_available else None
        elif sql.startswith('SELECT 1 FROM usernames'): row = {'exists':1} if self.username_taken else None
        elif sql.startswith('SELECT 1 FROM user_emails'): row = {'exists':1} if self.registered else None
        elif sql.startswith('INSERT INTO users'): self.state['users'] += 1; row = {'id':self.user_id}
        elif sql.startswith('INSERT INTO usernames') or sql.startswith('INSERT INTO user_emails'): pass
        elif sql.startswith('INSERT INTO password_credentials'):
            if self.fail_credentials: raise RuntimeError('injected write failure')
            self.state['password'] = params[1]
        elif sql.startswith('UPDATE password_reset_challenges') or sql.startswith('UPDATE email_registration_challenges'):
            if 'attempt_count = attempt_count + 1' in sql: self.state['challenge']['attempt_count'] += 1
            else: self.state['challenge']['consumed_at'] = datetime.now(timezone.utc)
        elif sql.startswith('UPDATE auth_sessions'): self.state['revoked'] = True
        else: raise AssertionError('Unhandled SQL: ' + sql)
        return SimpleNamespace(fetchone=lambda: row)

class MailFlows(unittest.TestCase):
    def setUp(self):
        self.db=FakeDatabase(); self.mail=RecordingPasswordResetMailer()
        self.hasher=SimpleNamespace(hash=lambda password: 'fake-hash:'+password)
        self.reset=PostgresPasswordResetRepository(secret='offline-fixture-only-'*3, connection_factory=self.db.connect, password_hasher=self.hasher, code_factory=lambda:'123456')
        self.recovery=PostgresPasswordRecoveryService(repository=self.reset, mailer=self.mail)
        passwords=PostgresPasswordAuthRepository(connection_factory=self.db.connect,password_hasher=self.hasher)
        self.reg=PostgresEmailRegistrationRepository(secret='offline-fixture-only-'*3, connection_factory=self.db.connect, password_repository=passwords,code_factory=lambda:'123456')
        self.registration=PostgresEmailRegistrationService(repository=self.reg,mailer=self.mail)
    def issue(self): return self.recovery.request_member_code(user_id=str(self.db.user_id))
    def confirm(self, **changes):
        args=dict(user_id=str(self.db.user_id),challenge_id=str(self.db.challenge_id),code='123456',new_password='NewPassword123');args.update(changes)
        return self.recovery.confirm_member_code(**args)
    def test_member_request_uses_primary_verified_owner_and_shared_mailer(self):
        result=self.issue(); self.assertEqual(self.db.opens,1)
        self.assertEqual(result['masked_email'],'m***@example.test'); self.assertEqual(len(self.mail.messages),1)
        query=next(q for q,p in self.db.sql if q.startswith('SELECT ue.'))
        for text in ['ue.user_id = %s','ue.is_primary = true','ue.verified_at IS NOT NULL',"u.status = 'active'",'FOR UPDATE']: self.assertIn(text,query)
        self.assertNotEqual(self.db.state['challenge']['code_hash'],'123456')
    def test_reset_success_atomic_session_revocation_and_single_use(self):
        self.issue(); before=self.db.opens; self.assertEqual(self.confirm(),self.db.user_id)
        self.assertEqual(self.db.opens-before,1); self.assertTrue(self.db.state['revoked'])
        self.assertEqual(self.db.state['password'],'fake-hash:NewPassword123')
        with self.assertRaises(InvalidPasswordResetCodeError): self.confirm()
    def test_other_members_code_cannot_modify_or_consume(self):
        self.issue(); before=deepcopy(self.db.state)
        with self.assertRaises(InvalidPasswordResetCodeError): self.confirm(user_id=str(uuid4()))
        self.assertEqual(self.db.state,before)
    def test_wrong_code_persists_attempt_without_password_write(self):
        self.issue()
        with self.assertRaises(InvalidPasswordResetCodeError): self.confirm(code='999999')
        self.assertEqual(self.db.state['challenge']['attempt_count'],1)
        self.assertIsNone(self.db.state['password']); self.assertFalse(self.db.state['revoked'])
    def test_expired_and_exhausted_codes_rejected(self):
        self.issue()
        for change in [{'expires_at':datetime.now(timezone.utc)-timedelta(seconds=1)}, {'expires_at':datetime.now(timezone.utc)+timedelta(minutes=1),'attempt_count':5}]:
            self.db.state['challenge'].update(change)
            with self.assertRaises(InvalidPasswordResetCodeError): self.confirm()
        self.assertIsNone(self.db.state['password'])
    def test_write_failure_preserves_reset_code(self):
        self.issue(); before=deepcopy(self.db.state); self.db.fail_credentials=True
        with self.assertRaises(RuntimeError): self.confirm()
        self.assertEqual(self.db.state,before)
    def test_inactive_account_and_invalid_password_rejected(self):
        self.issue(); self.db.owner_available=False
        with self.assertRaises(InvalidPasswordResetCodeError): self.confirm()
        with self.assertRaises(PasswordAuthValidationError): self.confirm(new_password='short')
        self.assertIsNone(self.db.state['password'])
    def test_public_unknown_email_does_not_send_or_reveal_identity(self):
        self.db.owner_available=False
        self.assertIsInstance(self.recovery.request_code(email='unknown@example.test').request_id, UUID)
        self.assertEqual(self.mail.messages,[])
        with self.assertRaises(PasswordResetUnavailableError): self.issue()
    def test_send_limit_shared_and_delivery_failure_invalidates(self):
        self.db.recent=3
        with self.assertRaises(PasswordResetRateLimitedError): self.issue()
        self.assertEqual(self.mail.messages,[]); self.db.recent=0
        self.recovery._mailer=SimpleNamespace(send_code=Mock(side_effect=RuntimeError('offline mail failure')))
        with self.assertRaises(PasswordRecoveryDeliveryError): self.issue()
        self.assertIsNotNone(self.db.state['challenge']['consumed_at'])
    def test_registration_creates_verified_account_in_one_transaction(self):
        result=self.registration.request_code(email='member@example.test'); before=self.db.opens
        account=self.registration.confirm_code(request_id=result.request_id,code='123456',username='testmember',password='NewPassword123')
        self.assertEqual(account.user_id,self.db.user_id); self.assertEqual(self.db.opens-before,1)
        self.assertEqual(self.db.state['users'],1)
        self.assertTrue(any('INSERT INTO user_emails' in q and 'true, now()' in q for q,p in self.db.sql))
        with self.assertRaises(InvalidEmailRegistrationCodeError):
            self.registration.confirm_code(request_id=result.request_id,code='123456',username='testmember',password='NewPassword123')
    def test_registration_username_conflict_preserves_code_for_correction(self):
        result=self.registration.request_code(email='member@example.test'); self.db.username_taken=True
        with self.assertRaises(UsernameUnavailableError):
            self.registration.confirm_code(request_id=result.request_id,code='123456',username='testmember',password='NewPassword123')
        self.assertIsNone(self.db.state['challenge']['consumed_at']); self.assertEqual(self.db.state['users'],0)
    def test_registration_failed_write_rolls_back_account_and_code(self):
        result=self.registration.request_code(email='member@example.test'); self.db.fail_credentials=True
        with self.assertRaises(RuntimeError):
            self.registration.confirm_code(request_id=result.request_id,code='123456',username='testmember',password='NewPassword123')
        self.assertIsNone(self.db.state['challenge']['consumed_at']); self.assertEqual(self.db.state['users'],0)
    def test_existing_http_routes_use_shared_service_no_legacy_factory(self):
        issued=[]
        kwargs={key:RuntimeError for key in ['password_validation_error','password_already_set_error','account_not_found_error','invalid_credentials_error','login_rate_limited_error','password_not_set_error','password_auth_error']}
        auth.router.routes[:]=[r for r in auth.router.routes if not r.path.startswith('/api/auth/password/')]
        auth.register_password_management_routes(require_auth_session=lambda *a,**k:{'user_id':str(self.db.user_id),'username':'testmember'},password_auth_service_factory=denied,password_reset_service_factory=lambda:self.recovery,auth_session_service_factory=denied,issue_auth_session=lambda **k:issued.append(k),client_host=lambda r:'test',password_reset_not_configured_error=PasswordRecoveryNotConfiguredError,verified_email_required_error=PasswordResetUnavailableError,password_reset_rate_limited_error=PasswordResetRateLimitedError,invalid_password_reset_code_error=InvalidPasswordResetCodeError,password_reset_error=PasswordResetError,reset_password_validation_error=PasswordAuthValidationError,**kwargs)
        app=FastAPI();app.include_router(auth.router);client=OfflineASGIClient(app)
        response=client.post('/api/auth/password/reset/request');self.assertEqual(response.status_code,200)
        self.assertEqual(set(response.json()),{'ok','challenge_id','masked_email'})
        invalid=client.post('/api/auth/password/reset/confirm',json={'challenge_id':'invalid','code':'123456','new_password':'NewPassword123'})
        self.assertEqual(invalid.status_code,400)
        response=client.post('/api/auth/password/reset/confirm',json={'challenge_id':str(self.db.challenge_id),'code':'123456','new_password':'NewPassword123'})
        self.assertEqual(response.status_code,200);self.assertEqual(len(issued),1)
        self.assertEqual(response.json(),{'ok':True,'user_id':str(self.db.user_id),'username':'testmember'})
        self.assertEqual(issued[0]['user_id'],str(self.db.user_id))
    def test_registration_http_contract_and_session(self):
        issued=[]; email_registration.router.routes.clear()
        email_registration.register_email_registration_routes(service_factory=lambda:self.registration,issue_auth_session=lambda **k:issued.append(k))
        app=FastAPI();app.include_router(email_registration.router);client=OfflineASGIClient(app)
        response=client.post('/api/auth/password/register/request',json={'email':'member@example.test'})
        self.assertEqual(response.status_code,202)
        payload={'request_id':response.json()['request_id'],'username':'testmember','password':'NewPassword123','code':'999999'}
        self.assertEqual(client.post('/api/auth/password/register/confirm',json=payload).status_code,400)
        self.assertEqual(issued,[])
        payload['code']='123456';response=client.post('/api/auth/password/register/confirm',json=payload)
        self.assertEqual(response.status_code,200);self.assertEqual(len(issued),1)
        self.assertEqual(issued[0]['auth_method'],'password')
    def test_public_recovery_contract_still_works_and_revokes_sessions(self):
        issued=[];password_recovery.router.routes.clear()
        password_recovery.register_password_recovery_routes(recovery_service_factory=lambda:self.recovery,issue_auth_session=lambda **k:issued.append(k),invalid_code_error=InvalidPasswordResetCodeError,rate_limited_error=PasswordResetRateLimitedError,password_validation_error=PasswordAuthValidationError,recovery_error=PasswordResetError)
        app=FastAPI();app.include_router(password_recovery.router);client=OfflineASGIClient(app)
        response=client.post('/api/auth/password/recovery/request',json={'email':'member@example.test'})
        self.assertEqual(response.status_code,202)
        response=client.post('/api/auth/password/recovery/confirm',json={'request_id':response.json()['request_id'],'code':'123456','new_password':'NewPassword123'})
        self.assertEqual(response.status_code,200);self.assertTrue(self.db.state['revoked']);self.assertEqual(len(issued),1)

if __name__=='__main__': unittest.main(verbosity=2)
