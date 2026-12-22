#!/usr/bin/env python3
"""Refresh the README: Google Play apps, quote of the day, "last refreshed" stamp."""

import base64
import html
import json
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
APPS = ROOT / "tools" / "apps.json"
CARDS = ROOT / "assets" / "apps"
DEVELOPER_ID = "5241296680413671492"
APPS_START, APPS_END = "<!-- APPS:START -->", "<!-- APPS:END -->"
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


def fetch_play(path: str) -> str | None:
    req = urllib.request.Request(
        f"https://play.google.com/store/apps/{path}&hl=en&gl=US",
        headers={"User-Agent": "Mozilla/5.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.read().decode()
    except Exception as exc:
        print(f"warning: Play fetch failed for {path}: {exc}", file=sys.stderr)
        return None


def refresh_apps() -> list[dict]:
    """Update tools/apps.json from Google Play; keep cached values on any failure.

    The developer page lists only some titles, so it is used to discover new ones;
    anything it omits has to be added to apps.json by hand (only "id" is required).
    """
    apps = json.loads(APPS.read_text(encoding="utf-8"))
    known = {app["id"] for app in apps}
    listing = fetch_play(f"dev?id={DEVELOPER_ID}") or ""
    for app_id in dict.fromkeys(re.findall(r"/store/apps/details\?id=([\w.]+)", listing)):
        if app_id.startswith("com.congthiep.") and app_id not in known:
            apps.append({"id": app_id})

    for app in apps:
        page = fetch_play(f"details?id={app['id']}")
        if page is None:
            continue
        title = re.search(r'<meta property="og:title" content="([^"]+?) - Apps on Google Play"', page)
        icon = re.search(r'<meta property="og:image" content="([^"=]+)', page)
        installs = re.search(r'\["([\d,.]+[KMB]?\+)",\d+,(\d+),"', page)
        if not (title and icon and installs):
            print(f"warning: unexpected Play page for {app['id']}", file=sys.stderr)
            continue
        app.setdefault("name", html.unescape(title[1]).split(":")[0])
        app.setdefault("game", "/store/apps/category/GAME_" in page)
        app.update(label=installs[1], installs=int(installs[2]), icon=icon[1])

    apps = sorted((a for a in apps if "installs" in a), key=lambda a: -a["installs"])
    APPS.write_text(json.dumps(apps, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return apps


def app_card(app: dict) -> None:
    """Write assets/apps/<id>.svg; keep the previous card if the icon fetch fails."""
    try:
        with urllib.request.urlopen(f"{app['icon']}=s128", timeout=20) as resp:
            mime, data = resp.headers.get_content_type(), resp.read()
    except Exception as exc:
        print(f"warning: icon fetch failed for {app['id']}: {exc}", file=sys.stderr)
        return
    name = html.escape(app["name"])
    if app["installs"] >= 10:  # "0+" and "1+" are noise
        label, color = f"{app['label'].replace(',000+', 'K+')} downloads", "#22D3EE"
    else:
        label, color = "Google Play", "#A78BFA"
    icon = f"data:{mime};base64,{base64.b64encode(data).decode()}"
    card = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 160 172" width="160" height="172">
  <style>text {{ font-family: -apple-system, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; text-anchor: middle; }}</style>
  <rect x="1" y="1" width="158" height="170" rx="18" fill="#0F1527" stroke="{color}" stroke-opacity=".35" stroke-width="1.5"/>
  <clipPath id="c"><rect x="42" y="18" width="76" height="76" rx="18"/></clipPath>
  <image x="42" y="18" width="76" height="76" clip-path="url(#c)" href="{icon}"/>
  <text x="80" y="122" font-size="13" font-weight="700" fill="#F9FAFB">{name}</text>
  <rect x="22" y="136" width="116" height="22" rx="11" fill="{color}" fill-opacity=".14"/>
  <text x="80" y="151" font-size="11" font-weight="600" fill="{color}">{label}</text>
</svg>
'''
    CARDS.mkdir(exist_ok=True)
    (CARDS / f"{app['id']}.svg").write_text(card, encoding="utf-8")


def app_grid(apps: list[dict]) -> str:
    """Centered, borderless row of cards; wraps after six."""
    links = []
    for app in apps:
        app_card(app)
        links.append(
            f'<a href="https://play.google.com/store/apps/details?id={app["id"]}">'
            f'<img src="assets/apps/{app["id"]}.svg" width="15.8%" alt="{html.escape(app["name"])}"/></a>'
        )
    rows = ("\n".join(links[i : i + 6]) for i in range(0, len(links), 6))
    return "<p>\n" + "\n<br/>\n".join(rows) + "\n</p>\n"


def update_count(path: Path, pattern: str, total: int) -> None:
    text = path.read_text(encoding="utf-8")
    new = re.sub(pattern, lambda m: f"{m[1]}{total}{m[2]}", text)
    if new != text:
        path.write_text(new, encoding="utf-8")


def update_apps() -> None:
    apps = refresh_apps()
    games = app_grid([a for a in apps if a["game"]])
    others = app_grid([a for a in apps if not a["game"]])
    body = f"\n### 🎮 Games\n\n{games}\n### 🧰 Apps\n\n{others}"
    text = README.read_text(encoding="utf-8")
    README.write_text(replace_block(text, APPS_START, APPS_END, body), encoding="utf-8")

    total = len(apps)
    update_count(README, r"()\d+(\+apps|\ apps and games)", total)
    update_count(ROOT / "assets" / "hero.svg", r"()\d+( apps &amp; games)", total)
    update_count(ROOT / "assets" / "about.svg", r'(appsOnGooglePlay = <tspan class="n">)\d+(<)', total)
    print(f"updated apps={total}")


def replace_block(text: str, start: str, end: str, body: str) -> str:
    pattern = re.compile(re.escape(start) + ".*?" + re.escape(end), flags=re.DOTALL)
    return pattern.sub(lambda _: start + body + end, text, count=1)


def main() -> None:
    original = README.read_text(encoding="utf-8")
    for marker in (APPS_START, APPS_END, QUOTE_START, QUOTE_END, UPDATED_START, UPDATED_END):
        if marker not in original:
            sys.exit(f"README.md is missing {marker}")

    update_apps()
    original = README.read_text(encoding="utf-8")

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
