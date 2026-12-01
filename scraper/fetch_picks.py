"""Fetch, parse, and sort Cruise Brothers Picks deals by price (low to high)."""

from __future__ import annotations

import argparse
import html as html_lib
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

DEFAULT_SOURCE_URL = "https://www.cruisebrothers.com/cb/brothers_picks/"
DEFAULT_PORTAL_URL = "http://lifeunbounded.cruisebrothers.com/cb/brothers_picks/"
BASE_MEDIA_URL = "https://www.cruisebrothers.com"
DEFAULT_MAX_DEALS = 8
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class BrothersPicksParser(HTMLParser):
    """Lightweight stdlib HTML parser for Cruise Brothers Picks deal cards."""

    def __init__(self, base_url: str = BASE_MEDIA_URL, portal_url: str = DEFAULT_PORTAL_URL) -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.portal_url = portal_url
        self.deals: list[dict[str, Any]] = []

        self._in_card = False
        self._card_depth = 0
        self._current: dict[str, Any] = {}

        self._capture_target: str | None = None
        self._capture_depth = 0
        self._buffer: list[str] = []

        self._pending_icon_field: str | None = None
        self._in_detail_row = False
        self._detail_row_depth = 0

    @staticmethod
    def _attr_dict(attrs: list[tuple[str, str | None]]) -> dict[str, str]:
        return {k.lower(): (v or "") for k, v in attrs}

    @staticmethod
    def _has_class(attr_map: dict[str, str], class_name: str) -> bool:
        classes = attr_map.get("class", "").split()
        return class_name in classes

    def _start_capture(self, target: str) -> None:
        self._capture_target = target
        self._capture_depth = 1
        self._buffer = []

    def _finish_capture(self) -> None:
        text = " ".join("".join(self._buffer).split())
        if self._capture_target and text:
            self._current[self._capture_target] = html_lib.unescape(text)
        self._capture_target = None
        self._capture_depth = 0
        self._buffer = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = self._attr_dict(attrs)
        tag_id = attr_map.get("id", "")

        if not self._in_card:
            if tag == "div" and self._has_class(attr_map, "brothers_pick-card"):
                self._in_card = True
                self._card_depth = 1
                self._current = {
                    "title": "",
                    "price_label": "Starting from*",
                    "price_text": "",
                    "price_numeric": None,
                    "ship": "",
                    "destination": "",
                    "duration": "",
                    "image_url": "",
                    "detail_path": "",
                    "url": self.portal_url,
                }
            return

        if tag not in {"img", "br", "hr", "meta", "link", "input"}:
            self._card_depth += 1

        if self._capture_target is not None:
            if tag not in {"img", "br", "hr", "meta", "link", "input"}:
                self._capture_depth += 1

        if self._in_detail_row and tag not in {"img", "br", "hr", "meta", "link", "input"}:
            self._detail_row_depth += 1

        if tag == "img" and not self._current["image_url"]:
            src = attr_map.get("src", "").strip()
            if src:
                self._current["image_url"] = urllib.parse.urljoin(self.base_url, src)

        elif tag == "p" and self._has_class(attr_map, "ctp_line_1"):
            self._start_capture("price_label")

        elif tag == "h4" and self._has_class(attr_map, "ctp_line_2"):
            self._start_capture("price_text")

        elif tag == "div" and tag_id == "cb_headline_container":
            self._start_capture("title")

        elif tag == "div" and self._has_class(attr_map, "bp_icon_text_container"):
            self._in_detail_row = True
            self._detail_row_depth = 1
            self._pending_icon_field = None

        elif self._in_detail_row and tag == "i":
            cls = attr_map.get("class", "")
            if "fa-ship" in cls:
                self._pending_icon_field = "ship"
            elif "fa-location-dot" in cls or "fa-map-marker" in cls:
                self._pending_icon_field = "destination"
            elif "fa-moon" in cls or "fa-calendar" in cls:
                self._pending_icon_field = "duration"

        elif self._in_detail_row and self._pending_icon_field and tag == "div" and self._has_class(
            attr_map, "bp_text_container_2"
        ):
            self._start_capture(self._pending_icon_field)
            self._pending_icon_field = None

        elif tag == "a" and not self._current["detail_path"]:
            href = attr_map.get("href", "").strip()
            if href:
                self._current["detail_path"] = href

    def handle_endtag(self, tag: str) -> None:
        if not self._in_card:
            return

        if self._capture_target is not None:
            self._capture_depth -= 1
            if self._capture_depth <= 0:
                self._finish_capture()

        if self._in_detail_row:
            self._detail_row_depth -= 1
            if self._detail_row_depth <= 0:
                self._in_detail_row = False
                self._pending_icon_field = None

        self._card_depth -= 1
        if self._card_depth <= 0:
            self._in_card = False
            self._current["price_numeric"] = parse_price(self._current.get("price_text", ""))
            self.deals.append(self._current)
            self._current = {}

    def handle_data(self, data: str) -> None:
        if self._capture_target is not None:
            self._buffer.append(data)


