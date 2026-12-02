#!/usr/bin/env python3
"""Compare full Aura exports against the six A release receipts, offline only.

No connection, model, .env, or production data mutation is performed. The export
format must contain full properties, exact element IDs, and edge endpoints/type.
An offline file cannot prove where it came from: only an operator-attested real
Aura export may be marked as production readback; projections remain incomplete.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import json
import os
from pathlib import Path
import signal
import sys

import apply_reviewed_knowledge_patch as writer
import prepare_topic_a_release as preparation
import recover_reviewed_knowledge_patch as recovery
from render_reviewed_patch_cypher import property_map

# These modules define/import only plain Python classes and pure projections.
# No repository or semantic catalogue is instantiated and no embedder is used.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.repositories.knowledge_explorer_repository import KnowledgeExplorerRepository, serialize_curated_node
from app.repositories.reviewed_cloud_repository import reviewed_graph

PACKAGES = ('A0', 'A1', 'A2', 'A3', 'A4', 'A5')
EXPECTED_COUNTS = {'A0': (11, 0), 'A1': (9, 23), 'A2': (9, 11),
                   'A3': (6, 10), 'A4': (4, 5), 'A5': (3, 3)}
PROVENANCES = {'unattested', 'synthetic-projection', 'observed-aura-export'}


def _digest(value):
    return writer.patch_fingerprint(value)


def _state(rows):
    nodes, edge_rows, _, _ = preparation._export_state(rows)
    by_element = {}
    for row in rows:
        property_map(row['record'])
        labels = row['labels']
        if (len(labels) != len(set(labels)) or not all(isinstance(label, str) for label in labels)
                or (row['kind'] == 'edge' and labels)):
            raise ValueError('invalid or duplicate export labels')
        normalized = deepcopy(row)
        normalized['labels'] = sorted(labels)
        by_element[row['element_id']] = normalized
    return nodes, edge_rows, by_element


def _require_provenance(record, patch):
    sources = {source['id']: source for source in patch['sources']}
    ids = record.get('source_ids')
    if (not isinstance(ids, list) or not ids or len(ids) != len(set(ids))
            or any(source not in sources for source in ids)
            or record.get('evidence_urls') != [sources[source]['url'] for source in ids]
            or record.get('evidence_titles') != [sources[source]['title'] for source in ids]
            or record.get('knowledge_patch_id') != patch['patch_id']
            or record.get('knowledge_patch_sha256') != writer.patch_fingerprint(patch)):
        raise ValueError('persisted source IDs/URLs/titles or patch provenance mismatch')
    if (record.get('owner') != 'A' or record.get('work_package') != patch['work_package']
            or record.get('clinical_approval') is not False
            or record.get('review_scope') != 'general-education'):
        raise ValueError('persisted A ownership or nonclinical review scope mismatch')


def verify_release(before_rows, after_rows, patches, receipts, *, after_provenance='unattested'):
    if after_provenance not in PROVENANCES:
        raise ValueError('unsupported after-export provenance')
    before_nodes, before_edges, before_elements = _state(before_rows)
    after_nodes, after_edges, after_elements = _state(after_rows)
    if (len(before_nodes), len(before_edges)) != (49, 63):
        raise ValueError('expected the reviewed 49-node/63-edge pre-import namespace')
    if len(patches) != 6 or len(receipts) != 6:
        raise ValueError('six ordered A0 through A5 patches and receipts required')
    for element_id, before in before_elements.items():
        if element_id not in after_elements or _digest(before) != _digest(after_elements[element_id]):
            raise ValueError('an original element, properties, labels or direction changed')

    expected_new_nodes, expected_new_edges, patch_ids = {}, {}, set()
    reference_ids, scoped_reference_ids = set(), set()
    sources, batch_reports = {}, []
    target = None
    for package, patch, receipt in zip(PACKAGES, patches, receipts):
        writer.validate(patch)
        recovery.validate_receipt(receipt)
        if (receipt['patch'] != patch or patch.get('work_package') != package
                or patch.get('patch_id') != f'kg-topic-a-release-20261201-{package.lower()}'
                or patch.get('owner') != 'A' or patch.get('clinical_approval') is not False
                or patch.get('review_scope') != 'general-education'
                or (len(patch['nodes']), len(patch['edges'])) != EXPECTED_COUNTS[package]):
            raise ValueError('unexpected batch identity, counts, ownership or receipt')
        if target is None:
            target = receipt['target']
        elif target != receipt['target']:
            raise ValueError('mixed release targets')
        patch_ids.add(patch['patch_id'])
        for source in patch['sources']:
            if source['id'] in sources and sources[source['id']] != source:
                raise ValueError('source ID has inconsistent title or URL across batches')
            sources[source['id']] = source
        for ref in patch.get('existing_node_references', []):
            reference_ids.add(ref['id'])
            if 'reference_review' in ref:
                scoped_reference_ids.add(ref['id'])
            if ref['id'] not in after_nodes:
                raise ValueError('missing release reference')
            actual = after_nodes[ref['id']]
            writer.validate_reference_identity(ref, actual['properties'], actual['labels'])
        for expected in receipt['nodes']:
            node_id = expected['id']
            if node_id in before_nodes or node_id in expected_new_nodes:
                raise ValueError('new node overwrites an original or another batch')
            actual = after_nodes.get(node_id)
            if (actual is None or sorted(actual['labels']) != expected['labels']
                    or _digest(actual['properties']) != _digest(expected['properties'])):
                raise ValueError('new node does not match full receipt image')
            _require_provenance(actual['properties'], patch)
            expected_new_nodes[node_id] = expected
        for expected in receipt['edges']:
            edge_id = expected['id']
            if edge_id in expected_new_edges:
                raise ValueError('duplicate edge across release batches')
            actual_rows = [row for row in after_edges
                           if row['record'].get('kg_edge_id') == edge_id]
            if len(actual_rows) != 1:
                raise ValueError('missing or duplicate release edge')
            actual = actual_rows[0]['record']
            if (actual_rows[0]['element_id'] in before_elements
                    or _digest(actual) != _digest(expected['properties'])
                    or any(actual.get(key) != expected[key] for key in ('source', 'target', 'relation'))):
                raise ValueError('new edge properties, type or direction do not match receipt')
            _require_provenance(actual, patch)
            expected_new_edges[edge_id] = actual
        batch_reports.append({
            'work_package': package, 'patch_id': patch['patch_id'],
            'patch_sha256': receipt['patch_sha256'], 'receipt_sha256': receipt['receipt_sha256'],
            'new_nodes': len(patch['nodes']), 'new_edges': len(patch['edges']),
            'node_type_counts': dict(sorted(Counter(n['type'] for n in patch['nodes']).items())),
            'relation_counts': dict(sorted(Counter(e['relation'] for e in patch['edges']).items())),
        })
    if (len(expected_new_nodes), len(expected_new_edges)) != (42, 52):
        raise ValueError('release must contain exactly 42 new nodes and 52 new edges')
    if set(after_nodes) != set(before_nodes) | set(expected_new_nodes):
        raise ValueError('unexpected new or missing node')
    expected_new_element_ids = {after_nodes[node_id]['element_id'] for node_id in expected_new_nodes}
    expected_new_element_ids.update(row['element_id'] for row in after_edges
                                    if row['record'].get('kg_edge_id') in expected_new_edges)
    if set(after_elements) != set(before_elements) | expected_new_element_ids:
        raise ValueError('unexpected new, missing, or duplicate relationship')
    if (len(after_nodes), len(after_edges)) != (91, 115):
        raise ValueError('final namespace totals differ from expected 91 nodes / 115 edges')

    # The actual production reader projection must retain every new incident edge.
    # This invokes pure functions only; it never instantiates a repository/client.
    centers = sorted({edge[key] for edge in expected_new_edges.values() for key in ('source', 'target')})
    center_reports = []
    for center_id in centers:
        edge_rows = []
        for edge in expected_new_edges.values():
            if center_id not in (edge['source'], edge['target']):
                continue
            neighbor_id = edge['target'] if center_id == edge['source'] else edge['source']
            edge_rows.append({
                'neighbor_properties': after_nodes[neighbor_id]['properties'],
                'relation': edge['relation'], 'relation_properties': edge,
                'source_id': edge['source'], 'target_id': edge['target'],
            })
        graph = KnowledgeExplorerRepository._curated_graph(after_nodes[center_id]['properties'], edge_rows)
        visible = reviewed_graph(graph)
        expected_ids = {row['relation_properties']['kg_edge_id'] for row in edge_rows}
        if visible is None or {edge['id'] for edge in visible['edges']} != expected_ids:
            raise ValueError('a release edge is rejected by the actual public reader contract')
        neighbor_ids = {node['id'] for node in visible['nodes']} - {center_id}
        categories = Counter(serialize_curated_node(after_nodes[node_id]['properties'])['type']
                             for node_id in neighbor_ids)
        center_reports.append({
            'center_id': center_id, 'new_incident_edges': len(expected_ids),
            'new_edge_ids': sorted(expected_ids),
            'neighbor_type_counts': dict(sorted(categories.items())),
            'relation_counts': dict(sorted(Counter(edge['relation'] for edge in visible['edges']).items())),
        })
    return {
        'schema_version': 1, 'release_id': 'topic-a-20261201', 'status': 'verified',
        'scope': 'offline full-export readback comparison; not LLM or live website acceptance',
        'after_provenance': after_provenance,
        'production_import_complete': after_provenance == 'observed-aura-export',
        'provenance_limit': 'Export origin is an operator attestation; offline JSON cannot authenticate Aura.',
        'before_canonical_sha256': _digest(before_rows), 'after_canonical_sha256': _digest(after_rows),
        'source_catalog_sha256': _digest(sources), 'source_count': len(sources),
        'original_nodes_preserved': 49, 'original_edges_preserved': 63,
        'new_nodes_verified': 42, 'new_edges_verified': 52,
        'total_nodes': 91, 'total_edges': 115,
        'existing_nodes_modified': 0, 'existing_edges_modified': 0, 'b_nodes_modified': 0,
        'reference_ids': sorted(reference_ids), 'scoped_reference_ids': sorted(scoped_reference_ids),
        'patch_ids': sorted(patch_ids), 'batches': batch_reports, 'centers': center_reports,
        'public_reader_contract_verified': True, 'clinical_approval': False,
        'model_accuracy_verified': False, 'live_application_verified': False,
        'database_writes': 0, 'model_requests': 0,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('before_export', type=Path)
    parser.add_argument('after_export', type=Path)
    parser.add_argument('batches_directory', type=Path)
    parser.add_argument('--after-provenance', choices=sorted(PROVENANCES), default='unattested',
                        help='Use observed-aura-export only for an actually downloaded post-import Aura export')
    parser.add_argument('--output', type=Path, required=True, help='New report path; overwrite is refused')
    args = parser.parse_args(argv)
    before, before_hash = preparation.read_json(args.before_export)
    after, after_hash = preparation.read_json(args.after_export)
    patches, receipts = [], []
    for package in PACKAGES:
        patches.append(preparation.read_json(args.batches_directory / f'{package}.patch.json')[0])
        receipts.append(preparation.read_json(args.batches_directory / f'{package}.recovery.json')[0])
    manifest, manifest_hash = preparation.read_json(args.batches_directory / 'release-report.json')
    expected_batches = manifest.get('batches', [])
    if (manifest.get('input_sha256', {}).get('export') != before_hash
            or len(expected_batches) != 6
            or manifest.get('new_node_count') != 42 or manifest.get('new_edge_count') != 52
            or any(batch.get('work_package') != package
                   or batch.get('patch_sha256') != receipt['patch_sha256']
                   for package, batch, receipt in zip(PACKAGES, expected_batches, receipts))
            or any(receipt['target'] != manifest.get('target') for receipt in receipts)):
        raise ValueError('before export or batch receipts differ from the prepared release manifest')
    report = verify_release(before, after, patches, receipts, after_provenance=args.after_provenance)
    report['before_file_sha256'] = before_hash
    report['after_file_sha256'] = after_hash
    report['release_manifest_file_sha256'] = manifest_hash
    encoded = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
    if len(encoded.encode()) > recovery.MAX_BYTES:
        raise ValueError('report exceeds 2 MiB limit')
    with args.output.open('x', encoding='utf-8') as handle:
        handle.write(encoded)
        handle.flush()
        os.fsync(handle.fileno())
    print(json.dumps({key: report[key] for key in (
        'status', 'new_nodes_verified', 'new_edges_verified', 'production_import_complete',
        'existing_nodes_modified', 'database_writes', 'model_requests',
    )}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError('offline readback verification exceeded 10 seconds')))
    signal.alarm(10)
    try:
        raise SystemExit(main())
    finally:
        signal.alarm(0)
