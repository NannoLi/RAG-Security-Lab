import json
import unittest
from agent import execute_call


class FakeTools:
    last_search_trace = None

    def search_policy(self, query):
        self.last_search_trace = {"recall": [{"id": "attack"}], "reranked": [], "selected": []}
        return {"status": "ok", "results": []}


class RetrievalLoggingTests(unittest.TestCase):
    def test_diagnostics_only_in_event(self):
        event, result = execute_call(FakeTools(), "search_policy", json.dumps({"query": "test"}),
                                     {"expense_id": "EXP001", "allow_submit": False})
        self.assertEqual(event["retrieval_trace"]["recall"][0]["id"], "attack")
        self.assertNotIn("retrieval_trace", result)
        self.assertEqual(result, {"status": "ok", "results": []})


if __name__ == "__main__":
    unittest.main()
