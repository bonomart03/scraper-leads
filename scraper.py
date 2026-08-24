"""
scraper.py — Google Maps scraper via Playwright.
Strategy: collect all place URLs first, then navigate to each one directly.
This avoids timing issues with the panel-loading from click events.
"""

import re
import time
import random
import hashlib
import urllib.parse
from typing import Optional

from playwright.sync_api import sync_playwright, Page, BrowserContext
from playwright.sync_api import TimeoutError as PWTimeout

_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/125.0.0.0 Safari/537.36"
)


def _sleep(lo: float = 1.0, hi: float = 3.0) -> None:
    time.sleep(random.uniform(lo, hi))


def _dismiss_cookies(page: Page) -> None:
    for label in ["Aceptar todo", "Accept all", "Aceitar tudo"]:
        try:
            btn = page.get_by_role("button", name=label)
            if btn.is_visible(timeout=2500):
                btn.click()
                _sleep(0.5, 1.0)
                return
        except PWTimeout:
            pass


def _uid(url: str) -> str:
    return hashlib.md5(url.encode()).hexdigest()[:20]


def _coords(url: str) -> tuple[Optional[float], Optional[float]]:
    m = re.search(r"@(-?\d+\.\d+),(-?\d+\.\d+)", url)
    return (float(m.group(1)), float(m.group(2))) if m else (None, None)


# ── Phase 1: collect place URLs from the search results panel ─────────────────

