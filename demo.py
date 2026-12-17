import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError


def request(base, path, data=None):
    body = json.dumps(data).encode() if data is not None else None
    req = Request(base + path, body, {"Content-Type": "application/json"})
    try:
        response = urlopen(req, timeout=8)
    except HTTPError as exc:
        response = exc
    with response:
        return response.status, json.load(response)


def demo(base):
    status, order = request(base, "/orders", {"items": {"shirt": 2, "scarf": 1}})
    if status != 201:
        raise RuntimeError(order)
    path = "/orders/" + str(order["id"])
    print("Order", order["id"], "paid in cents", order["total_cents"])
    for label, payload in [("No receipt", {}), ("Cancel", {"receipt": order["receipt"]}),
                           ("Retry", {"receipt": order["receipt"]})]:
        status, result = request(base, path + "/cancel", payload)
        print(label, status, result.get("error", result.get("status")))
    print(json.dumps(request(base, path)[1]["transactions"], indent=2))


if __name__ == "__main__":
    from tempfile import TemporaryDirectory
    from threading import Thread
    from app import server

    with TemporaryDirectory() as folder, server(folder + "/demo.sqlite3", 0) as http:
        Thread(target=http.serve_forever, daemon=True).start()
        try:
            demo("http://127.0.0.1:" + str(http.server_port))
        finally:
            http.shutdown()
