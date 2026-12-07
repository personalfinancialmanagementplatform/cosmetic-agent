"""Regression of ranking, evidence persistence and history without providers."""
import ast
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import time
from types import SimpleNamespace
from uuid import UUID

import pytest
from agents.product import product_agent as agent
from agents.root.product_presentation import format_ranked_products
from app.services.mcp_registry import invoke_tool
from app.services.tool_call_budget import ManagedToolError, finalize_tool_budget
from schemas.intent import IntentParseResult, IntentType, ProductCategory

ROOT = Path(__file__).resolve().parents[1]
DATE = '2026-12-04T08:28:02.221360+00:00'


def request():
    return IntentParseResult(intent_type=IntentType.FIND_PRODUCT, product_category=ProductCategory.LOTION,
                             concern=['保濕'], budget_range='500', raw_query='推薦保濕乳液，預算500元以內')


def row(pid, name, **overrides):
    return dict(id=pid, name=name, brand='肌研', category='乳液', price=349, currency='TWD',
                score=.9, is_partner=True, ingredients_list=['Glycerin'],
                source_urls=['https://example.test/'+pid], price_source_url='https://example.test/'+pid,
                price_observed_at=DATE, **overrides)


@pytest.fixture
def run(monkeypatch):
    calls = []
    def forbidden(*args, **kwargs):
        raise AssertionError('Unexpected provider/query call')
    monkeypatch.setenv('PRODUCT_COPY_USE_LLM', '0')
    monkeypatch.setenv('PRODUCT_INGREDIENT_EXTRACTOR', 'deterministic')
    monkeypatch.setattr(agent, 'get_driver', forbidden)
    monkeypatch.setattr(agent._terra_client, 'complete', forbidden)
    monkeypatch.setattr(agent._embedding_client, 'embed_query', forbidden)
    monkeypatch.setattr(agent, '_enrich_partner_products', lambda *args: {'ingredients': [], 'warnings': [], 'product_suits': []})
    monkeypatch.setattr('tools.search.product_web_search.search_named_product', forbidden)
    def execute(rows, **kwargs):
        def search(*args, **kwargs):
            calls.append('search')
            return deepcopy(rows)
        monkeypatch.setattr(agent, 'product_search', search)
        before = len(calls)
        result = agent.run(request(), **kwargs)
        assert len(calls) == before + 1, 'No added lookups to fill deduped cards'
        return result
    return execute


def test_ranked_bilingual_duplicate_keeps_own_price_evidence_and_count(run):
    first = row('cosmed', 'Hada-Labo肌研 極潤保濕乳液140ml')
    duplicate = row('watsons', '肌研 極潤保濕乳液140ml')
    duplicate.update(score=.8, price=396, price_observed_at=None)
    other = row('senka', 'SENKA 專科 水潤保濕乳液')
    other.update(brand='專科', score=.7, price=299)
    source = [first, duplicate, other]
    before = deepcopy(source)
    result = run(source)
    # Preserve the existing budget-fit ranking: SENKA precedes the higher-price lotion.
    assert [p['id'] for p in result['products']] == ['senka', 'cosmed']
    selected = next(p for p in result['products'] if p['id'] == 'cosmed')
    assert selected['price'] == 349
    assert selected['price_observed_at'] == DATE
    assert selected['price_source_url'] == 'https://example.test/cosmed'
    assert source == before
    reply = format_ranked_products(result, {}, request(), clean_ingredient_display=lambda text, _: text)
    assert '先縮小到 2 款' in reply
    assert reply.count('### ') == 2
    if os.getenv('PRODUCT_DISPLAY_FIXTURE_OUTPUT'):
        Path(os.environ['PRODUCT_DISPLAY_FIXTURE_OUTPUT']).write_text(json.dumps({'reply': reply, 'products': result['products']}, ensure_ascii=False))


def test_distinct_functional_products_not_merged(run):
    rows = [row('moist', '肌研 極潤保濕乳液140ml'), row('bright', 'Hada-Labo肌研 白潤美白乳液140ml'),
            row('other', '別牌 極潤保濕乳液140ml')]
    rows[2]['brand'] = '別牌'
    assert len(run(rows)['products']) == 3


def test_unknown_price_date_not_borrowed_from_duplicate(run):
    first = row('first', '肌研 極潤保濕乳液140ml')
    first.pop('price_observed_at')
    second = row('second', 'Hada-Labo肌研 極潤保濕乳液140ml')
    second['score'] = .1
    result = run([first, second])
    assert [p['id'] for p in result['products']] == ['first']
    assert 'price_observed_at' not in result['products'][0]
    assert result['products'][0]['price_source_url'] == 'https://example.test/first'


def test_budget_and_incomplete_allergen_evidence_still_excluded(run):
    valid = row('valid', '有效保濕乳液')
    over = row('over', '超預算保濕乳液'); over['price'] = 501
    missing = row('missing', '缺價格保濕乳液'); missing['price'] = None
    assert [p['id'] for p in run([valid, over, missing])['products']] == ['valid']
    assert run([valid], disliked_ingredients=['香料'])['products'] == []


