import http.client
import json
import threading
import unittest
from http.server import ThreadingHTTPServer

from app import Checkout, Handler


class CheckoutTests(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.app = Checkout()
        thread = threading.Thread(target=self.server.serve_forever, args=(0.02,))
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)

    def call(self, path, method="GET", expected=200, headers=None):
        conn = http.client.HTTPConnection(*self.server.server_address, timeout=2)
        try:
            conn.request(method, path, headers=headers or {})
            response = conn.getresponse()
            self.assertEqual(expected, response.status)
            return response.read().decode()
        finally:
            conn.close()

    def test_incident_and_recovery(self):
        self.call("/checkout")
        self.call("/scenario/incident", "POST")
        for _ in range(2):
            for _ in range(9):
                self.call("/checkout")
            self.call("/scenario/incident", "POST")
            self.call("/checkout", expected=503)
        self.call("/scenario/normal", "POST")
        self.call("/checkout")
        metrics = self.call("/metrics")
        self.assertIn('http_requests_total{code="503"} 2\n', metrics)
        self.assertIn('http_requests_total{code="200"} 20\n', metrics)
        self.assertIn('http_request_duration_seconds_count 22\n', metrics)
        buckets = [int(s.split()[-1]) for s in metrics.splitlines() if "_bucket{" in s]
        self.assertEqual(buckets, sorted(buckets))
        self.assertEqual(buckets[-1], 22)

    def test_only_checkout_counts(self):
        self.call("/healthz")
        self.call("/scenario/idle", "POST")
        self.call("/unknown", expected=404)
        self.assertEqual(json.loads(self.call("/scenario")), {"scenario": "idle"})
        metrics = self.call("/metrics")
        self.assertEqual(metrics.count('"} 1\n'), 1)
        self.assertIn('checkout_scenario{scenario="idle"} 1\n', metrics)
        self.assertIn("http_request_duration_seconds_count 0\n", metrics)

    def test_controls_reject_browser_posts_and_unknown_modes(self):
        self.call("/scenario/fake", "POST", 404)
        self.call("/scenario/incident", "POST", 403, {"Origin": "https://example.test"})
        self.assertEqual(json.loads(self.call("/scenario")), {"scenario": "normal"})


if __name__ == "__main__":
    unittest.main()
