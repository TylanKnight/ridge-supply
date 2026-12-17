# Ridge Supply

A full-stack retail demo built with Python, SQLite and vanilla JavaScript. Add items to a cart, check out, revisit a receipt and cancel an order. All payments are simulated.

![Illustrated product catalog showing the Summit Tee, Basecamp Cap and Highland Scarf](collection.svg)

## Why duplicate refunds are difficult

A shopper double-clicks Cancel. Two requests can arrive before either one finishes. Checking the order status in JavaScript alone would leave a race between those requests.

Ridge Supply starts a SQLite write transaction with `BEGIN IMMEDIATE`, checks the receipt token and inserts a refund for the original charge. The ledger uses `(order_id, kind)` as its primary key. A second refund for the same order encounters a conflict and makes no change. Both callers see the cancelled order. This models one full refund per order. Repeating **order creation** still creates separate orders.

## Run locally

Download and extract this repository or clone it with Git. Install Python 3.11 or newer. The store uses only the Python standard library.

- **Windows** — Double-click **Open Ridge Supply.cmd** or run `py launch.py` from the project folder.
- **macOS or Linux** — Run `python3 launch.py` from the same folder.

Keep the terminal open. The launcher checks the storefront and catalog before opening your browser. If needed, open the address printed in the terminal. Stop with Ctrl+C.

### Two-minute walkthrough

1. Add a Summit Tee and a Highland Scarf. Open Cart and increase the shirt quantity to two. The total should be **$52.48**.
2. Select Checkout and Place demo order. Refresh the page and open Orders.
3. Cancel the order, confirm the simulated refund and reopen Orders. Look for one payment and one refund of $52.48.

## Architecture

~~~mermaid
flowchart LR
    A["Storefront · index.html"] <-->|"HTTP / JSON"| B["Python Handler"]
    A <-->|"Cart and receipts"| C["Browser local storage"]
    B --> D["Store · app.py"]
    D -->|"SQL transaction"| E[("SQLite")]
    E --- F["orders"]
    E --- G["items · checkout prices"]
    E --- H["ledger · charges and refunds"]
~~~

The browser sends product identifiers and quantities. The server validates the cart, computes the total in integer cents and saves the order, item prices and charge in one transaction. Price changes do not rewrite existing orders. The ledger determines whether an order is paid or cancelled.

## Verification

Local run on December 17, 2026

| Command | Result | Coverage |
|---|---|---|
| `py -m unittest -v` | 8 of 8 passed | HTTP serving, persistence, prices, lookup, bad carts, receipt checks, repeated and concurrent cancellation |
| `py check_flow.py` | Passed | JavaScript handlers against a temporary HTTP server with simulated browser elements. Requires Node.js 18+ |

Use `python3` in place of `py` on macOS or Linux. Both checks use temporary databases. The JavaScript check does not verify visual layout.

## API reference

Send JSON with the Content-Type header set to `application/json`. Request bodies are limited to 8,192 bytes. An invalid cart returns 400, a missing order returns 404 and unsupported request media types return 415.

| Method and path | Input | Success |
|---|---|---|
| GET /catalog | None | 200 · SKU to price in cents |
| POST /orders | `{"items":{"shirt":2,"scarf":1}}` | 201 · order with receipt token |
| GET /orders/{id} | Numeric ID | 200 · lines, transactions, total and status without token |
| POST /orders/{id}/cancel | `{"receipt":"<token>"}` | 200 · cancelled order, including on retries |

Use a nonempty cart of known products with whole quantities from 1 to 99. Save the receipt from creation. Missing or incorrect tokens in the cancellation object return 403.

Run py demo.py to exercise a temporary database without a browser.

## Explore the API

Run **py app.py** to persist orders in orders.sqlite3. In a second PowerShell window try the following. Stop the server with Ctrl+C.

~~~powershell
$base = 'http://127.0.0.1:8080'
Invoke-RestMethod "$base/catalog"
$order = Invoke-RestMethod "$base/orders" -Method Post -ContentType application/json -Body '{"items":{"hat":2}}'
$url = "$base/orders/$($order.id)"
Invoke-RestMethod $url
$body = @{receipt=$order.receipt} | ConvertTo-Json
Invoke-RestMethod "$url/cancel" -Method Post -ContentType application/json -Body $body
(Invoke-RestMethod $url).transactions
~~~

## Scope and limitations

The HTML, CSS, JavaScript and SVG artwork are bundled in index.html. The browser keeps the cart and receipt tokens in local storage. Clearing site data removes access to those receipts. SQLite retains the transaction records. Use one browser tab and fictional data. There are no customer accounts.

This is a new AI-assisted implementation based on Tylan Knight's CS377 Unit 5 retail use cases. It adapts deletion to recorded cancellation. Payment updates, staff permissions and real payment processing are outside this version. Local demo only. Anyone with local access can read orders by ID. Use fictional data and keep the server on loopback.
