#!/usr/bin/env python3
"""US warehouse only: records which colors and sizes of each ShopDress product are in stock in CJ's US warehouses,
in data/us_stock.json. scripts/build.py then shows only those. A product with no US stock is hidden (its link goes to
its department) and comes back by itself when CJ restocks the US warehouse. Nothing is deleted.

Runs every night after scripts/cj_variants.py (.github/workflows/cj-variants.yml). It checks the CJ_STOCK_PER_RUN
products that were checked longest ago, so the whole store is covered about every 2 nights.
If more than CJ_MAX_HIDE products lose all their US stock in one run, nothing is saved and the run fails,
so a CJ fault can't empty the store.

Run by hand:
    CJ_API_KEY=xxxx python3 scripts/cj_us_stock.py          # the oldest-checked products
    CJ_API_KEY=xxxx python3 scripts/cj_us_stock.py --all    # every product (about 17 minutes)
    python3 scripts/cj_us_stock.py --test                    # check the parser, no API calls

Help: README.md > "US warehouse only"
      https://developers.cjdropshipping.com/en/api/api2/api/product.html (3.3 Query inventory by product ID)
"""
import datetime as dt
import json
import os
import sys
import time

from cj_variants import DISCONTINUED, PAUSE, ROOT, call, get_token

OUT = os.path.join(ROOT, "data", "us_stock.json")
PER_RUN = int(os.environ.get("CJ_STOCK_PER_RUN", "460"))
MAX_HIDE = int(os.environ.get("CJ_MAX_HIDE", "100"))
MAX_ROW_FAILS = 8  # this many failures in a row = CJ is refusing us: stop, and keep what was checked


def us_vids(data):
    """CJ inventory answer -> sorted ids of the variants with US warehouse stock."""
    if not isinstance((data or {}).get("variantInventories"), list):
        raise ValueError("no variant stock in CJ's answer")
    return sorted(v["vid"] for v in data["variantInventories"] if v.get("vid") and any(
        x.get("countryCode") == "US" and (x.get("totalInventory") or 0) > 0 for x in v.get("inventory") or []))


def stock_of(d):
    """CJ's whole answer -> US variant ids. A discontinued product counts as no US stock, so it is hidden right away
    (scripts/cj_variants.py takes it off the store for good on its next refresh)."""
    if d.get("code") != 200:
        if DISCONTINUED.search(d.get("message") or ""):
            return []
        raise ValueError(d.get("message") or "no data")
    return us_vids(d.get("data"))


def self_test():
    inv = lambda c, n: {"countryCode": c, "totalInventory": n}
    assert us_vids({"variantInventories": [
        {"vid": "B", "inventory": [inv("CN", 9), inv("US", 2)]},
        {"vid": "A", "inventory": [inv("US", 1)]},
        {"vid": "C", "inventory": [inv("CN", 500)]},
        {"vid": "D", "inventory": [inv("US", 0)]},
        {"vid": "E", "inventory": None}]}) == ["A", "B"]
    assert us_vids({"variantInventories": []}) == []
    assert stock_of({"code": 1, "message": "Product has been removed from shelves, pid:1"}) == []
    try:
        stock_of({"code": 1, "message": "Too Many Requests"})
    except ValueError:
        pass
    else:
        raise AssertionError("an error must not hide a product")
    for bad in (None, {}, {"variantInventories": None}):
        try:
            us_vids(bad)
        except ValueError:
            continue
        raise AssertionError(bad)
    print("US stock parser OK")


def main():
    if "--test" in sys.argv:
        return self_test()
    products = json.load(open(os.path.join(ROOT, "data", "products.json")))
    ids = {p["id"] for p in products}
    have = {k: v for k, v in (json.load(open(OUT)) if os.path.exists(OUT) else {}).items() if k in ids}
    todo = sorted((p for p in products if p.get("cj_id")), key=lambda p: have.get(p["id"], {}).get("checked", ""))
    if "--all" not in sys.argv:
        todo = todo[:PER_RUN]
    token, today = get_token(), dt.date.today().isoformat()
    ok = fail = row = 0
    lost, back = [], []
    for p in todo:
        try:
            d = call(f"/product/stock/getInventoryByPid?pid={p['cj_id']}", token)
            vids = stock_of(d)
            old = have.get(p["id"], {}).get("vids")
            if old and not vids:
                lost.append(p)
            if vids and not old:
                back.append(p)
            have[p["id"]] = {"checked": today, "vids": vids}
            ok += 1
            row = 0
        except Exception as ex:  # keep what we knew; it is first in line on the next run
            fail += 1
            print(f"  ! {p['id']} {p['name']}: {ex}")
            row += 1
            if row >= MAX_ROW_FAILS:
                print(f"Stopped early: {row} failures in a row. The rest are first in line on the next run.")
                break
        time.sleep(PAUSE)
    for word, items in (("hidden (no US stock)", lost), ("back in US stock", back)):
        for p in items:
            print(f"  - {word}: {p['id']} {p['name']}")
    if todo and not ok:
        sys.exit("CJ gave no stock answer for any product. Nothing was saved.")
    if len(lost) > MAX_HIDE:
        sys.exit(f"{len(lost)} products lost all US stock in one run, more than the safety limit of {MAX_HIDE}. "
                 "Nothing was saved. Check CJ, then run again with CJ_MAX_HIDE set higher.")
    with open(OUT, "w") as f:
        json.dump(have, f, indent=0, sort_keys=True)
    print(f"Done: {ok} checked, {fail} failed, {len(lost)} hidden, {len(back)} back.")


if __name__ == "__main__":
    main()
