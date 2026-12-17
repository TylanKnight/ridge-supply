"""Start a verified local shop, preferring a stable origin for receipts."""
from pathlib import Path
from threading import Thread
from urllib.request import urlopen
import webbrowser
from app import server


def launch(check=False):
    db = Path(__file__).with_name("orders.sqlite3")
    for port in (53852, 0):
        try:
            http = server(db, port)
        except OSError:
            continue
        with http:
            url = f"http://127.0.0.1:{http.server_port}/"
            worker = Thread(target=http.serve_forever, daemon=True)
            worker.start()
            try:
                try:
                    with urlopen(url, timeout=4) as page:
                        if b"Ridge Supply" not in page.read():
                            continue
                    with urlopen(url + "catalog", timeout=4) as page:
                        if b"shirt" not in page.read():
                            continue
                except OSError:
                    continue
                print(f"Ridge Supply is running at {url}", flush=True)
                if check:
                    return
                print("Keep this window open while shopping. Press Ctrl+C to stop.")
                webbrowser.open(url)
                while worker.is_alive():
                    worker.join(0.5)
                return
            except KeyboardInterrupt:
                return
            finally:
                http.shutdown()
    raise RuntimeError("Unable to reach the local shop on either port.")


if __name__ == "__main__":
    launch()
