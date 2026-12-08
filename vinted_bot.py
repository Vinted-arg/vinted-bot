import json
import os
import re
import sys
import time
from pathlib import Path

import requests

NTFY_TOPIC = os.environ["NTFY_TOPIC"]
SEEN_FILE = Path("seen.json")

NEUF = {"neuf avec étiquette", "neuf sans étiquette"}
TRES_BON = NEUF | {"très bon état"}
BON = TRES_BON | {"bon état"}

# Tes recherches : modifie ici les prix ou les états si besoin
SEARCHES = [
    {"name": "Ralph Lauren", "query": "pull ralph lauren", "max_price": 15, "statuses": BON},
    {"name": "Stone Island", "query": "stone island", "max_price": 20, "statuses": TRES_BON},
    {"name": "CP Company", "query": "cp company", "max_price": 20, "statuses": TRES_BON},
]

SIZES = {"S", "M", "L"}
BAD_WORDS = ["défaut", "defaut", "tache", "taché", "tâché", "troué", "trou ", "abîmé",
             "abime", "déchiré", "decire", "usé", "à réparer", "boulochage", "décoloré"]


def make_session():
    s = requests.Session()
    s.headers.update({
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
                      "(KHTML, like Gecko) Version/17.0 Safari/605.1.15",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "fr-FR,fr;q=0.9",
    })
    s.get("https://www.vinted.fr/", timeout=20)  # récupère les cookies de session
    return s


def fetch(session, query, max_price):
    params = {
        "search_text": query,
        "price_to": max_price,
        "order": "newest_first",
        "per_page": 30,
        "currency": "EUR",
    }
    r = session.get("https://www.vinted.fr/api/v2/catalog/items", params=params, timeout=20)
    if r.status_code != 200:
        print(f"[{query}] erreur HTTP {r.status_code}")
        return None
    return r.json().get("items", [])


def price_of(item):
    p = item.get("price")
    if isinstance(p, dict):
        return float(p.get("amount", 0))
    try:
        return float(p)
    except (TypeError, ValueError):
        return 0.0


def size_ok(size_title):
    tokens = re.split(r"[\s/,\-]+", (size_title or "").upper())
    return any(t in SIZES for t in tokens)


def item_ok(item, search):
    if price_of(item) > search["max_price"]:
        return False
    if not size_ok(item.get("size_title")):
        return False
    if (item.get("status") or "").strip().lower() not in search["statuses"]:
        return False
    title = (item.get("title") or "").lower()
    return not any(w in title for w in BAD_WORDS)


def notify(item, search):
    photo = (item.get("photo") or {}).get("url")
    url = item.get("url") or f"https://www.vinted.fr/items/{item['id']}"
    payload = {
        "topic": NTFY_TOPIC,
        "title": f"{search['name']} - {price_of(item):.0f} €",
        "message": f"{item.get('title')}\nTaille {item.get('size_title')} - {item.get('status')}",
        "click": url,
        "priority": 4,
    }
    if photo:
        payload["attach"] = photo
    requests.post("https://ntfy.sh/", json=payload, timeout=20)


def main():
    first_run = not SEEN_FILE.exists()
    seen = set(json.loads(SEEN_FILE.read_text())) if not first_run else set()
    session = make_session()
    failures = 0

    for search in SEARCHES:
        items = fetch(session, search["query"], search["max_price"])
        if items is None:
            failures += 1
            continue
        for item in items:
            iid = str(item["id"])
            if iid in seen:
                continue
            seen.add(iid)
            if not first_run and item_ok(item, search):
                notify(item, search)
        time.sleep(2)

    SEEN_FILE.write_text(json.dumps(sorted(seen)[-5000:]))
    if failures == len(SEARCHES):
        sys.exit(1)


if __name__ == "__main__":
    main()
