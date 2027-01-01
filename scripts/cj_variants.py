#!/usr/bin/env python3
"""Pull each ShopDress product's real colors and sizes (CJ "variants") from the CJ Dropshipping API
into data/variants.json. scripts/build.py turns them into color swatches, real size options and an exact
price per pick, and the checkout then charges and orders that exact CJ variant.

Products CJ has discontinued ("removed from shelves") come off the store by themselves: they are taken out of
data/products.json, data/variants.json and the lists in data/config.json, and their old link goes to the
department page (static/_redirects). More than MAX_REMOVE in one run removes nothing and fails the run,
so a CJ fault can't empty the store. Help: README.md > "Discontinued products".

Runs every night as a GitHub Action (.github/workflows/cj-variants.yml) and commits data/variants.json.
Needs the repo secret CJ_API_KEY (CJ > My CJ > Authorization > API, "API Key").
Or set CJ_ACCESS_TOKEN to use a token Chambelli already has.

Run by hand:
    CJ_API_KEY=xxxx python3 scripts/cj_variants.py            # new products + the oldest ones
    CJ_API_KEY=xxxx python3 scripts/cj_variants.py --all      # every product (about 1 per second)
    python3 scripts/cj_variants.py --test                      # check the parser, no API calls

Help: https://developers.cjdropshipping.com/en/api/api2/api/product.html
"""
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "variants.json")
API = "https://developers.cjdropshipping.com/api2.0/v1"
PER_RUN = int(os.environ.get("CJ_PER_RUN", "400"))   # products per run (CJ's free API tier allows about 1 call per second)
REFRESH_DAYS = 14                                      # re-check prices and colors every 2 weeks
PAUSE = 1.1                                            # seconds between calls
RETRY_WAITS = (5, 20)                                  # seconds to wait before asking again when CJ says 429 (too many requests)
LOGIN_WAITS = (310, 310)                               # the same for the login call, which CJ limits far more tightly

MAX_REMOVE = int(os.environ.get("CJ_MAX_REMOVE", "40"))  # safety stop: more discontinued items than this in one run = remove none
DISCONTINUED = re.compile(r"removed from shelves", re.I)  # CJ's message for a product it no longer sells

COLOR_KEY = re.compile(r"colou?r|style|pattern|print|type", re.I)
SIZE_KEY = re.compile(r"size", re.I)
LOOKS_LIKE_SIZE = re.compile(r"^(XXS|XS|S|M|L|XL|XXL|XXXL|\d?XL|\d{1,2}(\.\d)?|\d+T|\d+-\d+[A-Z]*|ONE ?SIZE|FREE ?SIZE|US ?\d+.*|EU ?\d+.*)$", re.I)


def call(path, token=None, body=None, waits=RETRY_WAITS):
    """One CJ API call. On HTTP 429 it waits and tries again; the final error includes CJ's own message."""
    for wait in (*waits, None):
        try:
            return _call(path, token, body)
        except urllib.error.HTTPError as ex:
            said = ex.read().decode(errors="replace")[:300]
            if ex.code != 429 or wait is None:
                raise RuntimeError(f"HTTP {ex.code} from CJ: {said}") from None
            print(f"  CJ said 429 ({said}). Trying again in {wait} seconds.", flush=True)
            time.sleep(wait)


