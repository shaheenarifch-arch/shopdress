"""Save Chambelli's ShopDress carousel feed as a static file, so pages load the Shop Chambelli picks from shopdress.us
(Cloudflare's cache, a few ms) instead of calling chambelli.getservices.ai on every visit (up to ~3 s when it is cold).

Writes data/chambelli/<placement>.json with only the fields assets/app.js draws. Run hourly by
.github/workflows/chambelli-snapshot.yml, which commits the file only when the products changed.
If Chambelli is down, slow or returns something unexpected, the last good file is kept and the site is unchanged.

Run by hand:  python3 scripts/chambelli_snapshot.py
Help: README.md > "Shop Chambelli picks (cached feed)"
"""
import json
import os
import urllib.request

API = "https://chambelli.getservices.ai"
SITE = "shopdress"
PLACEMENTS = ["article-footer"]  # every data-placement used by chambelli_strip() in scripts/build.py
FIELDS = ("id", "slug", "title", "imageUrl", "price", "compareAtPrice", "currency", "position")
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "chambelli")


def fetch(place):
    url = f"{API}/v1/carousels/{SITE}/{place}"
    req = urllib.request.Request(url, headers={"User-Agent": "shopdress-snapshot/1.0", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        if r.status != 200:
            raise RuntimeError(f"HTTP {r.status}")
        d = json.load(r)
    if not isinstance(d, dict) or not isinstance(d.get("products"), list):
        raise RuntimeError("unexpected response shape (no products list)")
    products = []
    for p in d["products"]:
        if not isinstance(p, dict) or not p.get("id") or not p.get("slug") or p.get("price") is None:
            continue  # skip incomplete items rather than draw a broken tile
        products.append({k: p[k] for k in FIELDS if p.get(k) is not None})
    return {"products": products}


def main():
    os.makedirs(OUT, exist_ok=True)
    failed = 0
    for place in PLACEMENTS:
        path = os.path.join(OUT, f"{place}.json")
        try:
            data = fetch(place)
        except Exception as ex:  # keep the last good file
            print(f"{place}: Chambelli feed not available ({ex}); keeping the saved copy.")
            failed += 1
            continue
        text = json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n"
        old = open(path, encoding="utf-8").read() if os.path.exists(path) else None
        if old == text:
            print(f"{place}: no change ({len(data['products'])} products).")
            continue
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"{place}: saved {len(data['products'])} products.")
    # a failed fetch is not a job failure: the saved copy keeps serving, and the browser falls back to the live feed
    if failed:
        print(f"{failed} placement(s) kept their saved copy.")


if __name__ == "__main__":
    main()
