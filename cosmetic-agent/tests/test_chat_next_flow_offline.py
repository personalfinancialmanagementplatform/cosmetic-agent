"""Selected real state transitions with fake tracking and AST-only router imports."""
import json
import signal
from types import SimpleNamespace
import unittest

# Relative imports share one harness under pytest; script execution has no package.
if __package__:
    from . import test_chat_flow_regression_offline as fixtures
else:
    import test_chat_flow_regression_offline as fixtures

definitions = fixtures.definitions


class NextFlowRegression(unittest.TestCase):
    def rig(self, result=None, error=None):
        def tracking(**kwargs):
            if error:
                raise error
            return result
        namespace = {"skin_tracking_run": tracking}
        definitions("agents/root/orchestrator.py", {
            "_handle_skin_tracking_input", "_clear_skin_tracking_state", "_handle_structured_action",
        }, namespace, cls="Root")
        root = namespace["Root"]()
        root.state = SimpleNamespace(active_flow="skin_consult", skin_session=None,
            is_waiting_skin_tracking=False, intent=None, seen_product_ids=set(), add_turn=lambda *args: None)
        root.memory = SimpleNamespace(user_id="fixture")
        root._log = lambda *args: None
        root._annotate_skin_quick_replies = lambda replies: replies
        root._clear_experience_state = lambda: None
        root._current_dialogue_step = lambda: "fixture"
        return root

    def test_collection_sets_next_flow_and_active_state(self):
        root = self.rig({"done": False, "session": {"step": "issue"}})
        result = root._handle_skin_tracking_input("左臉")
        self.assertEqual((result["route"], result["next_flow"], root.state.active_flow),
                         ("skin_record", "skin_record", "skin_record"))

    def test_done_releases_flow_even_when_tracking_uses_custom_stage(self):
        root = self.rig({"done": True, "stage": "saved_to_diary"})
        result = root._handle_skin_tracking_input("確認")
        self.assertEqual((result["route"], result["next_flow"], root.state.active_flow),
                         ("skin_record", "auto", "auto"))
        self.assertFalse(root.state.is_waiting_skin_tracking)

    def test_tracking_errors_release_flow_without_retry(self):
        for result, error in [(None, RuntimeError("fixture")), ([], None), ({"done": False}, None)]:
            with self.subTest(result=result, error=error):
                root = self.rig(result, error)
                response = root._handle_skin_tracking_input("左臉")
                self.assertEqual(response["next_flow"], "auto")
                self.assertEqual(root.state.active_flow, "auto")

    def test_cancel_returns_auto(self):
        root = self.rig()
        response = root._handle_structured_action("cancel", "取消")
        self.assertEqual(response["next_flow"], "auto")
        self.assertEqual(root.state.active_flow, "auto")


class NextFlowAPIRegression(unittest.IsolatedAsyncioTestCase):
    async def test_plain_and_stream_preserve_next_flow_contract(self):
        fixture = fixtures.ChatEndpointRegression()
        for path in ["/api/chat/message", "/api/chat/message/stream"]:
            router, _ = fixture.router(lambda *args, **kwargs: {
                "reply": "saved", "route": "skin_record", "next_flow": "auto", "stage": "saved_to_diary",
            })
            response = await fixture.call(router, path, "確認")
            if isinstance(response, str):
                block = next(block for block in response.split("\n\n") if "event: done" in block)
                response = json.loads(next(line[6:] for line in block.splitlines() if line.startswith("data: ")))
            self.assertEqual(response["next_flow"], "auto")
            self.assertEqual(response["route"], "skin_record")


if __name__ == "__main__":
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError("Offline test budget exceeded")))
    signal.alarm(25)
    unittest.main(defaultTest=["NextFlowRegression", "NextFlowAPIRegression"])