def _call(path, token=None, body=None):
    req = urllib.request.Request(API + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", **({"CJ-Access-Token": token} if token else {})})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.loads(r.read().decode())


def get_token():
    if os.environ.get("CJ_ACCESS_TOKEN"):
        return os.environ["CJ_ACCESS_TOKEN"]
    # the nightly run has two scripts: the first saves its token here so the second doesn't log in again (CJ answers 429)
    saved = os.environ.get("CJ_TOKEN_FILE")
    if saved and os.path.exists(saved):
        return open(saved).read().strip()
    key = os.environ.get("CJ_API_KEY")
    if not key:
        sys.exit("CJ_API_KEY is not set. Add it as a repo secret (Settings > Secrets > Actions). See README.md > Colors and sizes.")
    d = call("/authentication/getAccessToken", body={"apiKey": key}, waits=LOGIN_WAITS)
    if not d.get("result"):
        sys.exit("CJ login failed: " + str(d.get("message")))
    token = d["data"]["accessToken"]
    if saved:
        with open(os.open(saved, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            f.write(token)
    return token


def norm_size(s):
    s = (s or "").strip()
    return "" if re.fullmatch(r"one ?size|free ?size|onesize|default", s, re.I) else s


def parse(product):
    """CJ product -> [{vid, color, size, cost, image}]. CJ names each variant like "Black-XL"
    and says what the parts are in productKeyEn, e.g. "Color-Size"."""
    keys = [k.strip() for k in (product.get("productKeyEn") or "").split("-") if k.strip()]
    ci = next((i for i, k in enumerate(keys) if COLOR_KEY.search(k)), None)
    si = next((i for i, k in enumerate(keys) if SIZE_KEY.search(k)), None)
    if ci is None and si is None and len(keys) == 1:
        ci = 0
    out = []
    for v in product.get("variants") or []:
        if not v.get("vid") or v.get("variantSellPrice") in (None, ""):
            continue
        parts = [x.strip() for x in (v.get("variantKey") or "").split("-")]
        color = size = ""
        if keys and len(parts) == len(keys):
            color = parts[ci] if ci is not None else ""
            size = parts[si] if si is not None else ""
        elif parts and parts[0]:
            # names with an extra "-" inside: the last part is the size when it looks like one
            if len(parts) > 1 and LOOKS_LIKE_SIZE.match(parts[-1]):
                color, size = "-".join(parts[:-1]), parts[-1]
            else:
                color = "-".join(parts)
        out.append({"vid": v["vid"], "color": color.title() if color.islower() else color, "size": norm_size(size),
                    "cost": round(float(v["variantSellPrice"]), 2), "image": v.get("variantImage") or ""})
    # one row per color+size (CJ sometimes lists the same pair twice; keep the cheaper)
    best = {}
    for o in out:
        k = (o["color"], o["size"])
        if k not in best or o["cost"] < best[k]["cost"]:
            best[k] = o
    return list(best.values())


def drop_ids(text, ids):
    """config.json text without the given product ids in its lists (text edit, so the file keeps its layout)."""
    for i in ids:
        q = re.escape(json.dumps(i))
        text = re.sub(rf"{q}\s*,\s*", "", text)      # first or middle of a list
        text = re.sub(rf"\s*,\s*{q}(?=\s*\])", "", text)  # last in a list
        text = re.sub(rf"(?<=\[){q}(?=\s*\])", "", text)   # only one in a list
    json.loads(text)
    return text


def drop_products(text, ids):
    """products.json text without the given products; every other line stays exactly as it was."""
    dec, i, parts = json.JSONDecoder(), text.index("[") + 1, []
    while True:
        start = i
        while text[i] in " \t\r\n,":
            i += 1
        if text[i] == "]":
            break
        gap = text[start:i].replace(",", "")  # line breaks and indent before the product
        body = i
        obj, i = dec.raw_decode(text, i)
        if obj["id"] not in ids:
            parts.append(gap + text[body:i])
    return text[:text.index("[") + 1] + ",".join(parts) + text[start:]


def remove_products(gone, products, have):
    """Take discontinued products off the store and send their old links to the department page."""
    ids = {p["id"] for p in gone}
    prod = os.path.join(ROOT, "data", "products.json")
    text = drop_products(open(prod).read(), ids)
    assert len(json.loads(text)) == len(products) - len(ids)
    open(prod, "w").write(text)
    for i in ids:
        have.pop(i, None)
    cfg = os.path.join(ROOT, "data", "config.json")
    text = drop_ids(open(cfg).read(), ids)
    open(cfg, "w").write(text)
    red = os.path.join(ROOT, "static", "_redirects")
    old = open(red).read()
    if not old.endswith("\n"):
        old += "\n"
    # a replaced product's old link must not end on a page that is now gone too
    dept = {p["id"]: p["dept"] for p in gone}
    old = re.sub(r"(?m)^(\S+) /p/(sd-[\w-]+?)(?:\.html)? 301$",
                 lambda m: f"{m[1]} /{dept[m[2]]}/ 301" if m[2] in dept else m[0], old)
    new = "".join(f"/p/{p['id']}{x} /{p['dept']}/ 301\n" for p in gone for x in (".html", ""))
    open(red, "w").write(old + new)
    for p in gone:
        print(f"  - removed {p['id']} {p['name']} (discontinued by CJ)")


def self_test():
    sample = {"productKeyEn": "Color-Size", "variants": [
        {"vid": "V1", "variantKey": "Black-S", "variantSellPrice": 5.09, "variantImage": "https://x/b.jpg"},
        {"vid": "V2", "variantKey": "Black-XL", "variantSellPrice": "6.10", "variantImage": "https://x/b.jpg"},
        {"vid": "V3", "variantKey": "Wine Red-M", "variantSellPrice": 5.5, "variantImage": ""},
        {"vid": "V4", "variantKey": "Off-White-2XL", "variantSellPrice": 6.0},
        {"vid": "V5", "variantKey": "Black-S", "variantSellPrice": 4.99}]}
    got = {o["vid"]: o for o in parse(sample)}
    assert got["V5"]["cost"] == 4.99 and "V1" not in got, got          # duplicate Black-S keeps the cheaper
    assert got["V3"]["color"] == "Wine Red" and got["V3"]["size"] == "M"
    assert got["V4"]["color"] == "Off-White" and got["V4"]["size"] == "2XL", got["V4"]
    assert parse({"productKeyEn": "Size", "variants": [{"vid": "A", "variantKey": "One Size", "variantSellPrice": 3}]})[0] == \
        {"vid": "A", "color": "", "size": "", "cost": 3.0, "image": ""}
    assert parse({"productKeyEn": "Color", "variants": [{"vid": "B", "variantKey": "khaki", "variantSellPrice": 3}]})[0]["color"] == "Khaki"
    assert DISCONTINUED.search("Product has been removed from shelves, pid:1") and not DISCONTINUED.search("Too Many Requests")
    assert drop_ids('{"a": ["x", "y", "z"], "b": ["z"], "c": ["y", "z"]}', ["z"]) == '{"a": ["x", "y"], "b": [], "c": ["y"]}'
    assert drop_ids('{"a": ["x", "y"]}', ["x"]) == '{"a": ["y"]}'
    assert drop_products('[\n {"id": "a"},\n {"id": "b"},\n {"id": "c"}\n]\n', {"a", "c"}) == '[\n {"id": "b"}\n]\n'
    print("parser OK")


def main():
    if "--test" in sys.argv:
        return self_test()
    products = json.load(open(os.path.join(ROOT, "data", "products.json")))
    have = json.load(open(OUT)) if os.path.exists(OUT) else {}
    today = dt.date.today()
    stale = lambda pid: pid not in have or (today - dt.date.fromisoformat(have[pid]["fetched"])).days >= REFRESH_DAYS
    todo = [p for p in products if p.get("cj_id") and ("--all" in sys.argv or stale(p["id"]))]
    todo.sort(key=lambda p: have.get(p["id"], {}).get("fetched", ""))  # never-fetched first, then the oldest
    if "--all" not in sys.argv:
        todo = todo[:PER_RUN]
    print(f"{len(todo)} products to check ({len(have)} already have variant data)")
    token = get_token()
    ok = fail = 0
    gone = []
    for n, p in enumerate(todo, 1):
        try:
            d = call(f"/product/query?pid={p['cj_id']}", token)
            if not d.get("result") or not d.get("data"):
                raise ValueError(d.get("message") or "no data")
            have[p["id"]] = {"fetched": today.isoformat(), "cj_id": p["cj_id"], "variants": parse(d["data"])}
            ok += 1
        except Exception as ex:  # keep going; the product keeps its old data (or the plain Size list) until next run
            if DISCONTINUED.search(str(ex)):
                gone.append(p)
                time.sleep(PAUSE)
                continue
            fail += 1
            print(f"  ! {p['id']} {p['name']}: {ex}")
            if "429" in str(ex) or "Too Many" in str(ex):
                time.sleep(30)
        if n % 50 == 0:
            print(f"  {n}/{len(todo)}")
            json.dump(have, open(OUT, "w"), indent=0, sort_keys=True)
        time.sleep(PAUSE)
    too_many = len(gone) > MAX_REMOVE
    if gone and not too_many:
        remove_products(gone, products, have)
    json.dump(have, open(OUT, "w"), indent=0, sort_keys=True)
    with_v = sum(1 for v in have.values() if v.get("variants"))
    print(f"Done: {ok} updated, {fail} failed, {0 if too_many else len(gone)} discontinued and removed. {with_v} products now have colors/sizes.")
    if too_many:
        sys.exit(f"CJ says {len(gone)} products are discontinued, more than the safety limit of {MAX_REMOVE}. "
                 "None were removed. Check CJ, then run again with CJ_MAX_REMOVE set higher. See README.md > Discontinued products.")


if __name__ == "__main__":
    main()
