#!/usr/bin/env python3
"""Prepare six reviewed A-only batches and recovery receipts, entirely offline.

Requires a fresh full-properties Aura export. Never connects to a database,
loads .env, mutates the original candidate, or updates existing/B-owned records.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import signal

import apply_reviewed_knowledge_patch as writer
import recover_reviewed_knowledge_patch as recovery

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / 'data/knowledge_graph/v1/knowledge_map.json'
CANDIDATE = ROOT / 'data/knowledge_audits/topic_a_enrichment_candidate_2026-12-01.json'
REVIEW = ROOT / 'data/knowledge_audits/topic_a_publication_evidence_review_2026-12-01.json'
OWNERSHIP = ROOT / 'data/knowledge_audits/topic_ownership_2026-12-01.json'
MAX_BYTES = 2 * 1024 * 1024
REVIEWER = 'AI evidence review: Codex official-source general-education review'
REVIEWED_AT = '2026-12-01'
SOURCE_REMAP = {'aad-acne-treatment': 'aad-acne-skin-care-tips-2026'}
NODE_FIELDS = {'id', 'type', 'name', 'aliases', 'description', 'short_label', 'name_en', 'source_ids'}
EDGE_FIELDS = {'id', 'source', 'target', 'relation', 'label', 'source_ids', 'evidence_reference', 'source_locator', 'scope_limits'}


def read_json(path):
    with Path(path).open('rb') as handle:
        raw = handle.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError('input exceeds 2 MiB cap')
    return json.loads(raw), hashlib.sha256(raw).hexdigest()


def load_inputs():
    result, hashes = {}, {}
    for name, path in [('baseline', BASELINE), ('candidate', CANDIDATE), ('review', REVIEW), ('ownership', OWNERSHIP)]:
        result[name], hashes[name] = read_json(path)
    return result, hashes


def _index(records, key='id'):
    if not isinstance(records, list) or any(not isinstance(r, dict) or not isinstance(r.get(key), str) or not r[key] for r in records):
        raise ValueError('invalid record array')
    index = {r[key]: r for r in records}
    if len(index) != len(records):
        raise ValueError('duplicate record identity')
    return index


def _export_state(rows):
    if not isinstance(rows, list) or not rows or len(rows) >= 4002:
        raise ValueError('nonempty bounded full export required')
    counts = {'node': 0, 'edge': 0}
    nodes, edges, elements = {}, [], set()
    for row in rows:
        if (not isinstance(row, dict) or row.get('kind') not in counts
                or not isinstance(row.get('record'), dict) or not isinstance(row.get('labels'), list)
                or not isinstance(row.get('element_id'), str) or not row['element_id']
                or row['element_id'] in elements):
            raise ValueError('full-properties export with unique element IDs required')
        elements.add(row['element_id']); counts[row['kind']] += 1
        record = row['record']
        if row['kind'] == 'node':
            node_id = record.get('id')
            if (not isinstance(node_id, str) or not node_id or node_id in nodes
                    or 'BlinkKGv1' not in row['labels']
                    or record.get('kg_id', node_id) not in ({node_id, 'evidence_source:' + str(node_id)} if 'EvidenceSource' in row['labels'] else {node_id})):
                raise ValueError('invalid or duplicate namespace node')
            nodes[node_id] = {'labels': sorted(row['labels']), 'properties': deepcopy(record), 'element_id': row['element_id']}
        else:
            edges.append(deepcopy(row))
    if max(counts.values()) >= 2001:
        raise ValueError('export reached completeness sentinel')
    triples, ids = set(), set()
    for row in edges:
        e = row['record']; triple = (e.get('source'), e.get('relation'), e.get('target'))
        edge_id = e.get('id') or e.get('kg_edge_id')
        if triple[0] not in nodes or triple[2] not in nodes or not isinstance(triple[1], str) or triple in triples:
            raise ValueError('orphan or duplicate semantic edge')
        if edge_id and edge_id in ids:
            raise ValueError('duplicate edge identity')
        triples.add(triple)
        if edge_id: ids.add(edge_id)
    return nodes, edges, triples, ids


def _scope_text(text):
    # Preserve substantive boundaries; remove superseded candidate workflow state.
    return (text.replace('維持 needs-review，reviewer 為 null', '本批由 AI 核實來源，非臨床批准')
            .replace('此關係維持待審核', '此關係限一般衛教用途')
            .replace('維持 needs-review', '本批限一般衛教用途')
            .replace('維持待審核，', '限一般衛教用途，'))


def _flat_record(original, fields, package):
    out = {k: deepcopy(v) for k, v in original.items() if k in fields}
    out['source_ids'] = [SOURCE_REMAP.get(s, s) for s in out['source_ids']]
    if 'scope_limits' in out:
        out['scope_limits'] = [_scope_text(x) for x in out['scope_limits']]
    out.update(owner='A', work_package=package, clinical_approval=False,
               review_scope='general-education', review_status='verified', publication_status='published')
    if 'relation' in out:
        out['evidence_status'] = 'verified'; out['user_visible'] = True
    return out


def build_release(rows, inputs, hashes, *, host, database='neo4j', scheme='neo4j+s', port=7687):
    base, candidate, review, ownership = (inputs[k] for k in ('baseline', 'candidate', 'review', 'ownership'))
    if (candidate['baseline_sha256'] != hashes['baseline'] or review['baseline_sha256'] != hashes['baseline']
            or ownership['baseline_sha256'] != hashes['baseline'] or review['candidate_sha256'] != hashes['candidate']):
        raise ValueError('candidate/review/ownership hash drift')
    if review.get('clinical_approval') is not False or review.get('reviewer') != 'Codex AI evidence review':
        raise ValueError('explicit nonclinical AI evidence review required')
    base_nodes = _index(base['nodes']); proposed = _index(candidate['proposed_nodes'])
    edge_reviews = _index(review['candidate_edge_reviews'], 'edge_id')
    node_reviews = _index(review['candidate_node_reviews'], 'node_id')
    missing_reviews = _index(review['missing_baseline_reference_reviews'], 'node_id')
    pending_reviews = _index(review['pending_reference_reviews'], 'node_id')
    edges = _index(candidate['proposed_edges'])
    if len(proposed) != 31 or len(edges) != 52 or set(edge_reviews) != set(edges) or set(node_reviews) != set(proposed):
        raise ValueError('review does not cover exact candidate')
    if any(r['decision'] not in {'supported-for-general-education', 'supported-after-source-correction'} for r in edge_reviews.values()):
        raise ValueError('unresolved edge review')
    if any(r['decision'] != 'supported-for-general-education' for r in node_reviews.values()):
        raise ValueError('unresolved node review')
    nodes, original_edges, triples, existing_edge_ids = _export_state(rows)
    original_nodes = deepcopy(nodes)
    owners = dict(ownership['node_owners'])
    if set(proposed) & (set(nodes) | set(base_nodes) | set(ownership['b_candidate_node_ids'])):
        raise ValueError('new candidate identity collision')
    for node in proposed.values():
        if node.get('owner') != 'A' or node.get('work_package') not in {'A1','A2','A3','A4','A5'}:
            raise ValueError('candidate is not A-owned')
        owners[node['id']] = 'A'
    missing = set(candidate['existing_node_ids']) - set(nodes)
    if len(missing) != 11 or missing != set(missing_reviews) or any(owners.get(i) != 'A' for i in missing):
        raise ValueError('expected exactly eleven missing A-owned references')
    for e in edges.values():
        if owners.get(e['source']) != 'A' or e['work_package'] not in {'A1','A2','A3','A4','A5'}:
            raise ValueError('cannot add a B-owned source edge')
        if e['id'] in existing_edge_ids or (e['source'], e['relation'], e['target']) in triples:
            raise ValueError('candidate edge already exists')

    catalog = {}
    def add_source(source):
        item = {k: source[k] for k in ('id', 'title', 'url')}
        old = catalog.get(item['id'])
        if old and old['url'].rstrip('/') != item['url'].rstrip('/'):
            raise ValueError('source identity collision')
        catalog.setdefault(item['id'], item)
    for source in candidate['sources']:
        add_source({**source, 'id': SOURCE_REMAP.get(source['id'], source['id'])})
    for node_id in sorted(missing):
        n = base_nodes[node_id]
        ids, urls, titles = (n.get(k, []) for k in ('source_ids', 'evidence_urls', 'evidence_titles'))
        if not ids or len(ids) != len(urls) or len(ids) != len(titles):
            raise ValueError('baseline source metadata is not one-to-one')
        for sid, url, title in zip(ids, urls, titles):
            add_source({'id':sid, 'url':url, 'title':title})

    missing_nodes = []
    for node_id in sorted(missing):
        n = _flat_record(base_nodes[node_id], NODE_FIELDS, 'A0')
        verdict = missing_reviews[node_id]
        n.update(deepcopy(verdict['recommended_changes']))
        for url in verdict['official_urls']:
            if not any(catalog[s]['url'].rstrip('/') == url.rstrip('/') for s in n['source_ids']):
                matching = sorted(s for s, val in catalog.items() if val['url'].rstrip('/') == url.rstrip('/'))
                if not matching: raise ValueError('baseline review source is unresolved')
                n['source_ids'].append(matching[0])
        missing_nodes.append(n)

    patches, receipts, batches = [], [], []
    for package in ['A0','A1','A2','A3','A4','A5']:
        new_nodes = missing_nodes if package == 'A0' else [_flat_record(n, NODE_FIELDS, package) for n in proposed.values() if n['work_package'] == package]
        new_edges = []
        for e in edges.values():
            if e['work_package'] != package: continue
            out = _flat_record(e, EDGE_FIELDS, package)
            out['source_ids'] = deepcopy(edge_reviews[e['id']]['source_ids'])
            if out['id'] == 'topic-a-open-comedones-caution-no-picking':
                out['source_locator'] += '; Acne: Signs and symptoms / Blackhead: squeezing warning'
            new_edges.append(out)
        new_ids = {n['id'] for n in new_nodes}
        reference_ids = {e[k] for e in new_edges for k in ('source','target')} - new_ids
        refs, source_ids = [], {s for r in new_nodes + new_edges for s in r['source_ids']}
        for node_id in sorted(reference_ids):
            if node_id not in nodes: raise ValueError('batch references an unavailable prior node')
            actual = nodes[node_id]['properties']; labels = nodes[node_id]['labels']
            typ = actual.get('entity_type') or actual.get('type')
            allowed = writer.REFERENCE_STRING_PROPERTIES | writer.REFERENCE_LIST_PROPERTIES
            expected = {k:deepcopy(v) for k,v in actual.items() if k in allowed}
            ref = {'id':node_id,'type':typ,'expected_properties':expected}
            if actual.get('review_status') == 'needs-review':
                verdict = pending_reviews.get(node_id)
                if not verdict or verdict.get('decision') != 'supported-as-reference-only' or verdict.get('existing_node_changes') is not False:
                    raise ValueError('pending reference lacks scoped evidence review')
                ref['reference_review'] = {
                    'scope':'patch-reference-only','reference_id':node_id,'reviewed_by':REVIEWER,'reviewed_at':REVIEWED_AT,
                    'source_ids':deepcopy(verdict['source_ids']), 'source_locator':verdict['source_locator'],
                    'evidence_reference':verdict['reference_statement_zh']+'；'+'；'.join(verdict['scope_limits']),
                    'expected_properties_sha256':writer.reference_properties_fingerprint(actual),
                    'expected_labels':deepcopy(labels),
                    'edge_ids':sorted(e['id'] for e in new_edges if node_id in (e['source'],e['target'])),
                }
                source_ids.update(verdict['source_ids'])
            writer.validate_reference_identity(ref, actual, labels)
            refs.append(ref)
        if source_ids - set(catalog): raise ValueError('batch contains unresolved source')
        patch = {'patch_id':f'kg-topic-a-release-20261201-{package.lower()}',
                 'review_status':'approved','reviewed_by':REVIEWER,'reviewed_at':REVIEWED_AT,
                 'review_scope':'general-education','clinical_approval':False,
                 'candidate_sha256':hashes['candidate'],'baseline_sha256':hashes['baseline'],
                 'evidence_review_sha256':hashes['review'],'owner':'A','work_package':package,
                 'sources':[deepcopy(catalog[s]) for s in sorted(source_ids)],
                 'nodes':sorted(new_nodes,key=lambda n:n['id']), 'edges':sorted(new_edges,key=lambda e:e['id']),
                 'existing_node_references':refs}
        summary = writer.validate(patch)
        for item in patch['nodes']+patch['edges']:
            if any(isinstance(v,dict) or (isinstance(v,list) and any(isinstance(x,(dict,list)) for x in v)) for v in item.values()):
                raise ValueError('persisted Neo4j properties must be flat')
        receipt = recovery.make_receipt(patch,host,database,scheme=scheme,port=port)
        patches.append(patch);receipts.append(receipt)
        for n in receipt['nodes']:
            if n['id'] in nodes: raise ValueError('refusing existing node update')
            nodes[n['id']] = {'labels':n['labels'],'properties':n['properties']}
        batches.append({'work_package':package,**summary,'patch_sha256':writer.patch_fingerprint(patch),
                        'patch_file':package+'.patch.json','recovery_receipt_file':package+'.recovery.json'})
    if any(nodes[i] != n for i,n in original_nodes.items()): raise ValueError('existing node changed in projection')
    if sum(len(p['nodes']) for p in patches) != 42 or sum(len(p['edges']) for p in patches) != 52:
        raise ValueError('release totals changed')
    projected = {
        'scope':'offline expected state; not proof of committed production data',
        'original_nodes':original_nodes,'original_edges':original_edges,
        'nodes':nodes,'new_edges':[e for receipt in receipts for e in receipt['edges']],
    }
    report = {'schema_version':1,'release_id':'topic-a-20261201','target':receipts[0]['target'],
              'reviewed_at':REVIEWED_AT,'reviewed_by':REVIEWER,'clinical_approval':False,
              'input_sha256':deepcopy(hashes),'new_node_count':42,'new_edge_count':52,
              'existing_nodes_modified':0,'b_nodes_modified':0,'database_writes':0,'model_requests':0,
              'production_import_complete':False,'batches':batches,
              'rollback_order':['A5','A4','A3','A2','A1','A0'],
              'projected_state_file':'projected-state.json'}
    return patches, receipts, report, projected


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('export',type=Path)
    parser.add_argument('--output-dir',type=Path,required=True,help='New directory; existing paths refused')
    parser.add_argument('--host',required=True,help='UI-verified Neo4j hostname, without credentials')
    parser.add_argument('--database',default='neo4j')
    parser.add_argument('--scheme',choices=['neo4j+s','bolt+s'],default='neo4j+s')
    parser.add_argument('--port',type=int,default=7687)
    args=parser.parse_args(argv)
    inputs,hashes=load_inputs(); rows,hashes['export']=read_json(args.export)
    patches,receipts,report,projected=build_release(rows,inputs,hashes,host=args.host,database=args.database,scheme=args.scheme,port=args.port)
    payloads={'release-report.json':report,'projected-state.json':projected}
    for p,r,b in zip(patches,receipts,report['batches']):
        payloads[b['patch_file']]=p;payloads[b['recovery_receipt_file']]=r
    encoded={name:json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n' for name,value in payloads.items()}
    if any(len(v.encode()) > MAX_BYTES for v in encoded.values()):raise ValueError('output exceeds 2 MiB cap')
    args.output_dir.mkdir(parents=True,exist_ok=False)
    for name,value in encoded.items():
        with (args.output_dir/name).open('x',encoding='utf-8') as handle:handle.write(value)
    print(json.dumps({'output_dir':str(args.output_dir),'batches':6,'new_nodes':42,'new_edges':52,'database_writes':0},ensure_ascii=False))
    return 0


if __name__=='__main__':
    signal.signal(signal.SIGALRM,lambda *_: (_ for _ in ()).throw(TimeoutError('offline preparation exceeded 10 seconds')))
    signal.alarm(10)
    try: raise SystemExit(main())
    finally: signal.alarm(0)
