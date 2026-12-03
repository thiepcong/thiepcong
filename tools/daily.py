#!/usr/bin/env python3
"""Refresh the README quote of the day and the "last refreshed" stamp."""

import json
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

README = Path(__file__).resolve().parent.parent / "README.md"
QUOTE_START, QUOTE_END = "<!-- QUOTE:START -->", "<!-- QUOTE:END -->"
UPDATED_START, UPDATED_END = "<!-- UPDATED:START -->", "<!-- UPDATED:END -->"


def fetch_quote() -> tuple[str, str] | None:
    req = urllib.request.Request(
        "https://zenquotes.io/api/random",
        headers={"User-Agent": "thiepcong-profile"},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.load(resp)
        quote, author = data[0]["q"].strip(), data[0]["a"].strip()
    except Exception as exc:  # network, JSON, or shape errors
        print(f"warning: quote fetch failed: {exc}", file=sys.stderr)
        return None
    if author == "zenquotes.io":
        print("warning: zenquotes rate limit hit", file=sys.stderr)
        return None
    return quote, author


def replace_block(text: str, start: str, end: str, body: str) -> str:
    pattern = re.compile(re.escape(start) + ".*?" + re.escape(end), flags=re.DOTALL)
    return pattern.sub(lambda _: start + body + end, text, count=1)


def main() -> None:
    original = README.read_text(encoding="utf-8")
    for marker in (QUOTE_START, QUOTE_END, UPDATED_START, UPDATED_END):
        if marker not in original:
            sys.exit(f"README.md is missing {marker}")

    # The contribution graph buckets commits by UTC day; one refresh per UTC day.
    date = datetime.now(timezone.utc).date().isoformat()
    stamp = f"<sub>Last refreshed: {date} (UTC)</sub>"
    if stamp in original:
        print(f"updated quote=False date={date} (already refreshed today)")
        return

    text = original
    quote = fetch_quote()
    if quote:
        q, a = quote
        text = replace_block(text, QUOTE_START, QUOTE_END, f"\n> *“{q}”*\n>\n> — **{a}**\n")
    text = replace_block(text, UPDATED_START, UPDATED_END, f"\n{stamp}\n")

    README.write_text(text, encoding="utf-8")
    print(f"updated quote={quote is not None} date={date}")


if __name__ == "__main__":
    main()
