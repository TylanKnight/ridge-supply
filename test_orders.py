import unittest
from tempfile import TemporaryDirectory
from threading import Thread, Barrier
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from app import server, CATALOG, Store
from demo import request


class Orders(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.path = tmp.name + "/test.sqlite3"
        http = server(cls.path, 0)
        cls.addClassCleanup(http.server_close)
        Thread(target=http.serve_forever, daemon=True).start()
        cls.addClassCleanup(http.shutdown)
        cls.base = "http://127.0.0.1:" + str(http.server_port)

    def buy(self):
        code, order = request(self.base, "/orders", {"items": {"hat": 2, "shirt": 1}})
        self.assertEqual(code, 201)
        self.url = "/orders/" + str(order["id"])
        self.token = {"receipt": order["receipt"]}
        return order

    def test_price_snapshot_and_reopen(self):
        order = self.buy()
        self.assertEqual(order["total_cents"], 4999)
        with patch.dict(CATALOG, hat=1):
            read = Store(self.path).access(order["id"])
            self.assertEqual(read["items"][0]["unit_cents"], 1500)
            self.assertEqual(read["total_cents"], 4999)

    def test_lookup(self):
        self.buy()
        code, order = request(self.base, self.url)
        self.assertEqual((code, order["status"]), (200, "paid"))
        self.assertNotIn("receipt", order)

    def test_unknown_order(self):
        self.assertEqual(request(self.base, "/orders/999999")[0], 404)

    def test_bad_carts(self):
        for cart in ({}, {"unknown": 1}, {"hat": True}, {"shirt": 0}, {"hat": 100},
                     {"hat": 1.2}, {"scarf": -1}):
            with self.subTest(cart=cart):
                self.assertEqual(request(self.base, "/orders", {"items": cart})[0], 400)

    def test_receipt_required(self):
        self.buy()
        other = self.token
        self.buy()
        for body in ({}, other):
            self.assertEqual(request(self.base, self.url + "/cancel", body)[0], 403)
        self.assertEqual(request(self.base, self.url)[1]["status"], "paid")

    def test_duplicate_refund(self):
        self.buy()
        first = request(self.base, self.url + "/cancel", self.token)
        self.assertEqual(first, request(self.base, self.url + "/cancel", self.token))
        self.assertEqual(first[1]["status"], "cancelled")
        self.assertEqual([(e["kind"], e["cents"]) for e in first[1]["transactions"]],
                         [("charge", 4999), ("refund", 4999)])

    def test_concurrent_cancel(self):
        self.buy()
        gate = Barrier(2, timeout=5)

        def cancel(_):
            gate.wait()
            return request(self.base, self.url + "/cancel", self.token)

        with ThreadPoolExecutor(2) as pool:
            responses = list(pool.map(cancel, range(2)))
        self.assertEqual([r[0] for r in responses], [200, 200])
        self.assertEqual(responses[0], responses[1])
        events = request(self.base, self.url)[1]["transactions"]
        self.assertEqual([e["kind"] for e in events], ["charge", "refund"])

    def test_storefront(self):
        from urllib.request import urlopen
        with urlopen(self.base + "/", timeout=8) as page:
            self.assertEqual(page.headers.get_content_type(), "text/html")
            html = page.read().decode("utf-8")
            self.assertIn("Ridge Supply", html)
            self.assertIn("Place demo order", html)
            self.assertIn("Confirm refund", html)
