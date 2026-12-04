"""Weekly updater for the OMS Workout Groups widget.

Reads the USMS Club Finder (250 miles around Beaverton, OR), opens every club's
detail page, keeps clubs with a practice location in Oregon or the Vancouver, WA
area, and writes data/clubs.json (sorted A-Z).

Run locally:  pip install requests beautifulsoup4 && python scraper/update_clubs.py
"""
import html
import json
import math
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

BASE = "https://www.usms.org"
LIST_URL = (BASE + "/clubs?q=&c=&pt=&l=&r=250&placeText=&zipcode="
            "&lat=45.496&long=-122.7998")
OUT = Path(__file__).resolve().parent.parent / "data" / "clubs.json"
PORTLAND = (45.523, -122.676)
WA_RADIUS_MI = 30      # WA locations within this distance of Portland count as "Vancouver, WA Area"
METRO_RADIUS_MI = 30   # OR locations within this distance of Portland count as "Portland Metro"
MIN_CLUBS = 15         # safety net: never publish a suspiciously small list

session = requests.Session()
session.headers["User-Agent"] = "OMS-Workout-Groups-Updater/1.0 (weekly club list refresh)"


def get(url):
    for attempt in range(3):
        try:
            r = session.get(url, timeout=30)
            r.raise_for_status()
            return r.text
        except requests.RequestException:
            if attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))


def miles(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 3958.8 * 2 * math.asin(math.sqrt(h))


def clean(s):
    return re.sub(r"[ \t\r\f\v]+", " ", s or "").strip()


def region_for(loc):
    lat, lng = loc["lat"], loc["lng"]
    if loc["state"] == "WA":
        return "Vancouver, WA Area"
    if miles(PORTLAND, (lat, lng)) <= METRO_RADIUS_MI:
        return "Portland Metro"
    if lng < -123.45:
        return "Oregon Coast"
    if lat < 43.6:
        return "Southern Oregon"
    if lng > -122.2:
        return "Gorge / Central / Eastern"
    return "Willamette Valley"


def in_scope(loc):
    if loc.get("lat") is None:
        return False
    if loc["state"] == "OR":
        return True
    return loc["state"] == "WA" and miles(PORTLAND, (loc["lat"], loc["lng"])) <= WA_RADIUS_MI


def parse_locations(page_html):
    m = re.search(r"const\s+locations\s*=\s*(\[.*?\]);\s*\n", page_html, re.S)
    if not m:
        return []
    out = []
    for l in json.loads(m.group(1)):
        try:
            lat, lng = float(l.get("lat")), float(l.get("lng"))
        except (TypeError, ValueError):
            lat = lng = None
        out.append({
            "pool": clean(l.get("name")),
            "address": clean(l.get("address")),
            "city": clean(l.get("city")),
            "state": clean(l.get("state")).upper(),
            "zip": clean(l.get("zip")),
            "lat": lat, "lng": lng,
        })
    return out


def text_with_breaks(el):
    for br in el.find_all("br"):
        br.replace_with("\n")
    lines = [clean(x) for x in el.get_text().split("\n")]
    return "\n".join(x for x in lines if x)


def parse_club(url):
    page = get(url)
    soup = BeautifulSoup(page, "html.parser")
    header = clean(soup.select_one(".club__header").get_text()) if soup.select_one(".club__header") else ""
    m = re.match(r"^(.*?)\s*\(([^()]+)\)\s*$", header)
    name, code = (m.group(1), m.group(2)) if m else (header, "")

    practice = ""
    h = soup.select_one(".club__practice-info")
    if h:
        parts = []
        for sib in h.find_next_siblings():
            t = text_with_breaks(sib)
            if t:
                parts.append(t)
        practice = "\n".join(parts)

    contact = {"name": "", "phones": [], "emails": []}
    box = soup.select_one(".club-contact__content")
    if box:
        seen = set()
        for el in box.find_all(["p", "a"]):
            t = clean(el.get_text())
            if not t or t in seen:
                continue
            seen.add(t)
            if "@" in t:
                contact["emails"].append(t)
            elif re.fullmatch(r"[\d\s().+\-x]{7,}", t):
                contact["phones"].append(t)
            elif not contact["name"]:
                contact["name"] = t

    web = soup.select_one(".club-website a")
    website = (web.get("href") or "").strip() if web else ""
    if website and not re.match(r"^https?://", website, re.I):
        website = "http://" + website

    return {
        "name": html.unescape(name), "code": code, "usms_url": url,
        "locations": parse_locations(page), "practice": html.unescape(practice),
        "contact": contact, "website": website,
    }


def main():
    listing = BeautifulSoup(get(LIST_URL), "html.parser")
    links = []
    for a in listing.select("a.club-list-item-new__details-link, a[href*='/clubs/']"):
        if "Club Details" not in a.get_text():
            continue
        u = urljoin(BASE, a["href"])
        if u not in links:
            links.append(u)
    print(f"Found {len(links)} clubs in the 250-mile search")
    if not links:
        sys.exit("No clubs found on the USMS list page; the page layout may have changed.")

    clubs, failed = [], []
    for u in links:
        try:
            c = parse_club(u)
        except Exception as e:  # keep going; report at the end
            failed.append(f"{u}: {e}")
            continue
        time.sleep(1)  # be polite to usms.org
        locs = [l for l in c["locations"] if in_scope(l)]
        if not locs:
            continue
        locs.sort(key=lambda l: miles(PORTLAND, (l["lat"], l["lng"])))
        c["region"] = region_for(locs[0])
        c["locations"] = [{k: l[k] for k in ("pool", "address", "city", "state", "zip", "lat", "lng")} for l in locs]
        clubs.append(c)

    clubs.sort(key=lambda c: c["name"].lower())
    print(f"Kept {len(clubs)} Oregon / Vancouver-area clubs; {len(failed)} pages failed")
    for f in failed:
        print("  FAILED", f)
    if len(clubs) < MIN_CLUBS:
        sys.exit(f"Only {len(clubs)} clubs parsed (minimum {MIN_CLUBS}); keeping the previous data.")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": LIST_URL,
        "count": len(clubs),
        "clubs": clubs,
    }, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
