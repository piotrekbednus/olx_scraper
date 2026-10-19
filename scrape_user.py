"""Scrape every listing belonging to a single OLX user.

HTML scrapers only work on OLX search results, which are rendered server-side
as `div[data-cy="l-card"]` elements. User profile pages
(/oferty/uzytkownik/<slug>/) are client-rendered — their HTML contains no
listing cards at all. This script goes to OLX's JSON API instead, which returns
richer data than the HTML cards anyway.

Usage:
    python scrape_user.py https://www.olx.pl/oferty/uzytkownik/4gFPi/
    python scrape_user.py 4gFPi --format xlsx --out rowery
    python scrape_user.py 63079376 --format json
"""

import argparse
import asyncio
import html
import re
import ssl
import sys
from typing import Any, Optional

import aiohttp
import pandas as pd

API_URL = "https://www.olx.pl/api/v1/offers/"
PAGE_SIZE = 50

# OLX encodes the numeric user id into the profile URL slug using base62 with
# this alphabet (digits, then lowercase, then uppercase). Verified by decoding
# offer-id slugs back to the numeric ids the API reports.
_BASE62_ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"

_TAG_RE = re.compile(r"<[^>]+>")


def _build_ssl_context() -> ssl.SSLContext:
    """SSL context without ALPN, which is what keeps OLX from returning 403.

    OLX sits behind CloudFront, whose WAF fingerprints the TLS ClientHello.
    aiohttp 3.10+ advertises ALPN `http/1.1` by default and that fingerprint is
    blocked outright — every request comes back 403 no matter which HTTP
    headers you send. aiohttp 3.9 did not advertise ALPN, which is why older
    installs appear to "just work". Building the context ourselves keeps the
    script working across aiohttp versions.

    OpenSSL 3.5+ (e.g. Homebrew Python 3.14) also offers the post-quantum
    X25519MLKEM768 key share in its TLS 1.3 ClientHello, and that fingerprint
    is blocked too. Python 3.14 cannot choose key groups from code, so the
    connection is capped at TLS 1.2, which has no such key share.
    """
    context = ssl.create_default_context()
    context.maximum_version = ssl.TLSVersion.TLSv1_2
    return context


def decode_slug(slug: str) -> int:
    """Decode an OLX base62 profile slug into the numeric user id."""
    value = 0
    for char in slug:
        try:
            value = value * 62 + _BASE62_ALPHABET.index(char)
        except ValueError:
            raise ValueError(f"Znak {char!r} nie należy do alfabetu OLX base62.")
    return value


def resolve_user_id(target: str) -> int:
    """Accept a full profile URL, a bare slug, or an already-numeric user id."""
    target = target.strip()

    match = re.search(r"/uzytkownik/([^/?#]+)", target)
    if match:
        target = match.group(1)

    if target.isdigit():
        return int(target)
    return decode_slug(target)


def _strip_html(text: Optional[str]) -> str:
    """OLX returns descriptions as HTML fragments; flatten them to plain text."""
    if not text:
        return ""
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    text = _TAG_RE.sub("", text)
    return html.unescape(text).strip()


def _param(offer: dict, key: str) -> Any:
    for param in offer.get("params") or []:
        if param.get("key") == key:
            return param.get("value")
    return None


def _photo_urls(offer: dict, size: str = "1000x1000") -> list[str]:
    """Photo links carry a {width}x{height} placeholder that must be filled in."""
    return [
        (photo.get("link") or "").replace("{width}x{height}", size)
        for photo in offer.get("photos") or []
        if photo.get("link")
    ]


def _process_offer(offer: dict) -> dict:
    price = _param(offer, "price") or {}
    state = _param(offer, "state") or {}
    brand = _param(offer, "brand") or {}
    location = offer.get("location") or {}
    photos = _photo_urls(offer)

    return {
        "ID": offer.get("id"),
        "Title": offer.get("title", ""),
        "Price": price.get("value") or 0,
        "Currency": price.get("currency", ""),
        "Negotiable": bool(price.get("negotiable")),
        "Condition": state.get("label", ""),
        "Brand": brand.get("label", ""),
        "City": (location.get("city") or {}).get("name", ""),
        "District": (location.get("district") or {}).get("name", ""),
        "Region": (location.get("region") or {}).get("name", ""),
        "Created": offer.get("created_time", ""),
        "Last Refresh": offer.get("last_refresh_time", ""),
        "Valid To": offer.get("valid_to_time", ""),
        "Item URL": offer.get("url", ""),
        "Photo Count": len(photos),
        "Photo": photos[0] if photos else "",
        "All Photos": " | ".join(photos),
        "Description": _strip_html(offer.get("description")),
    }


async def fetch_user_offers(user_id: int) -> list[dict]:
    """Page through the API until every offer for the user has been collected."""
    offers: list[dict] = []
    offset = 0
    total: Optional[int] = None

    connector = aiohttp.TCPConnector(ssl=_build_ssl_context())
    async with aiohttp.ClientSession(connector=connector) as session:
        while True:
            params = {"offset": offset, "limit": PAGE_SIZE, "user_id": user_id}
            async with session.get(API_URL, params=params) as response:
                if response.status == 403:
                    raise RuntimeError(
                        "OLX API zwróciło HTTP 403 — żądanie zablokował WAF CloudFronta. "
                        "Zwykle oznacza to zmianę odcisku TLS; sprawdź _build_ssl_context()."
                    )
                if response.status != 200:
                    raise RuntimeError(f"OLX API zwróciło HTTP {response.status}")
                payload = await response.json()

            batch = payload.get("data") or []
            if total is None:
                total = (payload.get("metadata") or {}).get("total_elements", 0)
                print(f"Użytkownik {user_id}: {total} ogłoszeń do pobrania.")

            # Guard against a user id that matches nothing: the API answers 200
            # with an empty list rather than a 404.
            if not batch:
                break

            offers.extend(batch)
            print(f"  pobrano {len(offers)}/{total}")

            if len(offers) >= total:
                break
            offset += PAGE_SIZE
            await asyncio.sleep(0.3)  # be polite between pages

    return offers


def export(df: pd.DataFrame, filename: str, fmt: str) -> str:
    path = f"{filename}.{fmt}"
    if fmt == "csv":
        df.to_csv(path, index=False, encoding="utf-8-sig")
    elif fmt == "xlsx":
        df.to_excel(path, index=False)
    elif fmt == "json":
        df.to_json(path, orient="records", indent=2, force_ascii=False)
    else:
        raise ValueError(f"Nieobsługiwany format: {fmt}")
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("target", help="URL profilu OLX, slug (np. 4gFPi) lub numeryczne ID użytkownika")
    parser.add_argument("--format", default="csv", choices=["csv", "xlsx", "json"], help="format wyjściowy (domyślnie csv)")
    parser.add_argument("--out", default="user_listings", help="nazwa pliku bez rozszerzenia")
    args = parser.parse_args()

    try:
        user_id = resolve_user_id(args.target)
    except ValueError as exc:
        sys.exit(f"Nie udało się odczytać ID użytkownika: {exc}")

    offers = asyncio.run(fetch_user_offers(user_id))
    if not offers:
        sys.exit(f"Brak ogłoszeń dla użytkownika {user_id}. Sprawdź URL profilu.")

    df = pd.DataFrame([_process_offer(offer) for offer in offers])
    path = export(df, args.out, args.format)
    print(f"\nZapisano {len(df)} ogłoszeń do {path}")


if __name__ == "__main__":
    main()
