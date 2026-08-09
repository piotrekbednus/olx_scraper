# olx_scraper

Pobiera **wszystkie ogłoszenia wybranego użytkownika OLX** do CSV, XLSX lub JSON.

Podajesz link do profilu, dostajesz komplet ofert z cenami, opisami, zdjęciami i datami:

```bash
python scrape_user.py https://www.olx.pl/oferty/uzytkownik/4gFPi/
```

```
Użytkownik 63079376: 95 ogłoszeń do pobrania.
  pobrano 50/95
  pobrano 95/95

Zapisano 95 ogłoszeń do user_listings.csv
```

## Dlaczego nie zwykły scraper HTML

Strony wyników wyszukiwania OLX są renderowane serwerowo — ogłoszenia siedzą w HTML-u jako `div[data-cy="l-card"]` i klasyczny scraper na BeautifulSoup je zobaczy.

**Strony profilu użytkownika działają inaczej.** Zwracają ~3 MB HTML-a, w którym nie ma ani jednej karty ogłoszenia — lista dociągana jest JavaScriptem już po załadowaniu strony. Scraper oparty na parsowaniu HTML-a znajdzie tam zero wyników i nie da się tego obejść dobieraniem selektorów.

Ten skrypt idzie więc do publicznego API JSON OLX, które przy okazji zwraca **więcej** danych niż karty HTML: pełne opisy, wszystkie zdjęcia w wysokiej rozdzielczości, markę, stan, dzielnicę i daty ważności ogłoszeń.

## Jak to działa

Slug w URL-u profilu to numeryczne ID użytkownika zakodowane **base62** z alfabetem `0-9a-zA-Z`:

```
https://www.olx.pl/oferty/uzytkownik/4gFPi/  →  user_id = 63079376
```

Skrypt dekoduje slug, a następnie stronicuje po `https://www.olx.pl/api/v1/offers/?user_id=<id>` po 50 ofert na raz, z pauzą 0,3 s między żądaniami.

## Instalacja

Wymagany Python 3.9+.

```bash
git clone https://github.com/piotrekbednus/olx_scraper.git
cd olx_scraper
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

Na macOS używaj `python3` — komenda `python` nie istnieje w systemie, pojawia się dopiero po aktywacji venv.

## Użycie

```bash
# pełny URL profilu
python scrape_user.py https://www.olx.pl/oferty/uzytkownik/4gFPi/

# sam slug
python scrape_user.py 4gFPi

# numeryczne ID, jeśli już je znasz
python scrape_user.py 63079376

# Excel pod własną nazwą
python scrape_user.py 4gFPi --format xlsx --out rowery
```

| Opcja | Domyślnie | Opis |
|---|---|---|
| `target` | — | URL profilu, slug albo numeryczne ID użytkownika |
| `--format` | `csv` | `csv`, `xlsx` lub `json` |
| `--out` | `user_listings` | nazwa pliku wyjściowego bez rozszerzenia |

## Kolumny w wyniku

| Kolumna | Opis |
|---|---|
| `ID` | numeryczne ID ogłoszenia |
| `Title` | tytuł |
| `Price` | cena jako liczba (0 = brak ceny) |
| `Currency` | waluta, zwykle `PLN` |
| `Negotiable` | czy cena do negocjacji |
| `Condition` | stan: Nowe / Jak nowe / Używane |
| `Brand` | marka, jeśli sprzedający ją podał |
| `City`, `District`, `Region` | lokalizacja |
| `Created` | data wystawienia (ISO 8601) |
| `Last Refresh` | data ostatniego odświeżenia |
| `Valid To` | data wygaśnięcia ogłoszenia |
| `Item URL` | link do ogłoszenia |
| `Photo Count` | liczba zdjęć |
| `Photo` | pierwsze zdjęcie, 1000×1000 |
| `All Photos` | wszystkie zdjęcia, rozdzielone ` \| ` |
| `Description` | pełny opis, HTML zamieniony na czysty tekst |

CSV zapisywany jest w `utf-8-sig`, więc polskie znaki otworzą się poprawnie w Excelu.

## Uwagi praktyczne

**403 z CloudFronta to kwestia TLS, nie nagłówków.** OLX stoi za CloudFrontem, którego WAF rozpoznaje odcisk uścisku TLS (ClientHello). `aiohttp` od wersji 3.10 domyślnie ogłasza w ALPN `http/1.1` i taki odcisk jest blokowany — dostajesz `403` niezależnie od tego, jakie nagłówki wyślesz (User-Agent przeglądarki, `Accept`, cokolwiek). `aiohttp` 3.9 ALPN nie ogłaszał, dlatego na starszych instalacjach wszystko „po prostu działa".

Skrypt buduje własny kontekst SSL bez ALPN (`_build_ssl_context()`), więc działa na każdej wersji aiohttp. Z tego samego powodu `curl` dostaje `403` — to artefakt narzędzia, a nie blokada twojego IP.

**Błędny slug nie daje 404.** API odpowiada `HTTP 200` z pustą listą. Skrypt to wykrywa i kończy się czytelnym komunikatem zamiast zapisać pusty plik.

**Parametr `sellerId` nie działa.** W API wygląda obiecująco — zwraca 200 z danymi — ale jest po cichu ignorowany i oddaje wszystkie ogłoszenia OLX, nie tego sprzedającego. Filtrowanie działa wyłącznie przez `user_id` z numerycznym ID.

**Braki w danych są prawdziwe.** Puste `Brand` czy `Condition` oznaczają, że sprzedający nie wypełnił tych pól, a nie że parsowanie zawiodło.

## Licencja

MIT

Narzędzie korzysta z publicznego API OLX i pobiera wyłącznie dane widoczne publicznie na stronie. Odpowiedzialność za zgodność użycia z regulaminem OLX spoczywa na użytkowniku.
