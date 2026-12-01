#!/usr/bin/env python3
"""One bounded recovery rehearsal against a disposable CI-only Neo4j service.

This file deliberately avoids pytest's collection pattern. It never reads .env,
medical graph data, or model code. Local execution and non-fixture DBs are refused.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import signal
import sys

URI = "bolt://127.0.0.1:17687"
DATABASE = "neo4j"
ACKNOWLEDGEMENT = "disposable-knowledge-recovery-fixture"
FIXTURE_PASSWORD = "disposable-recovery-only"


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def guarded_config(acknowledgement):
    if os.environ.get("CI") != "true" or acknowledgement != ACKNOWLEDGEMENT:
        raise RuntimeError("rehearsal requires CI=true and explicit disposable-fixture acknowledgement")
    config = {key: os.environ.get(key, "")
              for key in ("NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD", "NEO4J_DATABASE")}
    if (config["NEO4J_URI"] != URI or config["NEO4J_DATABASE"] != DATABASE
            or config["NEO4J_USER"] != "neo4j" or config["NEO4J_PASSWORD"] != FIXTURE_PASSWORD):
        raise RuntimeError("rehearsal accepts only its exact loopback URI, database, and synthetic credentials")
    return config


def synthetic_patch(suffix):
    source_id = "fixture-evidence"
    return {
        "patch_id": f"ci-recovery-{suffix}",
        "review_status": "approved",
        "reviewed_by": "synthetic-ci-fixture-not-clinical-review",
        "reviewed_at": "2026-12-01",
        "sources": [{"id": source_id, "title": "Synthetic fixture only",
                     "url": "https://example.test/synthetic-recovery-fixture"}],
        "nodes": [
            {"id": f"fixture-new-symptom-{suffix}", "type": "Symptom", "name": "Synthetic symptom",
             "description": "Synthetic fixture description", "aliases": ["Fixture alias"],
             "source_ids": [source_id]},
            {"id": f"fixture-new-warning-{suffix}", "type": "SafetyWarning", "name": "Synthetic warning",
             "source_ids": [source_id]},
        ],
        "existing_node_references": [{
            "id": "fixture-existing-concern", "type": "SkinConcern",
            "expected_properties": {"name": "Existing synthetic concern", "review_status": "verified",
                                    "publication_status": "published", "aliases": ["Existing fixture alias"]},
        }],
        "edges": [
            {"id": f"fixture-symptom-edge-{suffix}", "source": "fixture-existing-concern",
             "target": f"fixture-new-symptom-{suffix}", "relation": "HAS_SYMPTOM",
             "source_ids": [source_id], "evidence_status": "verified",
             "source_locator": "Synthetic fixture paragraph", "evidence_reference": "Synthetic relation"},
            {"id": f"fixture-warning-edge-{suffix}", "source": "fixture-existing-concern",
             "target": f"fixture-new-warning-{suffix}", "relation": "REQUIRES_CAUTION",
             "source_ids": [source_id], "evidence_status": "verified",
             "source_locator": "Synthetic fixture paragraph", "evidence_reference": "Synthetic relation"},
        ],
    }


def snapshot(driver):
    """Capture all fixture records, including labels, properties, and exact endpoints."""
    with driver.session(database=DATABASE) as session:
        with session.begin_transaction(timeout=5) as tx:
            nodes = [record.data() for record in tx.run(
                "MATCH (n) RETURN elementId(n) AS element_id, labels(n) AS labels, properties(n) AS properties")]
            edges = [record.data() for record in tx.run(
                "MATCH (s)-[r]->(t) RETURN elementId(r) AS element_id, elementId(s) AS source, "
                "elementId(t) AS target, type(r) AS type, properties(r) AS properties")]
            tx.commit()
    for node in nodes:
        node["labels"].sort()
    return {"nodes": sorted(nodes, key=lambda row: row["element_id"]),
            "edges": sorted(edges, key=lambda row: row["element_id"])}


def write(driver, query, **parameters):
    with driver.session(database=DATABASE) as session:
        with session.begin_transaction(timeout=5) as tx:
            tx.run(query, **parameters).consume()
            tx.commit()


def require_existing_preserved(current, original):
    for kind in ("nodes", "edges"):
        actual = {record["element_id"]: record for record in current[kind]}
        require(all(actual.get(record["element_id"]) == record for record in original[kind]),
                f"existing fixture {kind} were changed or removed")


def require_refused_without_changes(recovery, receipt, config, driver, expected, reason):
    try:
        recovery.recover(receipt, config, execute=True)
    except ValueError as error:
        require(reason in str(error), "recovery failed for an unrelated reason")
    else:
        raise AssertionError("unsafe recovery unexpectedly succeeded")
    require(snapshot(driver) == expected, "refused recovery changed fixture records")


def rehearse(config):
    # Imports happen only after the guard; nothing in this harness loads model code.
    root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(root))
    sys.path.insert(0, str(root / "scripts"))
    import apply_reviewed_knowledge_patch as writer
    import recover_reviewed_knowledge_patch as recovery
    from neo4j import GraphDatabase

    # Explicit transactions throughout: no execute_write/read retry loops.
    os.environ["NEO4J_MAX_POOL_SIZE"] = "1"
    os.environ["NEO4J_ACQUISITION_TIMEOUT_SECONDS"] = "5"
    with GraphDatabase.driver(URI, auth=(config["NEO4J_USER"], config["NEO4J_PASSWORD"]),
                              max_connection_pool_size=1, connection_timeout=5,
                              connection_acquisition_timeout=5, max_transaction_retry_time=0) as driver:
        require(snapshot(driver) == {"nodes": [], "edges": []},
                "disposable database is not empty; refusing to change any pre-existing data")
        write(driver, """
            CREATE (c:BlinkKGv1:SkinConcern {
                id:'fixture-existing-concern', kg_id:'fixture-existing-concern', type:'SkinConcern',
                entity_type:'SkinConcern', name:'Existing synthetic concern', review_status:'verified',
                publication_status:'published', aliases:['Existing fixture alias'],
                description:'Existing property must survive recovery'})
            CREATE (n:BlinkKGv1:CareNeed {id:'fixture-existing-need', name:'Existing fixture need'})
            CREATE (x:FixtureExternal {id:'fixture-external', marker:'outside BlinkKGv1 namespace'})
            CREATE (c)-[:FIXTURE_EXISTING {id:'fixture-existing-edge', marker:'preserve'}]->(n)
        """)
        original = snapshot(driver)

        data = synthetic_patch("committed")
        receipt = recovery.make_receipt(data, "127.0.0.1", DATABASE, port=17687, scheme="bolt")
        writer.apply(data)
        committed = snapshot(driver)
        require(len(committed["nodes"]) == len(original["nodes"]) + 2, "writer did not commit two fixture nodes")
        require(len(committed["edges"]) == len(original["edges"]) + 2, "writer did not commit two fixture edges")
        require_existing_preserved(committed, original)
        require(recovery.recover(receipt, config, execute=False)["state"] == "ready", "dry recovery is not ready")
        require(snapshot(driver) == committed, "dry recovery changed committed data")
        require(recovery.recover(receipt, config, execute=True)["state"] == "recovered", "recovery did not complete")
        require(snapshot(driver) == original, "committed recovery did not restore the exact original graph")
        require(recovery.recover(receipt, config, execute=True)["state"] == "absent", "repeat recovery is not idempotent")
        require(snapshot(driver) == original, "absent recovery changed existing records")

        data = synthetic_patch("modified")
        receipt = recovery.make_receipt(data, "127.0.0.1", DATABASE, port=17687, scheme="bolt")
        writer.apply(data)
        require(recovery.recover(receipt, config, execute=False)["state"] == "ready", "property fixture is not ready")
        write(driver, "MATCH (n:BlinkKGv1 {id:$id}) SET n.description=$description",
              id=data["nodes"][0]["id"], description="Changed by a later synthetic operation")
        modified = snapshot(driver)
        require_refused_without_changes(recovery, receipt, config, driver, modified, "properties changed")
        require_existing_preserved(modified, original)

        data = synthetic_patch("foreign-edge")
        receipt = recovery.make_receipt(data, "127.0.0.1", DATABASE, port=17687, scheme="bolt")
        writer.apply(data)
        require(recovery.recover(receipt, config, execute=False)["state"] == "ready", "foreign-edge fixture is not ready")
        write(driver, "MATCH (x:FixtureExternal {id:'fixture-external'}), (n:BlinkKGv1 {id:$id}) "
              "CREATE (x)-[:FIXTURE_FOREIGN {id:'foreign-edge', marker:'must not be deleted'}]->(n)",
              id=data["nodes"][0]["id"])
        foreign = snapshot(driver)
        require_refused_without_changes(recovery, receipt, config, driver, foreign, "later relationships depend")
        require_existing_preserved(foreign, original)

    return {"status": "passed", "scope": "disposable-ci-neo4j-synthetic-rehearsal-only",
            "scenarios": ["committed-patch-recovery", "idempotent-absent", "property-drift-refused",
                          "foreign-relationship-refused", "dry-read-unchanged"],
            "production_database_access": False, "model_requests": 0,
            "retry_count": 0, "live_production_rollback_verified": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--acknowledge-disposable-fixture", required=True)
    args = parser.parse_args()
    config = guarded_config(args.acknowledge_disposable_fixture)
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError("CI recovery rehearsal exceeded 60 seconds")))
    signal.alarm(60)
    print(json.dumps(rehearse(config), ensure_ascii=False))


if __name__ == "__main__":
    main()
