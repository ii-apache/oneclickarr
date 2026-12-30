"""The prices on the Compare page, read from the companies' own pages.

choose.json says for each company which page to read and what to look for there. A price that can't be read,
or that can't be right, never replaces the last good one: the page shows from which day each price is.
"""
import concurrent.futures
import contextlib
import gzip
import html
import json
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.request

log = logging.getLogger("prices")
FRESH, AGAIN = 6 * 3600, 10 * 60  # read by itself after 6 hours, and on the button after 10 minutes
RATES = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
LARGEST = 4_000_000
SIGNS = {"$": "$", "US$": "$", "€": "€", "EUR": "€", "£": "£"}
AMOUNT = r"\d{1,4}(?:[.,]\d{1,2})?(?![\d.,]*\d)"
MONEY = rf"(?:(?:US\$|[$€£])\s?{AMOUNT}|{AMOUNT}\s?(?:€|£|EUR\b))"
# Companies often print the old price beside the new one, in any order. All of them are taken, and the lowest counts.
BETWEEN = r"(?:[^\w$€£/]|\b(?:old|sale|regular|price|now|was)\b){0,12}"
TOTALS = rf"{MONEY}(?:{BETWEEN}{MONEY}){{0,2}}"
MONTHLY = rf"{MONEY}(?:(?:\s?/\s?mo\b)?{BETWEEN}{MONEY}){{0,2}}"
WORDS = {"total": TOTALS, "month": MONTHLY, "single": MONTHLY, "renew": MONEY, "deal": MONTHLY, "months": r"\d{1,2}", "every": r"\d{1,2}", "extra": r"\d{1,2}"}