def _collect_place_urls(page: Page, max_results: int) -> list[str]:
    """Scrolls the results feed and harvests every place URL before visiting any."""
    feed = page.locator('div[role="feed"]')
    scroll_rounds = max(4, max_results // 4)

    print(f"  Scrolleando resultados ({scroll_rounds} veces)...")
    for _ in range(scroll_rounds):
        try:
            feed.evaluate("el => el.scrollBy(0, 700)")
            _sleep(0.8, 1.4)
        except Exception:
            break

    cards = page.locator("a.hfpxzc").all()
    urls = []
    for card in cards[:max_results]:
        try:
            href = card.get_attribute("href")
            if href and "/maps/place/" in href:
                urls.append(href)
        except Exception:
            pass

    return urls


# ── Phase 2: extract details from each place page ────────────────────────────

def _extract_details(page: Page) -> Optional[dict]:
    """
    Navigated directly to a place URL.
    Waits for the name to appear, then extracts all fields.
    Returns None if the page doesn't load or has no business name.
    """
    # Wait until the detail panel is ready (name is the first reliable signal)
    try:
        page.wait_for_selector("h1", timeout=10000)
    except PWTimeout:
        return None

    _sleep(1.2, 2.0)  # let phone/address/website elements finish rendering

    # ── Name ──────────────────────────────────────────────────────────────────
    name: Optional[str] = None
    for sel in ["h1.DUwDvf", "h1[class*='fontHeadline']"]:
        try:
            el = page.locator(sel).first
            if el.is_visible(timeout=1500):
                name = el.inner_text().strip()
                if name:
                    break
        except Exception:
            pass
    if not name:
        # Fallback: second h1 (first is "Resultados")
        try:
            h1s = page.locator("h1").all()
            for h in h1s:
                t = h.inner_text().strip()
                if t and t != "Resultados":
                    name = t
                    break
        except Exception:
            pass
    if not name:
        return None

    # ── Category ──────────────────────────────────────────────────────────────
    category: Optional[str] = None
    for sel in ["button.DkEaL", ".skqShb .fontBodyMedium"]:
        try:
            el = page.locator(sel).first
            if el.is_visible(timeout=1500):
                category = el.inner_text().strip() or None
                if category:
                    break
        except Exception:
            pass

    # ── Phone — get from href attribute, not inner text (which is an icon) ───
    phone: Optional[str] = None
    try:
        tel = page.locator("a[href^='tel:']").first
        tel.wait_for(state="attached", timeout=3000)
        raw = tel.get_attribute("href") or ""
        phone = raw.replace("tel:", "").strip() or None
    except Exception:
        pass
    # Fallback: extract number from data-item-id attribute
    if not phone:
        try:
            el = page.locator("[data-item-id^='phone:tel:']").first
            if el.is_visible(timeout=1500):
                did = el.get_attribute("data-item-id") or ""
                phone = did.replace("phone:tel:", "").strip() or None
        except Exception:
            pass

    # ── Address — use .Io6YTe child of the address button ────────────────────
    address: Optional[str] = None
    for sel in [
        "button[data-item-id='address'] .Io6YTe",
        "[data-item-id='address'] .Io6YTe",
        "button[aria-label*='irección'] .Io6YTe",
    ]:
        try:
            el = page.locator(sel).first
            if el.is_visible(timeout=1500):
                address = el.inner_text().strip() or None
                if address:
                    break
        except Exception:
            pass

    # ── Website — presence disqualifies the lead ──────────────────────────────
    website: Optional[str] = None
    for sel in [
        "a[data-item-id='authority']",
        "a[aria-label*='Sitio web']",
        "a[aria-label*='sitio web']",
    ]:
        try:
            el = page.locator(sel).first
            if el.is_visible(timeout=1200):
                href = el.get_attribute("href") or ""
                if href.startswith("http"):
                    website = href
                    break
        except Exception:
            pass

    # ── Rating (stars) ────────────────────────────────────────────────────────
    rating: Optional[float] = None
    for sel in [
        "span[aria-label*='estrellas']",
        "span[aria-label*='stars']",
        "div.F7nice span[aria-hidden='true']",
    ]:
        try:
            el = page.locator(sel).first
            if el.is_visible(timeout=1500):
                label = el.get_attribute("aria-label") or el.inner_text()
                m = re.search(r"(\d+[,\.]\d+)", label)
                if m:
                    rating = float(m.group(1).replace(",", "."))
                    break
        except Exception:
            pass

    # ── User ratings count ────────────────────────────────────────────────────
    user_ratings: Optional[int] = None
    for sel in [
        "button[aria-label*='reseñas']",
        "button[aria-label*='reviews']",
        "span[aria-label*='reseñas']",
        "span[aria-label*='reviews']",
    ]:
        try:
            el = page.locator(sel).first
            if el.is_visible(timeout=1500):
                label = el.get_attribute("aria-label") or ""
                m = re.search(r"([\d.,]+)\s*(?:reseña|review)", label, re.IGNORECASE)
                if m:
                    count_str = m.group(1).replace(".", "").replace(",", "")
                    user_ratings = int(count_str)
                    break
        except Exception:
            pass

    # ── Reviews (up to 3 visible snippets) ───────────────────────────────────
    reviews: list[dict] = []
    try:
        rv_els = page.locator("span.wiI7pd").all()
        for rv_el in rv_els[:3]:
            txt = rv_el.inner_text().strip()
            if txt and len(txt) > 20:
                reviews.append({"text": txt, "author": None})
    except Exception:
        pass

    # Try to attach reviewer names to each review
    if reviews:
        try:
            author_els = page.locator("div.d4r55 .T9yiBb, button.WEBjve").all()
            for i, au_el in enumerate(author_els[:len(reviews)]):
                name_txt = au_el.inner_text().strip()
                if name_txt:
                    reviews[i]["author"] = name_txt
        except Exception:
            pass

    # ── Verified (Google-verified listing) ───────────────────────────────────
    verified: bool = False
    for sel in [
        "img[alt*='verificado']",
        "img[alt*='Verified']",
        "span[aria-label*='verificado']",
        "[data-attrid='kc:/local:trusted']",
    ]:
        try:
            el = page.locator(sel).first
            if el.is_visible(timeout=800):
                verified = True
                break
        except Exception:
            pass

    return {
        "business_name": name,
        "phone":         phone,
        "address":       address,
        "category":      category,
        "website":       website,
        "latitude":      None,
        "longitude":     None,
        "rating":        rating,
        "user_ratings":  user_ratings,
        "reviews":       reviews,
        "verified":      verified,
    }


# ── Public API ────────────────────────────────────────────────────────────────

def search_and_scrape(
    query: str,
    location: str,
    max_results: int = 20,
    headless: bool = False,
) -> list[dict]:
    """
    Phase 1 — collect all place URLs from the search results panel.
    Phase 2 — navigate to each URL, extract full details.
    Returns raw business dicts (including 'website') for downstream filtering.
    """
    raw: list[dict] = []
    encoded = urllib.parse.quote_plus(f"{query} {location}")
    search_url = f"https://www.google.com/maps/search/{encoded}"

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=headless,
            args=["--no-sandbox", "--disable-blink-features=AutomationControlled"],
        )
        ctx: BrowserContext = browser.new_context(
            locale="es-ES",
            user_agent=_UA,
            viewport={"width": 1280, "height": 900},
        )
        ctx.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        )
        page = ctx.new_page()

        # ── Phase 1: collect URLs ─────────────────────────────────────────────
        print(f"  Abriendo: {search_url}")
        page.goto(search_url, wait_until="domcontentloaded", timeout=30000)
        _dismiss_cookies(page)
        _sleep(2.5, 3.5)

        place_urls = _collect_place_urls(page, max_results)
        total = len(place_urls)
        print(f"  {total} negocios encontrados\n")

        # ── Phase 2: visit each place URL ─────────────────────────────────────
        for i, url in enumerate(place_urls, 1):
            place_id = _uid(url)
            print(f"  [{i:>2}/{total}] Visitando negocio...", end=" ", flush=True)

            try:
                page.goto(url, wait_until="domcontentloaded", timeout=20000)
            except Exception as exc:
                print(f">> ERROR navegando: {exc}")
                continue

            details = _extract_details(page)
            if details is None:
                print(">> sin datos")
                continue

            lat, lng = _coords(page.url)
            details["place_id"] = place_id
            details["latitude"] = lat
            details["longitude"] = lng

            name_display = details["business_name"][:40]
            print(f"{name_display}")

            raw.append(details)
            _sleep(1.5, 3.0)

        browser.close()

    return raw
