# olx_scraper

Downloads **every listing of a given OLX user** to CSV, XLSX or JSON.

Give it a profile link, get back the full set of offers with prices, descriptions, photos and dates:

```bash
python scrape_user.py https://www.olx.pl/oferty/uzytkownik/4gFPi/
```

```
Użytkownik 63079376: 95 ogłoszeń do pobrania.
  pobrano 50/95
  pobrano 95/95

Zapisano 95 ogłoszeń do user_listings.csv
```

(The script's console messages are still in Polish.)

## Why not a plain HTML scraper

OLX search result pages are server-rendered — listings sit in the HTML as `div[data-cy="l-card"]`, and a classic BeautifulSoup scraper will see them.

**User profile pages work differently.** They return ~3 MB of HTML that contains not a single listing card — the list is fetched by JavaScript after the page loads. A scraper based on HTML parsing finds zero results there, and no amount of selector tweaking fixes it.

So this script goes to OLX's public JSON API, which as a bonus returns **more** data than the HTML cards: full descriptions, all photos in high resolution, brand, condition, district and listing expiry dates.

## How it works

The slug in the profile URL is the numeric user ID encoded in **base62** with the alphabet `0-9a-zA-Z`:

```
https://www.olx.pl/oferty/uzytkownik/4gFPi/  →  user_id = 63079376
```

The script decodes the slug and then paginates through `https://www.olx.pl/api/v1/offers/?user_id=<id>`, 50 offers at a time, with a 0.3 s pause between requests.

## Installation

Requires Python 3.9+.

```bash
git clone https://github.com/piotrekbednus/olx_scraper.git
cd olx_scraper
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

On macOS use `python3` — the bare `python` command doesn't exist system-wide, it only appears once the venv is activated.

## Usage

```bash
# full profile URL
python scrape_user.py https://www.olx.pl/oferty/uzytkownik/4gFPi/

# just the slug
python scrape_user.py 4gFPi

# numeric ID, if you already know it
python scrape_user.py 63079376

# Excel under a custom name
python scrape_user.py 4gFPi --format xlsx --out rowery
```

| Option | Default | Description |
|---|---|---|
| `target` | — | profile URL, slug or numeric user ID |
| `--format` | `csv` | `csv`, `xlsx` or `json` |
| `--out` | `user_listings` | output file name without extension |

## Output columns

| Column | Description |
|---|---|
| `ID` | numeric listing ID |
| `Title` | title |
| `Price` | price as a number (0 = no price given) |
| `Currency` | currency, usually `PLN` |
| `Negotiable` | whether the price is negotiable |
| `Condition` | condition: Nowe / Jak nowe / Używane |
| `Brand` | brand, if the seller provided one |
| `City`, `District`, `Region` | location |
| `Created` | date posted (ISO 8601) |
| `Last Refresh` | date of the last refresh |
| `Valid To` | listing expiry date |
| `Item URL` | link to the listing |
| `Photo Count` | number of photos |
| `Photo` | first photo, 1000×1000 |
| `All Photos` | all photos, separated by ` \| ` |
| `Description` | full description, HTML converted to plain text |

The CSV is written as `utf-8-sig`, so Polish characters open correctly in Excel.

## Practical notes

**A 403 from CloudFront is a TLS issue, not a headers issue.** OLX sits behind CloudFront, whose WAF fingerprints the TLS handshake (ClientHello). Since version 3.10 `aiohttp` advertises `http/1.1` in ALPN by default, and that fingerprint is blocked — you get a `403` no matter which headers you send (browser User-Agent, `Accept`, anything). `aiohttp` 3.9 didn't advertise ALPN, which is why on older installs everything "just works".

The script builds its own SSL context without ALPN (`_build_ssl_context()`), so it works on any aiohttp version. For the same reason `curl` gets a `403` — that's an artifact of the tool, not a block on your IP.

**A wrong slug doesn't give a 404.** The API answers `HTTP 200` with an empty list. The script detects this and exits with a readable message instead of writing an empty file.

**The `sellerId` parameter doesn't work.** It looks promising in the API — returns 200 with data — but it is silently ignored and hands back all OLX listings, not that seller's. Filtering works only through `user_id` with the numeric ID.

**Missing data is real.** An empty `Brand` or `Condition` means the seller didn't fill in those fields, not that parsing failed.

## License

MIT

The tool uses OLX's public API and downloads only data that is publicly visible on the site. Responsibility for complying with OLX's terms of service rests with the user.