class OnlySafe(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith("https://"):
            raise urllib.error.URLError("sent on to a page without encryption")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url):
    ask = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; OneClickarr price check)", "Accept": "text/html,application/xml;q=0.9,*/*;q=0.5", "Accept-Language": "en-US,en;q=0.9"})
    with urllib.request.build_opener(OnlySafe).open(ask, timeout=12) as got:
        body = got.read(LARGEST)
        if got.headers.get("Content-Encoding") == "gzip":
            body = gzip.decompress(body)
        return body.decode(got.headers.get_content_charset() or "utf-8", errors="replace")


def words_of(page):
    """The text a person sees, on one line."""
    page = re.sub(r"(?is)<(script|style|noscript|template|svg|s|del|strike)\b[^>]*>.*?</\1\s*>", " ", page)
    page = re.sub(r"(?s)<!--.*?-->|<[^>]*>", " ", page)
    page = re.sub(r"\s+", " ", html.unescape(page))
    return re.sub(r"(\d) ([.,]\d\d)(?!\d)", r"\1\2", page)  # some print the cents apart, in smaller letters


def amounts(text):
    """[(sign, number)] of every price in a piece of text."""
    out = []
    for piece in re.findall(MONEY, text):
        sign = re.search(r"US\$|[$€£]|EUR", piece).group()
        out.append((SIGNS[sign], float(re.search(r"[\d.,]+", piece).group().replace(",", "."))))
    return out


def look(rule, text):
    """What one rule finds on a page, or None. <total> and the like in a rule stand for the things in WORDS."""
    pattern = re.sub(r"<(\w+)>", lambda m: f"(?P<{m[1]}>{WORDS[m[1]]})", rule["find"])
    got = re.search(pattern, text, re.I)
    if not got:
        return None
    out = {k: v for k, v in rule.items() if k not in ("find", "or")}
    for key, value in got.groupdict().items():
        if value is None:
            continue
        if key in ("months", "every", "extra"):
            out[key] = int(value)
        else:
            found = amounts(value)
            out["sign"] = found[0][0]
            out[key], out["was"] = min(n for _, n in found), max(n for _, n in found) if key == "total" else out.get("was")
    if out.get("extra"):
        out["months"] = out.get("months", 0) + out["extra"]
    if "or" in rule:  # the price of a single month, beside the price for longer
        out["single"] = (look({"find": rule["or"]}, text) or {}).get("single")
    return out


def money(sign, number):
    return f"{sign}{number:.2f}".removesuffix(".00")


def span(months, first=False):
    if months % 12 == 0 and (not first or months == 12):
        return "year" if months == 12 else f"{months // 12} years"
    return "month" if months == 1 else f"{months} months"


def put(got, dollars):
    """What the page shows and sorts by, out of what was found."""
    sign, months = got["sign"], got.get("months") or 1
    total = got.get("total")
    each = total / months if total else got["month"]
    lasting, every = got.get("renew"), got.get("every") or 12
    if lasting is None and got.get("same"):
        lasting, every = total or got["month"] * months, months
    if lasting is None and got.get("old_later"):
        lasting, every = got["was"], months
    if total and got.get("same"):
        price = f"{money(sign, total)} a year" if months == 12 else f"{money(sign, total)} every {span(months)}"
    elif total:
        price = f"{money(sign, total)} for the first {span(months, True)}"
    else:
        price = f"{money(sign, each)} a month" + (f", paid for {span(months)} at once".replace("for year", "for a year") if months > 1 else "")
    if got.get("single") and got["single"] > each:
        price += f", or {money(sign, got['single'])} for a single month"
    out = {"price": price, "start": round(each * dollars[sign], 2)}
    if lasting is not None:
        out["year"] = round(lasting / every * 12 * dollars[sign], 2)
        about = got.get("same") and not total and months > 1  # worked out from a rounded price a month
        out["later"] = (f"About {sign}{lasting:.0f} " if about else f"{money(sign, lasting)} ") + ("a year" if every == 12 else "a month" if every == 1 else f"every {span(every)}")
    return out


def believable(new, old):
    """A page that changed can make a rule read the wrong number. Prices do not move this far in one step."""
    return 0.2 <= new["start"] / old["start"] <= 5 and ("year" not in new or 0.5 < new["year"] < 1000)


class Prices:
    def __init__(self, folder, choose, get=fetch):
        self.file, self.get, self.lock, self.busy = os.path.join(folder, "prices.json"), get, threading.Lock(), False
        self.items = {i["name"]: i for kind in choose["kinds"] for i in kind["items"] if i.get("live")}
        self.deals, self.dollars = choose["deals"], {"$": 1, "€": choose["euro"], "£": choose["pound"]}
        self.saved = {"tried": 0, "items": {}}
        with contextlib.suppress(OSError, ValueError, KeyError):
            with open(self.file, encoding="utf-8") as f:
                kept = json.load(f)
            self.saved = {"tried": kept["tried"], "items": {k: v for k, v in kept["items"].items() if k in self.items}}

    def answer(self, now=False):
        """What is known at once. Reading the pages again goes on beside it."""
        with self.lock:
            age = time.time() - self.saved["tried"]
            if not self.busy and (age > FRESH or now and age > AGAIN or age < 0):
                self.busy = True
                threading.Thread(target=self.read_all, daemon=True).start()
            return {"ok": True, "busy": self.busy, **self.saved}

    def read_all(self):
        try:
            self.read()
        except Exception:
            log.exception("The prices could not be read")
        finally:
            with self.lock:
                self.busy = False

    def text(self, url):
        try:
            return words_of(self.get(url))
        except (OSError, ValueError, EOFError) as e:
            log.info("%s: %s", url, e)
            return ""

    def read(self):
        pages = {r["page"] for i in self.items.values() for r in i["live"]} | {self.deals["url"]}
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            rates = pool.submit(self.rates)
            texts = dict(zip(pages, pool.map(self.text, pages)))
            rates.result()
        found, now = dict(self.saved["items"]), int(time.time())
        for name, item in self.items.items():
            for rule in item["live"]:
                got = look({k: v for k, v in rule.items() if k != "page"}, texts[rule["page"]])
                new = got and put(got, self.dollars)
                if new and believable(new, item):
                    found[name] = {**new, "at": now}
                    break
            else:
                log.info("%s: no price found, keeping the last one", name)
            if name in found:
                found[name].pop("deal", None)
                got = item.get("deal_find") and look({"find": item["deal_find"]}, texts[self.deals["url"]])
                if got and 0.5 < got["deal"] < 0.9 * found[name]["start"]:
                    found[name]["deal"] = f"{money(got['sign'], got['deal'])} a month"
        with self.lock:
            self.saved = {"tried": now, "items": found}
        with open(self.file + ".new", "w", encoding="utf-8") as f:
            json.dump(self.saved, f)
        os.replace(self.file + ".new", self.file)

    def rates(self):
        """Euro and pound in dollars, from the European Central Bank."""
        try:
            said = dict(re.findall(r"currency=['\"](USD|GBP)['\"]\s+rate=['\"]([\d.]+)", self.get(RATES)))
            euro, pound = float(said["USD"]), float(said["USD"]) / float(said["GBP"])
        except (OSError, ValueError, KeyError, ZeroDivisionError) as e:
            log.info("exchange rates: %s", e)
            return
        if 0.5 < euro < 2 and 0.5 < pound < 3:
            self.dollars = {"$": 1, "€": euro, "£": pound}