def selected_method(path, name, namespace):
    nodes = [n for n in ast.walk(ast.parse((ROOT/path).read_text())) if isinstance(n, ast.FunctionDef) and n.name == name]
    assert len(nodes) == 1
    nodes[0].decorator_list = []
    exec(compile(ast.fix_missing_locations(ast.Module(body=nodes, type_ignores=[])), str(path), 'exec'), namespace)
    return namespace[name]


def root_metadata(products):
    captured = {}
    result = {'reply': '合成回答', 'products': products, 'route': 'product_search', 'stage': 'dispatch'}
    ns = {'time': time, 'observe_pipeline_stage': lambda *a, **k: None, '_clean_internal_user_message': lambda s:s}
    # The extracted method uses the current pure gateway; handlers below remain fake.
    ns.update(invoke_tool=invoke_tool, ManagedToolError=ManagedToolError,
              finalize_tool_budget=finalize_tool_budget)
    process = selected_method('agents/root/orchestrator.py', 'process', ns)
    state = SimpleNamespace(active_flow='product_search', intent=None, history=[{'role': 'assistant', 'content': '合成回答'}])
    answers = []
    def generated(intent, raw, **kwargs):
        answers.append(kwargs)
        return 'GPT新回答'
    def finish(reply, metadata):
        assert reply == state.history[-1]['content'] == 'GPT新回答'
        captured.update(metadata)
    fake = SimpleNamespace(
        user_id='guest-offline', state=state, _compose_agent_reply=generated,
        _prepare_profile_context=lambda _:None, basic_profile={},
        user_analysis_bridge=SimpleNamespace(load=lambda **k:{}),
        title_service=SimpleNamespace(maybe_title_conversation=lambda **k:False), memory=object(),
        _log=lambda *a:None, _pending_profile_sync=None,
        _process_current_turn=lambda *a, **k: result,
        memory_service=SimpleNamespace(finish_turn=finish))
    assert process(fake, '合成問題') is result
    assert len(answers) == 1 and answers[0]['user_query'] == '合成問題'
    return captured


def test_root_persists_same_price_snapshot_in_existing_metadata():
    products = [row('fixture', '合成保濕乳液')]
    metadata = root_metadata(products)
    assert metadata['products'] == products
    assert metadata['products'][0]['price_observed_at'] == DATE
    assert root_metadata([])['products'] == []


def test_atomic_memory_snapshot_keeps_products_without_extra_sql():
    products = [row('fixture', '合成保濕乳液')]
    calls = []
    class Connection:
        def execute(self, sql, params):
            calls.append((sql, params))
            if len(calls) == 1:
                answer = {'id': 'conversation', 'zep_session_id': 'thread'}
            elif len(calls) == 2:
                answer = {'previous': None, 'sync_paused': False, 'history': [], 'index_entry': {}}
            else:
                answer = None
            return SimpleNamespace(fetchone=lambda:answer)
    @contextmanager
    def connection():
        yield Connection()
    ns = dict(deepcopy=deepcopy, datetime=datetime, timezone=timezone, UUID=UUID,
              hashlib=hashlib, json=json, postgres_connection=connection, postgres_jsonb=lambda v:v,
              PostgresConversationRepository=SimpleNamespace(thread_id=lambda *a:'thread'))
    append = selected_method('database/postgres/repositories/chat_memory.py', 'append', ns)
    stored = append(None, user_id='00000000-0000-0000-0000-000000000001', conversation_id='fixture',
                    request_id='one', role='assistant', content='合成回答', metadata=root_metadata(products),
                    profile={}, baseline=[], index_entry={})
    assert len(calls) == 3, 'Existing three statements only'
    assert stored['products'] == stored['metadata']['products'] == products
    assert calls[-1][1][5][-1]['products'] == products, 'Persisted snapshot must retain evidence'
    assert calls[-1][1][-1]['message']['products'] == products, 'Same atomic outbox snapshot'


@pytest.mark.parametrize('encoded', [False, True])
def test_legacy_history_restores_evidence_without_extra_fetch(encoded):
    products = [row('fixture', '合成保濕乳液')]
    ns = {'json': json}
    reader = selected_method('tools/getzep/zep_memory_adapter.py', '_read_list_metadata', ns)
    history = selected_method('tools/getzep/zep_memory_adapter.py', 'get_history', ns)
    calls = []
    def get(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(messages=[SimpleNamespace(role='assistant', content='合成回答',
            metadata={'products': json.dumps(products) if encoded else products}),
            SimpleNamespace(role='assistant', content='舊訊息', metadata={})])
    fake = SimpleNamespace(durable_sync=False, client=SimpleNamespace(thread=SimpleNamespace(get=get)),
                           thread_id='fixture', conversation_id='fixture', _read_list_metadata=reader)
    messages = history(fake)
    assert len(calls) == 1
    assert messages[0]['products'] == products
    assert messages[1]['products'] == [], 'Do not invent dates for old messages'
