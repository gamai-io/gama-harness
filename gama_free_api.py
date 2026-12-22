#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gama_free_api.py — JEDAN modul za SVE besplatne/keyless API-je GAMA sistema.

Upotreba:
  python3 gama_free_api.py list [kategorija]
  python3 gama_free_api.py call <ime> [k=v ...]

Kljucevi (ako API trazi) citaju se iz /etc/gamacode-gateway.env ili ~/.gama_api_keys.env.
Bez vanjskih zavisnosti (urllib).
"""
import os
import re
import sys
import json
import urllib.parse
import urllib.request

UA = {"User-Agent": "Mozilla/5.0 (GAMA)"}


def _key(name):
    v = os.environ.get(name)
    if v:
        return v.strip()
    for fp in ("/etc/gamacode-gateway.env", "/opt/gama-harness/.gama_api_keys.env",
               "/home/ubuntu/.gama_api_keys.env", os.path.expanduser("~/.gama_api_keys.env")):
        try:
            for line in open(fp):
                line = line.strip()
                if line.startswith(name + "="):
                    return line.split("=", 1)[1].strip().strip('"')
        except Exception:
            pass
    return ""


# name: (kategorija, url_template, method, key_env, note)
CATALOG = {
    # --- 1. KURSEVI (keyless) ---
    "frankfurter": ("kurs", "https://api.frankfurter.dev/v2/rates?base={base}&quotes={quotes}", "GET", None, "ECB+84 CB"),
    "frankfurter_rate": ("kurs", "https://api.frankfurter.dev/v2/rate/{base}/{quote}", "GET", None, ""),
    "frankfurter_currencies": ("kurs", "https://api.frankfurter.dev/v2/currencies", "GET", None, ""),
    "ecb_xml": ("kurs", "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml", "GET", None, "ECB dnevni XML"),
    "cbbh": ("kurs", "https://cbbh.ba/CurrencyExchange/GetJson?date={date}%2000%3A00%3A00", "GET", None, "Centralna banka BiH"),
    "erapi": ("kurs", "https://open.er-api.com/v6/latest/{base}", "GET", None, "~160 valuta uklj BAM"),
    "fawazahmed": ("kurs", "https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/{base}.json", "GET", None, "200+ fiat+kripto"),
    "nbp": ("kurs", "https://api.nbp.pl/api/exchangerates/rates/A/{ccy}/?format=json", "GET", None, "PLN ~30 valuta"),
    "snb": ("kurs", "https://data.snb.ch/api/cube/devkua/data/json/en", "GET", None, "CHF zvanicni"),
    "norges": ("kurs", "https://data.norges-bank.no/api/data/EXR/B.{ccy}.NOK.SP?format=json&startPeriod=2026-09-01", "GET", None, "NOK"),
    "irfanokr": ("kurs", "https://cdn.jsdelivr.net/gh/irfanokr/currency-api@main/v1/currencies/{base}.json", "GET", None, "170+ valuta"),
    "fxratesapi": ("kurs", "https://api.fxratesapi.com/latest?base={base}&currencies={quotes}", "GET", None, "keyless, radi"),
    "fxratesapi_hist": ("kurs", "https://api.fxratesapi.com/historical?date={date}&base={base}&currencies={quotes}", "GET", None, ""),
    "fxratesapi_convert": ("kurs", "https://api.fxratesapi.com/convert?from={base}&to={quote}&amount={amount}", "GET", None, ""),
    "allrates": ("kurs", "https://cdn.jsdelivr.net/gh/AllRates-Today/central-bank-exchange-rates@main/data/{cb}/latest.json", "GET", None, "102 centralne banke"),
    # --- 2. UVOZ / TRGOVINA ---
    "eurostat": ("trgovina", "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/{dataset}?format=JSON", "GET", None, "JSON-stat 2.0"),
    "oec": ("trgovina", "https://api-v2.oec.world/tesseract/data.jsonrecords?cube=trade_i_baci_a_22&drilldowns={drill}&measures=Trade+Value", "GET", None, "OEC BACI"),
    "sourcelucid": ("trgovina", "https://sourcelucid.com/api/v1/trade-data/{hsCode}", "GET", None, "US uvoz po HS"),
    "us_census": ("trgovina", "https://api.census.gov/data/timeseries/intltrade/imports/hs?get=I_COMMODITY,I_COMMODITY_LDESC,GEN_VAL_MO&time={time}&I_COMMODITY={hs}", "GET", None, "US Census intltrade"),
    "tariffcodecheck": ("trgovina", "https://tariffcodecheck.com/api/hs/{hs}", "GET", None, "HS6/HTS opis+carine"),
    "tariffcodecheck_s": ("trgovina", "https://tariffcodecheck.com/api/search?q={q}", "GET", None, ""),
    "worldtradeflows": ("trgovina", "https://www.worldtradeflows.com/data/products/{slug}.json", "GET", None, "CEPII BACI HS6"),
    "comtrade": ("trgovina", "https://comtradeapi.un.org/public/v1/preview/C/A/HS?reporterCode={rep}&cmdCode={hs}&period={year}", "GET", None, "UN Comtrade preview"),
    "wits": ("trgovina", "https://wits.worldbank.org/API/V1/wits/datasource/trn/reporter/{rep}/year/{year}/trade-type/import/", "GET", None, "World Bank WITS"),
    # --- 3. CIJENE / SIROVINE / METALI ---
    "croncopia": ("cijene", "https://croncopia.com/metals/{series}.json", "GET", None, "metali no-key"),
    "oilpriceapi": ("cijene", "https://api.oilpriceapi.com/v1/demo/prices", "GET", None, "nafta demo no-key"),
    "metalmarket": ("cijene", "https://metalmarket.cash/api/v1/prices", "GET", None, "keyless metali"),
    "metalmarket_hist": ("cijene", "https://metalmarket.cash/api/v1/prices/{metal}/history?days={days}", "GET", None, ""),
    "shaq_sfx": ("cijene", "https://search.shaq-logistics.com/api/freight-index", "GET", None, "vozarine indeks"),
    "freightos": ("cijene", "https://ship.freightos.com/api/shippingCalculator?loadtype=boxes&weight={weight}&origin={origin}&destination={destination}", "GET", None, "kontejneri"),
    "tradingeconomics": ("cijene", "https://tradingeconomics.com/commodity/hrc-steel", "GET", None, "web pregled"),
    # --- 4. CARINE / TARIFE ---
    "tariffstool": ("carine", "https://www.tariffstool.com/api/v1/rates?country={country}", "GET", None, "US tarife"),
    "eu_taric": ("carine", "https://trade.ec.europa.eu/access-to-markets/en/results?q={q}", "GET", None, "EU TARIC web"),
    "wto_wtp": ("carine", "https://ttd.wto.org/en/profiles/{country}", "GET", None, "WTO profil web"),
    # --- 5. TENDERI / NABAVKE ---
    "vies": ("tenderi", "https://ec.europa.eu/taxation_customs/vies/rest-api/ms/{cc}/vat/{vat}", "GET", None, "EU VAT validacija"),
    "ted_eu": ("tenderi", "https://api.ted.europa.eu/v3/notices/search", "POST", None, "EU tendere (POST)"),
    "enabavke": ("tenderi", "https://open.ejn.gov.ba/{ent}", "GET", None, "BiH javne nabavke"),
    # --- 6. WEB / PRETRAGA / SADRZAJ (keyless) ---
    "wikipedia": ("web", "https://{lang}.wikipedia.org/api/rest_v1/page/summary/{title}", "GET", None, "sažetak"),
    "wikipedia_search": ("web", "https://{lang}.wikipedia.org/w/api.php?action=query&list=search&srsearch={q}&format=json&srlimit={n}", "GET", None, ""),
    "jina_reader": ("web", "https://r.jina.ai/{url}", "GET", None, "cist markdown (JS/PDF)"),
    "ddg_html": ("web", "https://html.duckduckgo.com/html/?q={q}", "GET", None, "DuckDuckGo"),
    "search_marginalia": ("web", "https://search.marginalia.nu/search?query={q}", "GET", None, "indie web"),
    "google_news": ("web", "https://news.google.com/rss/search?q={q}&hl=bs", "GET", None, "RSS vijesti"),
    "openlibrary": ("web", "https://openlibrary.org/search.json?q={q}&limit={n}", "GET", None, "knjige"),
    "radio_browser": ("web", "https://de1.api.radio-browser.info/json/stations/search?name={q}&limit={n}", "GET", None, "radio stanice"),
    "hackernews": ("web", "https://hacker-news.firebaseio.com/v0/topstories.json", "GET", None, "HN top"),
    "devto": ("web", "https://dev.to/api/articles?per_page={n}", "GET", None, "dev clanci"),
    "quotable": ("web", "https://api.quotable.io/random", "GET", None, "citat"),
    # --- 7. GEO / VRIJEME / DRZAVE ---
    "open_meteo": ("geo", "https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&current_weather=true", "GET", None, "vrijeme"),
    "restcountries": ("geo", "https://restcountries.com/v3.1/name/{q}", "GET", None, "drzave"),
    "nominatim": ("geo", "https://nominatim.openstreetmap.org/search?q={q}&format=json&limit={n}", "GET", None, "OSM geokod"),
    "worldtimeapi": ("geo", "https://worldtimeapi.org/api/timezone/{tz}", "GET", None, "vreme zona"),
    "ip_api": ("geo", "http://ip-api.com/json/{ip}", "GET", None, "IP lokacija"),
    # --- 8. BIH / BALKAN ---
    "olx": ("balkan", "https://www.olx.ba/api/search?q={q}&page=1", "GET", None, "OLX.ba keyless"),
    "cbbh_hist": ("balkan", "https://cbbh.ba/CurrencyExchange/GetJson?date={date}%2000%3A00%3A00", "GET", None, ""),
    # --- 9. AI / MEDIJI (keyed, ali besplatno) ---
    "firecrawl": ("web2", "https://api.firecrawl.dev/v2/search", "POST", "FIRECRAWL_API_KEY", "web pretraga"),
    "tavily": ("web2", "https://api.tavily.com/search", "POST", "TAVILY_API_KEY", "web pretraga"),
    "serpapi": ("web2", "https://serpapi.com/search.json?engine=google&q={q}", "GET", "SERPAPI_API_KEY", "Google"),
    "tmdb": ("mediji", "https://api.themoviedb.org/3/search/movie?api_key={key}&query={q}&language=bs", "GET", "TMDB_API_KEY", "filmovi"),
    "omdb": ("mediji", "https://www.omdbapi.com/?apikey={key}&t={q}", "GET", "OMDB_API_KEY", "filmovi"),
    "rawg": ("mediji", "https://api.rawg.io/api/games?key={key}&search={q}", "GET", "RAWG_API_KEY", "igre"),
    "watchmode": ("mediji", "https://api.watchmode.com/v1/search/?apiKey={key}&search_field=name&search_value={q}", "GET", "WATCHMODE_API_KEY", "streaming"),
    "pexels": ("mediji", "https://api.pexels.com/v1/search?query={q}&per_page={n}", "GET", "PEXELS_API_KEY", "fotke"),
    "jamendo": ("mediji", "https://api.jamendo.com/v3.0/tracks/?client_id={key}&search={q}&limit={n}", "GET", "JAMENDO_CLIENT_ID", "muzika"),
    "coingecko": ("cijene", "https://api.coingecko.com/api/v3/simple/price?ids={ids}&vs_currencies={vs}", "GET", None, "kripto"),
    "exchangerate_host": ("kurs", "https://api.exchangerate.host/latest?base={base}&symbols={quotes}", "GET", None, "FX (trazi kljuc)"),
    "metals_api": ("cijene", "https://www.metals-api.com/api/latest?access_key={key}&base={base}&symbols={quotes}", "GET", "METALS_API_KEY", "LME metali"),
    "api_ninjas": ("cijene", "https://api.api-ninjas.com/api/commodityprice?name={name}", "GET", "API_NINJAS_KEY", "sirovine"),
    "fred": ("trgovina", "https://api.stlouisfed.org/fred/series/observations?series_id={series}&api_key={key}&file_type=json", "GET", "FRED_API_KEY", "St.Louis Fed"),
    "imf_pcps": ("cijene", "https://data.imf.org/api/v1/pcps", "GET", None, "IMF primarne robe"),
    "frankfurter_bam": ("kurs", "https://api.frankfurter.dev/v2/rate/EUR/BAM", "GET", None, "EUR->BAM fiks"),
    "erapi_bam": ("kurs", "https://open.er-api.com/v6/latest/BAM", "GET", None, ""),
    "cbbh_csv": ("kurs", "https://cbbh.ba/CurrencyExchange/GetCsv?date={date}%2000%3A00%3A00", "GET", None, ""),
    "eu_oil": ("cijene", "https://energy.ec.europa.eu/data-and-analysis/weekly-oil-bulletin_en", "GET", None, "EU gorivo"),
    "worldbank_pink": ("cijene", "https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/related/CMO-Historical-Data-Monthly.xlsx", "GET", None, "WB sirovine"),
    "owid": ("trgovina", "https://ourworldindata.org/grapher/{slug}.csv", "GET", None, "OWID CSV"),
    "cefta": ("trgovina", "https://transparency.cefta.int/TradeStatistics/TradeInGoods", "GET", None, "CEFTA"),
    "bhas": ("trgovina", "https://bhas.gov.ba", "GET", None, "BHAS web"),
    "trademap": ("trgovina", "https://www.trademap.org", "GET", None, "ITC web"),
    "eurostat_comext": ("trgovina", "https://ec.europa.eu/eurostat/api/comext/dissemination/statistics/1.0/data/{ds}?format=JSON", "GET", None, ""),
    "nws": ("geo", "https://api.weather.gov/points/{lat},{lon}", "GET", None, "US vrijeme"),
    "wikidata": ("web", "https://www.wikidata.org/w/api.php?action=wbsearchentities&search={q}&language=bs&format=json", "GET", None, ""),
    "openfoodfacts": ("web", "https://world.openfoodfacts.org/cgi/search.pl?search_terms={q}&json=1", "GET", None, "proizvodi"),
    "github_search": ("web", "https://api.github.com/search/repositories?q={q}", "GET", None, "GitHub"),
    "urlhaus": ("web", "https://urlhaus-api.abuse.ch/v1/urls/recent/", "GET", None, "sigurnost"),
    "qrserver": ("web", "https://api.qrserver.com/v1/create-qr-code/?size=300x300&data={q}", "GET", None, "QR"),
    "isitup": ("web", "https://isitup.org/{q}.json", "GET", None, "provjera sajta"),
    "screenshotapi": ("web", "https://api.screenshotone.com/take?url={q}", "GET", None, "screenshot (key)"),
}


def _fmt_url(tmpl, params):
    try:
        return tmpl.format(**params)
    except KeyError as e:
        return None


def call(name, params=None, timeout=30):
    params = dict(params or {})
    if name not in CATALOG:
        return {"ok": False, "err": "nepoznat api: %s" % name}
    cat, tmpl, method, keyenv, note = CATALOG[name]
    if keyenv:
        k = _key(keyenv)
        if not k:
            return {"ok": False, "err": "nema kljuca %s" % keyenv, "api": name}
        params.setdefault("key", k)
    # defaulti
    params.setdefault("lang", "bs")
    params.setdefault("n", 5)
    url = _fmt_url(tmpl, params)
    if not url:
        return {"ok": False, "err": "nedostaju parametri za %s" % name, "api": name}
    try:
        if method == "POST":
            body = json.dumps(params.get("body") or {}).encode()
            req = urllib.request.Request(url, data=body, headers=dict(UA, **{"Content-Type": "application/json"}))
        else:
            headers = dict(UA)
            if keyenv == "PEXELS_API_KEY":
                headers["Authorization"] = params.get("key", "")
            req = urllib.request.Request(url, headers=headers)
        raw = urllib.request.urlopen(req, timeout=timeout).read()
        try:
            data = json.loads(raw.decode("utf-8", "replace"))
        except Exception:
            data = raw.decode("utf-8", "replace")[:6000]
        return {"ok": True, "api": name, "cat": cat, "url": url, "data": data}
    except Exception as e:
        return {"ok": False, "api": name, "url": url, "err": str(e)[:200]}


def main():
    args = sys.argv[1:]
    if not args or args[0] in ("list", "ls"):
        cats = {}
        for n, (c, *_ ) in CATALOG.items():
            cats.setdefault(c, []).append(n)
        if len(args) > 1:
            c = args[1]
            print(json.dumps({c: cats.get(c, [])}, ensure_ascii=False, indent=1))
        else:
            print(json.dumps({"ukupno": len(CATALOG),
                              "po_kategoriji": {k: len(v) for k, v in sorted(cats.items())},
                              "kategorije": {k: v for k, v in sorted(cats.items())}},
                             ensure_ascii=False, indent=1))
        return
    if args[0] == "call" and len(args) >= 2:
        name = args[1]
        p = {}
        for kv in args[2:]:
            if "=" in kv:
                k, v = kv.split("=", 1)
                p[k] = v
        print(json.dumps(call(name, p), ensure_ascii=False)[:8000])
        return
    print(json.dumps({"err": "upotreba: list [kat] | call <ime> k=v ...", "ukupno": len(CATALOG)}))


if __name__ == "__main__":
    main()
