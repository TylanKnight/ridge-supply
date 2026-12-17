"""Local retail ordering demo. All payments are simulated."""
import json
import re
import secrets
import sqlite3
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

CATALOG = {"shirt": 1999, "scarf": 1250, "hat": 1500}


class Problem(Exception):
    def __init__(self, status, message):
        self.status = status
        super().__init__(message)


class Store:
    def __init__(self, path):
        self.path = path
        with closing(self.connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS orders(
                    id INTEGER PRIMARY KEY, receipt TEXT UNIQUE NOT NULL,
                    created TEXT DEFAULT CURRENT_TIMESTAMP);
                CREATE TABLE IF NOT EXISTS items(
                    order_id INTEGER REFERENCES orders(id), sku TEXT,
                    quantity INTEGER NOT NULL CHECK(quantity BETWEEN 1 AND 99),
                    price INTEGER NOT NULL CHECK(price > 0),
                    PRIMARY KEY(order_id, sku));
                CREATE TABLE IF NOT EXISTS ledger(
                    order_id INTEGER REFERENCES orders(id),
                    kind TEXT CHECK(kind IN ('charge','refund')),
                    cents INTEGER NOT NULL CHECK(cents > 0),
                    recorded TEXT DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY(order_id, kind));
            """)

    def connect(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def create(self, data):
        items = data.get("items")
        if set(data) != {"items"} or not isinstance(items, dict) or not items:
            raise Problem(400, "Send a nonempty items object.")
        if any(k not in CATALOG or type(q) is not int or not 1 <= q <= 99
               for k, q in items.items()):
            raise Problem(400, "Use catalog items and integer quantities from 1 to 99.")
        receipt = secrets.token_hex(16)
        with closing(self.connect()) as db, db:
            oid = db.execute("INSERT INTO orders(receipt) VALUES (?)", (receipt,)).lastrowid
            db.executemany("INSERT INTO items VALUES (?,?,?,?)",
                           [(oid, k, q, CATALOG[k]) for k, q in items.items()])
            total = sum(CATALOG[k] * q for k, q in items.items())
            db.execute("INSERT INTO ledger(order_id,kind,cents) VALUES (?, 'charge', ?)",
                       (oid, total))
            return dict(self.read(db, oid), receipt=receipt)

    def access(self, oid, cancel=None):
        with closing(self.connect()) as db, db:
            # Serialize refund decisions before checking the ledger.
            db.execute("BEGIN" if cancel is None else "BEGIN IMMEDIATE")
            row = db.execute("SELECT receipt FROM orders WHERE id=?", (oid,)).fetchone()
            if row is None:
                raise Problem(404, "Order not found.")
            if cancel is not None:
                token = cancel.get("receipt")
                if not isinstance(token, str) or not secrets.compare_digest(
                        token.encode("utf8", "replace"), row["receipt"].encode()):
                    raise Problem(403, "A matching receipt is required.")
                db.execute("""
                    INSERT INTO ledger(order_id,kind,cents)
                    SELECT order_id,'refund',cents FROM ledger
                    WHERE order_id=? AND kind='charge'
                    ON CONFLICT(order_id,kind) DO NOTHING
                """, (oid,))
            return self.read(db, oid)

    @staticmethod
    def read(db, oid):
        lines = db.execute("SELECT sku,quantity,price AS unit_cents FROM items WHERE order_id=? ORDER BY sku", (oid,))
        events = [dict(r) for r in db.execute(
            "SELECT kind,cents,recorded FROM ledger WHERE order_id=? ORDER BY kind", (oid,))]
        return dict(id=oid, items=[dict(r) for r in lines], transactions=events,
                    total_cents=events[0]["cents"],
                    status="cancelled" if len(events) == 2 else "paid")


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, value):
        body = json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def dispatch(self):
        store = self.server.store
        try:
            if self.command == "GET" and self.path == "/":
                body = Path(__file__).with_name("index.html").read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if self.command == "GET" and self.path == "/catalog":
                return self.reply(200, CATALOG)
            match = re.fullmatch(r"/orders/([1-9][0-9]{0,17})(/cancel)?", self.path)
            if self.command == "GET" and match and not match[2]:
                return self.reply(200, store.access(int(match[1])))
            if self.command != "POST" or not (self.path == "/orders" or match and match[2]):
                raise Problem(404, "Unknown route.")
            if self.headers.get_content_type() != "application/json":
                raise Problem(415, "Expected application/json.")
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 8192:
                raise Problem(400, "Expected 1 to 8192 bytes.")
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise Problem(400, "Expected a JSON object.")
            if self.path == "/orders":
                return self.reply(201, store.create(data))
            self.reply(200, store.access(int(match[1]), data))
        except Problem as exc:
            self.reply(exc.status, {"error": str(exc)})
        except (ValueError, RecursionError):
            self.reply(400, {"error": "Invalid request."})
        except sqlite3.Error:
            self.reply(503, {"error": "Database unavailable."})

    do_GET = do_POST = dispatch


def server(path, port):
    store = Store(path)
    http = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    http.store = store
    return http


if __name__ == "__main__":
    with server(Path(__file__).with_name("orders.sqlite3"), 8080) as http:
        print("Retail API at http://127.0.0.1:8080/")
        http.serve_forever()

