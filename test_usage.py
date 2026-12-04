import json
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import urlopen

from app import make_server
from usage import Snapshot


class DataHandlingTest(unittest.TestCase):
    def test_partial_fields_duplicates_and_conflicting_keys(self):
        base = dict(date="2026-10-01", service=" Search ", region="east", requests=20,
                    errors=1, p95_ms=None, cost_usd=-1.25)
        snapshot = Snapshot([base, dict(base, service="search"),
                             dict(base, date="2026-10-02", cost_usd=2.15),
                             dict(base, date="2026-10-02", service="SEARCH", requests=30),
                             dict(base, service="auth", errors=4, requests=80, cost_usd=2.15)])
        result = snapshot.query({})
        self.assertEqual(result["services"], ["auth", "search"])
        self.assertEqual(result["expected_rows"], 4)
        self.assertEqual(result["totals"], dict(requests=100, errors=5, error_rate=5,
                                                cost_cents=215, known_cost_rows=1, observed_rows=2))
        search = snapshot.query({"service": "search"})
        self.assertIsNone(search["rows"][0]["p95_ms"])
        self.assertIsNone(search["totals"]["cost_cents"])
        self.assertEqual(len(search["notes"]), 4)
        missing = snapshot.query({"service": "auth", "from": "2026-10-02"})
        self.assertEqual(missing["rows"], [])
        self.assertIsNone(missing["totals"]["error_rate"])
        self.assertEqual(missing["notes"][0]["message"], "No record supplied.")


class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = make_server(0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}/api/usage"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()

    def fetch(self, query=""):
        with urlopen(self.base + query, timeout=5) as response:
            return json.load(response)

    def test_default_view(self):
        data = self.fetch()
        self.assertEqual(data["dates"], ["2026-10-24", "2026-10-30"])
        self.assertEqual((len(data["services"]), len(data["rows"])), (8, 56))
        t = data["totals"]
        self.assertEqual((t["requests"], t["errors"], t["cost_cents"]), (10454127, 62655, 397471))
        self.assertAlmostEqual(t["error_rate"], 0.59933268)
        f = data["finding"]
        self.assertEqual((f["status"], f["service"], f["eligible"]), ("increase", "search", 6))
        self.assertAlmostEqual(f["change"], 1.85, places=2)
        self.assertEqual(self.fetch("?from=2026-10-01")["totals"]["observed_rows"], 238)

    def test_filtered_history_and_date_validation(self):
        data = self.fetch("?service=payments-api&q=SOUTH&from=2026-10-19&to=2026-10-19")
        self.assertEqual((data["rows"], data["expected_rows"], len(data["notes"])), ([], 1, 1))
        self.assertEqual(data["finding"]["status"], "short")
        self.assertEqual(self.fetch("?q=unknown")["expected_rows"], 0)
        self.assertEqual(self.fetch("?service=payments-api")["finding"]["status"], "incomplete")
        self.assertEqual(self.fetch("?q=EAST-1&service=search")["finding"]["service"], "search")
        for query in ["?from=10-20", "?from=2026-10-30&to=2026-10-01", "?to=2026-10-32"]:
            with self.subTest(query=query), self.assertRaises(HTTPError) as caught:
                self.fetch(query)
            with caught.exception as response:
                self.assertEqual(response.code, 400)
                self.assertTrue(json.load(response)["error"])
