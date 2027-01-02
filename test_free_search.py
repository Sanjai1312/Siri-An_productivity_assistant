import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import httpx


class SearchTests(unittest.TestCase):
    def setUp(self):
        import free_search
        import rag_server

        self.fs = free_search
        self.rag = rag_server
        self.real_request = free_search.request
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for obj, attr, file in [
            (self.fs, "USAGE", "usage"),
            (self.fs, "KEYS", "keys"),
            (self.rag, "DB", "cache"),
        ]:
            self.enterContext(patch.object(obj, attr, root / file))
        self.enterContext(
            patch.object(self.rag, "settings", return_value={"disabled": []})
        )
        self.request = self.enterContext(patch.object(self.fs, "request"))
        self.fallback = self.enterContext(
            patch.object(
                self.rag,
                "fetch",
                return_value=[("Public", "https://example.org", "Public news")],
            )
        )
        self.keys = {"tavily": "tvly-test-key-123", "exa": "test-key-456"}
        self.fs.save_keys(self.keys)
        self.plan = {
            "account": {
                "current_plan": "Researcher",
                "plan_usage": 0,
                "plan_limit": 1000,
                "paygo_usage": 0,
                "paygo_limit": 0,
            }
        }
        self.hit = {
            "results": [
                {
                    "title": "Public",
                    "url": "https://example.com",
                    "highlights": ["Public news"],
                    "content": "Public news",
                }
            ]
        }

    def lookup(self):
        return json.loads(self.rag.retrieve("Public news", "current"))["provider"]

    def test_encrypted(self):
        self.assertEqual(self.fs.keys(), self.keys)
        self.assertNotIn(b"test-key", self.fs.KEYS.read_bytes())
        self.assertNotIn("test-key", self.rag.research_status())
        self.fs.KEYS.write_bytes(b"damaged")
        self.assertEqual(self.lookup(), "news")
        self.request.assert_not_called()

    def test_basic(self):
        self.request.side_effect = [self.plan, self.hit]
        self.assertEqual(self.lookup(), "tavily")
        self.assertEqual(self.request.call_args.args[2]["search_depth"], "basic")
        self.assertEqual(self.fs.status()["exa"]["reserved"], 0)

    def test_limit_then_reset(self):
        self.plan["account"]["plan_usage"] = 1000
        self.request.side_effect = [self.plan, self.hit, self.hit]
        self.assertEqual(self.lookup(), "exa")
        self.assertEqual(self.request.call_args.args[2]["type"], "auto")
        self.assertEqual(self.lookup(), "exa")
        self.assertTrue(self.fs.status()["tavily"]["exhausted"])
        with patch.object(self.fs, "month", return_value="2099-11"):
            self.assertFalse(self.fs.status()["tavily"]["exhausted"])
            self.assertEqual(self.fs.status()["exa"]["reserved"], 0)

    def test_provider_errors(self):
        def error(code):
            return httpx.HTTPStatusError(
                "limit",
                request=httpx.Request("POST", "https://example.com"),
                response=httpx.Response(code),
            )

        self.request.side_effect = [self.plan, error(432), error(402)]
        self.assertEqual(self.lookup(), "news")
        self.assertEqual(self.lookup(), "news")
        self.assertEqual(self.request.call_count, 3)
        self.assertTrue(all(v["exhausted"] for v in self.fs.status().values()))

    def test_timeout_and_paygo(self):
        self.plan["account"]["paygo_limit"] = 20
        self.request.side_effect = [
            self.plan,
            httpx.ReadTimeout("timeout"),
            httpx.ConnectError("offline"),
            self.hit,
        ]
        self.assertEqual(self.lookup(), "news")
        self.assertEqual(self.lookup(), "exa")
        self.assertEqual(self.fs.status()["tavily"]["reserved"], 0)

    def test_credits_atomic(self):
        with (
            patch.object(self.fs, "LIMITS", {"tavily": 1, "exa": 1}),
            ThreadPoolExecutor(6) as pool,
        ):
            self.assertEqual(
                sum(
                    pool.map(
                        lambda _: self.fs.reserve("tavily", self.fs.month()), range(10)
                    )
                ),
                1,
            )
            self.assertTrue(self.fs.reserve("exa", self.fs.month()))
            self.assertEqual(self.lookup(), "news")
            self.request.assert_not_called()

    def test_transport(self):
        def respond(req):
            self.assertEqual(req.url.host, "api.exa.ai")
            self.assertEqual(req.headers["x-api-key"], self.keys["exa"])
            self.assertEqual(json.loads(req.content)["contents"]["maxAgeHours"], 0)
            return httpx.Response(200, json=self.hit)

        self.fs.save_keys({"exa": self.keys["exa"]})
        with (
            httpx.Client(transport=httpx.MockTransport(respond)) as client,
            patch("httpx.stream", client.stream),
        ):
            self.request.side_effect = self.real_request
            self.assertEqual(self.lookup(), "exa")
