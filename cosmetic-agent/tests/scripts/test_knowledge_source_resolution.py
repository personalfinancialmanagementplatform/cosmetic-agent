"""One bounded offline regression for explicit restoration of an ambiguous source array."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import signal
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import knowledge_data_sources as sources


class SourceResolutionTests(unittest.TestCase):
    def test_explicit_binding_does_not_guess_other_ids_or_accept_stale_review(self):
        with patch.object(socket, "socket", side_effect=AssertionError("network prohibited")):
            raw = (ROOT / "data/knowledge_graph/v1/knowledge_map.json").read_bytes()
            snapshot = json.loads(raw)
            before = deepcopy(snapshot)
            digest = hashlib.sha256(raw).hexdigest()
            source_id = "aad-rosacea-symptoms-2026"
            self.assertNotIn(source_id, sources.source_catalog(snapshot, {"sources": []}))
            catalog, _ = sources.reconciled_source_catalog(snapshot, digest)
            self.assertEqual(catalog[source_id]["references"], [{
                "url": "https://www.aad.org/public/diseases/rosacea/what-is/symptoms",
                "title": "Rosacea: Signs and symptoms",
                "observed_in": "source_resolution_review_2026-12-01.json",
                "verification_scope": "source-identity-and-listed-symptom-description-only-not-clinical-approval",
            }])
            for ambiguous_id in ("aad_diseases", "existing_graph_reviewed"):
                self.assertNotIn(ambiguous_id, catalog)
            self.assertIn("aad_rosacea_symptoms_2026", catalog)
            self.assertEqual(snapshot, before)
            review = json.loads(sources.SOURCE_RESOLUTION_REVIEW.read_text())
            review["baseline_sha256"] = "0" * 64
            with tempfile.TemporaryDirectory() as directory:
                stale = Path(directory) / "stale-review.json"
                stale.write_text(json.dumps(review))
                with patch.object(sources, "SOURCE_RESOLUTION_REVIEW", stale):
                    with self.assertRaisesRegex(ValueError, "scoped baseline review"):
                        sources.reconciled_source_catalog(snapshot, digest)


if __name__ == "__main__":
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError("offline budget exceeded")))
    signal.alarm(10)
    unittest.main()
