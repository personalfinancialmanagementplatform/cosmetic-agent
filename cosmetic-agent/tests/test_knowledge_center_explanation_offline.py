"""Only new center-aware explanation cases; no external clients or network."""
import copy
import signal
import socket
import unittest
from unittest.mock import patch
from test_knowledge_grounding_contract_offline import explainer, finish


class CenterExplanation(unittest.TestCase):
    def setUp(self):
        guard = patch.object(socket, "socket", side_effect=AssertionError("No network"))
        guard.start()
        self.addCleanup(guard.stop)

    def test_selected_pair_controls_prompt_citations_and_single_read(self):
        service, graph, calls = explainer("關係｜此節點與中心有已收錄的關係。\n說明｜只依提供資料。")
        other = {"id": "other", "name": "其他功能", "type": "Function", "properties": {}}
        graph["nodes"].append(other)
        graph["edges"].append({**graph["edges"][0], "id": "unrelated", "target": "other"})
        before = copy.deepcopy(graph)
        reads = []
        async def read(*args, **kwargs):
            reads.append((args[1], kwargs))
            return graph
        service._graph_gate.run = read
        result = finish(service.explain("target", center_node_id="center"))
        self.assertFalse(result["fallback"])
        self.assertEqual(len(calls), 1)
        self.assertEqual(reads, [("center", {"limit": 60})])
        self.assertEqual([e["id"] for e in calls[0]["graph"]["edges"]], ["edge"])
        self.assertIn('selected_relation_context=', calls[0]["messages"][1]["content"])
        self.assertNotIn('其他功能', calls[0]["messages"][1]["content"])
        self.assertEqual(graph, before)

    def test_unknown_selected_node_does_not_call_model(self):
        service, _, calls = explainer("unused")
        self.assertIsNone(finish(service.explain("unrelated", center_node_id="center")))
        self.assertEqual(calls, [])

    def test_self_selection_preserves_center_overview(self):
        service, _, calls = explainer("概覽｜中心。\n關係｜作用。")
        self.assertIsNotNone(finish(service.explain("center", center_node_id="center")))
        self.assertNotIn("relation_context", calls[0]["graph"])

    def test_unreviewed_relation_never_reaches_model(self):
        service, graph, calls = explainer("unused")
        graph["edges"][0]["evidence_status"] = "needs-review"
        result = finish(service.explain("target", center_node_id="center"))
        self.assertTrue(result is None or result.get("fallback"))
        self.assertEqual(calls, [])


if __name__ == "__main__":
    signal.alarm(30)
    unittest.main()
