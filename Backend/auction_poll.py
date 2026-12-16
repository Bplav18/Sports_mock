import os
import time
import logging
import re
from urllib.request import Request, urlopen

from live_auction_feed import extract_results
from auction_sync import synchronize

URL = "https://www.iplt20.com/auction/2027/sold"
INTERVAL = 60

APPLY = os.getenv("AUCTION_APPLY", "0") == "1"
AUTHORIZED = os.getenv("AUCTION_FEED_AUTHORIZED", "0") == "1"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s"
)


def fetch():
    request = Request(
        URL,
        headers={"User-Agent": "AuctionIQ/1.0"}
    )

    with urlopen(request, timeout=30) as response:
        if response.geturl().rstrip("/") != URL:
            raise ValueError("Unexpected source URL")

        html = response.read().decode("utf-8")

    if not re.search(
        r'<link[^>]+rel="canonical"[^>]+'
        r'href="https://www\.iplt20\.com/auction/2027/sold"',
        html
    ):
        raise ValueError("2027 canonical URL not verified")

    return extract_results(html)


def main():
    if not AUTHORIZED:
        raise SystemExit(
            "Automated source access has not been authorized."
        )

    logging.info(
        "Starting auction polling. Mode: %s",
        "LIVE" if APPLY else "DRY RUN"
    )

    while True:
        started = time.monotonic()

        try:
            sales = fetch()
            logging.info("Confirmed sales: %d", len(sales))
            synchronize(sales, apply=APPLY)

        except Exception:
            logging.exception("Polling failed")

        elapsed = time.monotonic() - started
        time.sleep(max(1, INTERVAL - elapsed))


if __name__ == "__main__":
    main()