def parse_price(price_text: str) -> float | None:
    """Extract numeric dollar amount from strings like '$1,899 per person'."""
    match = re.search(r"\$\s*([\d,]+(?:\.\d{1,2})?)", price_text)
    if not match:
        return None
    try:
        return float(match.group(1).replace(",", ""))
    except ValueError:
        return None


def fetch_html(url: str, timeout: int = 25) -> str:
    """Fetch HTML content from the given URL."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        return resp.read().decode(charset, errors="replace")


def select_lowest_priced_deals(deals: list[dict[str, Any]], max_deals: int) -> list[dict[str, Any]]:
    """Filter deals with valid prices and titles, sort low-to-high, and slice."""
    valid = [
        d for d in deals if d.get("title") and isinstance(d.get("price_numeric"), (int, float))
    ]
    valid.sort(key=lambda d: (d["price_numeric"], d["title"]))
    return valid[:max_deals]


def run(
    source_url: str,
    portal_url: str,
    output_path: Path,
    max_deals: int,
    local_html: Path | None = None,
) -> int:
    """Fetch, parse, sort, and write deals JSON while preserving existing data on failure."""
    try:
        raw_html = (
            local_html.read_text(encoding="utf-8", errors="replace")
            if local_html
            else fetch_html(source_url)
        )
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        print(f"ERROR: Failed to fetch {source_url}: {exc}", file=sys.stderr)
        return 1

    parser = BrothersPicksParser(base_url=BASE_MEDIA_URL, portal_url=portal_url)
    parser.feed(raw_html)
    parser.close()

    selected = select_lowest_priced_deals(parser.deals, max_deals=max_deals)
    if not selected:
        print(
            "ERROR: No valid priced deals were parsed. Keeping existing deals.json unchanged.",
            file=sys.stderr,
        )
        return 1

    payload = {
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source_url": source_url,
        "portal_url": portal_url,
        "sort": "price_asc",
        "count": len(selected),
        "deals": selected,
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {len(selected)} lowest-priced deals to {output_path}")
    return 0


def main() -> int:
    arg_parser = argparse.ArgumentParser(description="Sync Cruise Brothers Picks deals to JSON.")
    arg_parser.add_argument(
        "--source-url",
        default=os.environ.get("SOURCE_URL", DEFAULT_SOURCE_URL),
        help="URL to scrape deals from.",
    )
    arg_parser.add_argument(
        "--portal-url",
        default=os.environ.get("PORTAL_URL", DEFAULT_PORTAL_URL),
        help="Agent portal URL that deal cards link to.",
    )
    arg_parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "data" / "deals.json",
        help="Path to output JSON file.",
    )
    arg_parser.add_argument(
        "--max-deals",
        type=int,
        default=int(os.environ.get("MAX_DEALS", DEFAULT_MAX_DEALS)),
        help="Number of lowest-priced deals to keep.",
    )
    arg_parser.add_argument(
        "--local-html",
        type=Path,
        default=None,
        help="Optional local HTML file for offline testing.",
    )
    args = arg_parser.parse_args()
    return run(
        source_url=args.source_url,
        portal_url=args.portal_url,
        output_path=args.output,
        max_deals=args.max_deals,
        local_html=args.local_html,
    )


if __name__ == "__main__":
    raise SystemExit(main())
