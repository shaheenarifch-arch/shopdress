#!/usr/bin/env python3
"""Build the ShopDress static store into ./public.

Usage:  python3 scripts/build.py [--today YYYY-MM-DD]

Reads data/config.json and data/products.json, applies the pricing formula
(CJ cost + delivery + tax) x (1 + markup) rounded up to .99, picks the live
season packet by date, and writes HTML pages, the embeddable carousel
(embed/carousel.js + embed/feed.json), sitemap.xml and robots.txt.
Help: see README.md.
"""
import datetime as dt
import html
import json
import math
import re
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "public")
# "Powered by GetServices.ai" badge shown at the bottom of every page footer (same badge as all GetServices network sites).
GS_BADGE = '<!-- gs-powered-by --><div class="gs-powered-by" style="display:flex;justify-content:center;align-items:center;width:100%;grid-column:1/-1;clear:both;box-sizing:border-box;padding:18px 12px 8px;margin:0"><a href="https://getservices.ai/" target="_blank" rel="noopener nofollow" aria-label="Powered by GetServices.ai" title="Powered by GetServices.ai" style="display:inline-flex;align-items:center;gap:10px;padding:8px 16px;background:#fff;border:1px solid #2563EB;border-radius:10px;color:#2563EB;font:500 15px/1.2 system-ui,-apple-system,\'Segoe UI\',Roboto,Arial,sans-serif;text-decoration:none;box-shadow:none;width:auto;max-width:100%"><img src="https://getservices.ai/airo-assets/images/logo/favicon" alt="GetServices.ai logo" width="20" height="20" loading="lazy" decoding="async" style="width:20px;height:20px;min-width:20px;border-radius:4px;margin:0;padding:0;display:block;border:0"><span style="color:#2563EB;font:inherit;white-space:nowrap">Powered by <b style="font-weight:700;color:#2563EB">GetServices.ai</b></span></a></div>'
CFG = json.load(open(os.path.join(ROOT, "data", "config.json")))
PRODUCTS = json.load(open(os.path.join(ROOT, "data", "products.json")))
# Departments with "tab_match" (e.g. Kids: boys / girls): a product with no "for" gets the tabs whose words are in
# its name, or every tab when none match (unisex). Set "for" in data/products.json to override.
for _d in CFG["departments"]:
    if _d.get("tab_match"):
        for _p in PRODUCTS:
            if _p["dept"] == _d["id"] and not _p.get("for"):
                _p["for"] = [t for t, rx in _d["tab_match"].items() if re.search(r"\b(" + rx + r")\b", _p["name"], re.I)] or list(_d["tab_match"])
# Real CJ colors and sizes per product, pulled nightly by scripts/cj_variants.py (needs the CJ_API_KEY secret).
# Products listed here get color swatches, size options that really exist and an exact price per pick.
# Products not listed yet keep the old Size list + "As pictured" color. Help: README.md > "Colors and sizes (CJ variants)"
_vpath = os.path.join(ROOT, "data", "variants.json")
VARIANTS = {k: v["variants"] for k, v in (json.load(open(_vpath)) if os.path.exists(_vpath) else {}).items() if v.get("variants")}
# US warehouse only (data/config.json -> us_warehouse_only): show only the colors and sizes CJ has in its US warehouses
# (data/us_stock.json, refreshed nightly by scripts/cj_us_stock.py). Products with none are hidden, not deleted:
# their links go to the department page until they are back. Help: README.md > "US warehouse only"
HIDDEN = []
if CFG.get("us_warehouse_only"):
    _us = json.load(open(os.path.join(ROOT, "data", "us_stock.json")))
    for _p in PRODUCTS:
        _ok = set(_us.get(_p["id"], {}).get("vids", ()))
        _all = VARIANTS.pop(_p["id"], [])
        _in = [v for v in _all if v["vid"] in _ok]
        if not _in:
            HIDDEN.append(_p)
            continue
        VARIANTS[_p["id"]] = _in
        # the main photo shows a color that isn't in US stock: use a photo of one that is
        _pics = [v["image"] for v in _in if v.get("image")]
        if _pics and _p["image"] not in _pics and _p["image"] in {v.get("image") for v in _all}:
            _p["image"] = _pics[0]
    _gone = {p["id"] for p in HIDDEN}
    PRODUCTS = [p for p in PRODUCTS if p["id"] not in _gone]
    if len(PRODUCTS) < 100:
        raise SystemExit(f"Only {len(PRODUCTS)} products have US stock. Check data/us_stock.json; not building an empty store.")
for _p in PRODUCTS:
    _vs = VARIANTS.get(_p["id"])
    if _vs:  # the real cheapest/dearest variant decides the "From" price
        _p["cost"], _p["cost_max"] = min(v["cost"] for v in _vs), max(v["cost"] for v in _vs)
AMZ = json.load(open(os.path.join(ROOT, "data", "amazon.json")))
DLN = json.load(open(os.path.join(ROOT, "data", "duffield.json")))  # Classic style carousel on the home page (edit data/duffield.json)  # Amazon picks carousel (edit data/amazon.json)
SITE = CFG["site"]
# Cache-busting: style.css and app.js links carry a fingerprint of their contents (?v=...), so browsers that saved an
# older copy (the host lets them keep it for 4 hours) load the new one right after each deploy.
# Help: https://developer.mozilla.org/docs/Web/HTTP/Caching#cache_busting
import hashlib
ASSET_V = hashlib.md5(b"".join(open(os.path.join(ROOT, "assets", n), "rb").read() for n in ("style.css", "app.js"))).hexdigest()[:8]
PR = CFG["pricing"]
PAYPAL = bool(CFG["checkout"].get("paypal"))  # PayPal set up in Cloudflare? Until then nothing promises a PayPal button
CLR = CFG.get("clearance", {})
SEASON_HERO = ""  # live season's hero photo, used as the default social sharing image (set in build())
SHIP = {"@type": "OfferShippingDetails", "shippingDestination": {"@type": "DefinedRegion", "addressCountry": "US"},
        "deliveryTime": {"@type": "ShippingDeliveryTime",
                         "handlingTime": {"@type": "QuantitativeValue", "minValue": 1, "maxValue": 3, "unitCode": "DAY"},
                         "transitTime": {"@type": "QuantitativeValue", "minValue": 4, "maxValue": 7, "unitCode": "DAY"}}}
# Returns: damaged or wrong items are replaced or refunded free (photo, nothing sent back); no change-of-mind returns,
# because the supplier (CJ) doesn't take items back. Help: https://developers.google.com/search/docs/appearance/structured-data/return-policy
RETURNS = {"@type": "MerchantReturnPolicy", "applicableCountry": "US",
           "returnPolicyCategory": "https://schema.org/MerchantReturnNotPermitted"}


def dept_title(d, season):
    """SEO title for a department page, e.g. "Women's Winter Clothing & Dresses on Sale". Set per department in config."""
    return (d.get("seo_title") or "{name} {season} Clothing on Sale").format(name=d["name"], season=season)


def crumbs_ld(items):
    """BreadcrumbList structured data. Help: https://developers.google.com/search/docs/appearance/structured-data/breadcrumb"""
    return {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": SITE["domain"] + "/" + clean_url(u)} for i, (n, u) in enumerate(items)]}
PICKS = set()  # ids of the always-on clearance picks, filled in build()
BANDS = []  # shop-by-price bands that have styles, e.g. [10, 20, 50]; filled in build() from data/config.json -> price_bands
DEPTS = CFG["departments"]
e = html.escape


# ---------- shipping wording (follows data/config.json -> pricing.free_shipping_over; 0 = always free) ----------
FREE_SHIP = f"Free US shipping over ${PR['free_shipping_over']}" if PR["free_shipping_over"] else "Free US shipping on every order"
SHIP_RULE = (f"Shipping is <b>free on orders over ${PR['free_shipping_over']}</b>. Smaller orders show the shipping cost at checkout."
             if PR["free_shipping_over"] else "Shipping is <b>free on every order</b>. Delivery is already included in the price you see.")


# ---------- pricing ----------
def to_99(x):
    return math.ceil(x) - 0.01 if x > 1 else 0.99


def has_range(p):
    """Show "From $X"? With real CJ variants: yes when their prices differ. Without them: when CJ lists a cost range."""
    costs = {v["cost"] for v in VARIANTS.get(p["id"], [])}
    if costs:
        return len({now_price(p, cost=c) for c in costs}) > 1
    return bool(p.get("cost_max")) and p["cost_max"] > p["cost"] * 1.1


def price_of(p, markup=None, cost=None, rates=None):
    """cost = one CJ variant's cost (color/size picker); default = the product's lowest cost."""
    delivery = 0.0 if p.get("cj_free_delivery") else (rates or PR["delivery_usd"])[p["weight"]]
    base = ((p["cost"] if cost is None else cost) + delivery) * (1 + PR["tax_rate"]) * (1 + (PR["markup"] if markup is None else markup))
    return round(to_99(base), 2)


def was_price(p, cost=None):
    """The crossed-out price: the regular price, but never more than shoppers were really charged before
    delivery was built in (pricing.delivery_usd_before)."""
    now = price_of(p, cost=cost)
    before = PR.get("delivery_usd_before")
    return min(now, price_of(p, cost=cost, rates=before)) if before else now


def clearance_price(p, cost=None):
    """Always-on clearance picks: cost + delivery + tax + clearance markup (15%).
    Last season's packet: the regular price minus clearance_discount (25%)."""
    if p["id"] in PICKS:
        return price_of(p, CLR.get("markup", 0.15), cost)
    return round(to_99(price_of(p, cost=cost) * (1 - CFG["clearance_discount"])), 2)


SIZE_ORDER = ["XXS", "XS", "S", "M", "L", "XL", "XXL", "2XL", "XXXL", "3XL", "4XL", "5XL", "6XL"]


def variant_options(p, clearance=False):
    """The product's real CJ variants as the product page and checkout use them:
    [{vid, color, size, price, was, image}], sorted by color then size. Empty list = no variant data yet."""
    out = []
    reduced = clearance or on_promo(p)
    for v in VARIANTS.get(p["id"], []):
        now = now_price(p, clearance, v["cost"])
        was = was_price(p, v["cost"]) if reduced else 0
        # crossed-out "was" price only when the clearance/sale price is really lower (after .99 rounding they can match)
        out.append({"vid": v["vid"], "color": v.get("color", ""), "size": us_size(p, v.get("size", "")), "price": now,
                    "was": was if was > now else 0, "regular": price_of(p, cost=v["cost"]), "image": v.get("image") or "", "_raw": v.get("size", "")})
    # two CJ sizes that turn into the same US size within one color: keep them apart by adding CJ's own label
    seen = {}
    for o in out:
        seen.setdefault((o["color"], o["size"]), set()).add(o["_raw"])
    for o in out:
        if len(seen[(o["color"], o["size"])]) > 1:
            o["size"] = f'{o["size"]} ({o["_raw"]})'
    colors = list(dict.fromkeys(o["color"] for o in out))
    def rank(raw, z):
        n = re.search(r"\d+(\.\d+)?", raw or "")
        return (SIZE_ORDER.index(z.upper()) if z.upper() in SIZE_ORDER else 99, float(n.group()) if n else 0, z)
    out.sort(key=lambda o: (colors.index(o["color"]), rank(o["_raw"], o["size"])))
    for o in out:
        del o["_raw"]
    return out


# ---------- US sizes ----------
# CJ suppliers use Chinese/EU sizes (kids by height in cm, bras as "36to80BC", shoes in EU numbers).
# us_size() turns them into the US size shown on the product page, cart, checkout and order emails.
# The CJ order itself uses the variant id (vid), so the exact CJ size is still what gets ordered.
# Help: README.md > "US sizes"
KIDS_CM = {59: "0-3M", 66: "3-6M", 70: "6-9M", 73: "6-9M", 80: "12-18M", 90: "2T", 100: "3T", 110: "4T",
           120: "5-6", 130: "7-8", 140: "10", 150: "12", 160: "14", 165: "16", 170: "16"}
KIDS_SHOE_EU = {19: "4", 20: "4.5", 21: "5.5", 22: "6", 23: "7", 24: "7.5", 25: "8.5", 26: "9", 27: "10",
                28: "11", 29: "11.5", 30: "12.5", 31: "13", 32: "1", 33: "2", 34: "2.5", 35: "3.5"}
WOMEN_SHOE_EU = {34: "4", 35: "5", 36: "6", 37: "6.5", 38: "7.5", 39: "8", 40: "9", 41: "9.5", 42: "10.5",
                 43: "11", 44: "12", 45: "12.5", 46: "13"}
MEN_SHOE_EU = {35: "3.5", 36: "4", 37: "4.5", 38: "5.5", 39: "6.5", 40: "7", 41: "8", 42: "8.5", 43: "9.5", 44: "10", 45: "11", 46: "12",
               47: "12.5", 48: "13.5", 49: "14", 50: "15"}
BRA_BAND_EU = {65: "30", 70: "32", 75: "34", 80: "36", 85: "38", 90: "40", 95: "42", 100: "44", 105: "46", 110: "48"}
LETTER = {"XXXXL": "4XL", "XXXXXL": "5XL", "2LX": "2XL", "0XL": "XL", "1XL": "XL"}


def _letter(s):
    t = re.sub(r"^(SIZE|Y\d+)", "", s.upper().replace(" ", "")).rstrip(".")
    t = LETTER.get(t, t)
    return t if re.fullmatch(r"(\d{1,2})?X{0,3}[SML]|\d{0,2}XL|X{1,3}L|XXS|XS", t) else None


def _shoe(p, nums):
    name = p.get("name", "").lower()
    men = re.search(r"\b(men|man|male)'?s?\b", name) and not re.search(r"women|ladies|girl", name)
    women = re.search(r"women|ladies|girl", name)
    # unisex shoes: EU 44 and up read on the men's scale, smaller on the women's; the label always says which
    men = men or (not women and nums[0] >= 44)
    table = MEN_SHOE_EU if men else WOMEN_SHOE_EU
    us = [table.get(n) for n in nums]
    if not all(us):
        return None
    label = us[0] if len(us) == 1 or us[0] == us[-1] else f"{us[0]}-{us[-1]}"
    return f"US {'Men' if men else 'Women'} {label}"


def us_size(p, raw):
    s = (raw or "").strip()
    if not s:
        return s
    dept = p.get("dept")
    if dept == "accessories":
        return s
    m = re.search(r"\bUS\s?(\d+(\.\d+)?)", s, re.I)
    if m:
        return f"US {m.group(1)}"
    t = _letter(s)
    if t:
        return t
    low = s.lower().replace(" ", "")
    if dept == "shoes":
        nums = [int(n) for n in re.findall(r"\d{2}", re.sub(r"(\d{2})(\d{2})$", r"\1 \2", low.replace("2pcs", "")))]
        if nums and all(33 <= n <= 50 for n in nums):
            return _shoe(p, nums) or s
        if re.fullmatch(r"\d{1,2}(\.\d)?", low):
            return f"US {low}"
        return s
    if dept == "intimates":
        m = re.fullmatch(r"(\d{2})(?:to|or)(\d{2,3})([a-z]*)", low)
        if m:
            cups = "/".join(m.group(3).upper())
            return m.group(1) + cups
        m = re.search(r"(?:size|code)(\d{2,3})$", low)
        if m and int(m.group(1)) in BRA_BAND_EU:
            return BRA_BAND_EU[int(m.group(1))]
        return s
    if dept == "kids":
        m = re.fullmatch(r"(\d+)to(\d+)m", low)
        if m:
            return f"{m.group(1)}-{m.group(2)}M"
        m = re.fullmatch(r"(\d)to(\d)", low)
        if m:
            return f"{m.group(1)}T-{m.group(2)}T"
        m = re.fullmatch(r"(\d{2,3})(cm)?", low)
        if m:
            n = int(m.group(1))
            if n in KIDS_CM:
                return KIDS_CM[n]
            if 19 <= n <= 35 and re.search(r"shoe|sneaker|boot|sandal", p.get("name", ""), re.I):
                return f"US Toddler {KIDS_SHOE_EU.get(n, n)}" if n <= 31 else f"US Youth {KIDS_SHOE_EU.get(n, n)}"
        return s
    return s


# ---------- holiday sale (data/config.json -> promo) ----------
PROMO_CFG = CFG.get("promo") or {}
PROMO = set()  # ids on sale today; filled in build() only while the sale runs (starts <= today < ends)


def promo_live(today):
    if not PROMO_CFG.get("ids"):
        return False
    return dt.date.fromisoformat(PROMO_CFG.get("starts", "2000-01-01")) <= today < dt.date.fromisoformat(PROMO_CFG["ends"])


def on_promo(p, clearance=False):
    """On the holiday sale: listed in promo ids, sale running, and not a Clearance item (Clearance keeps its own price)."""
    return not clearance and p["id"] not in PICKS and p["id"] in PROMO


def nice_date(iso, weekday=False):
    d = dt.date.fromisoformat(iso)
    return (d.strftime("%a, ") if weekday else "") + d.strftime("%b ") + str(d.day)


def sale_end_label():
    """Last day of the sale, e.g. "Dec 31" (config "ends" is the first day it's off)."""
    return nice_date((dt.date.fromisoformat(PROMO_CFG["ends"]) - dt.timedelta(days=1)).isoformat())


def sale_bar(up):
    """Sale strip above the top bar on every page while the sale runs. assets/app.js hides it (and the Christmas
    delivery note) on the end date even if the site hasn't been rebuilt yet."""
    if not PROMO:
        return ""
    late = (dt.date.fromisoformat(PROMO_CFG["ship_by"]) + dt.timedelta(days=1)).isoformat() if PROMO_CFG.get("ship_by") else ""
    ship = (f'<span class="tb-x" data-late-from="{late}"> · Order by {nice_date(PROMO_CFG["ship_by"], True)} for Christmas delivery</span>' if late else "")
    return (f'<div class="salebar" data-promo-end="{e(PROMO_CFG["ends"])}">{e(PROMO_CFG.get("emoji", ""))} <b>{e(PROMO_CFG["name"])}</b>: '
            f'{len(PROMO)} gift picks marked down until {sale_end_label()}{ship}<span class="tb-x"> · {FREE_SHIP}</span> · <a href="{up}{e(PROMO_CFG["slug"])}/">Shop the sale</a></div>')


def now_price(p, clearance=False, cost=None):
    """What the shopper pays today: Clearance price, holiday sale price, or the regular price."""
    if clearance or p["id"] in PICKS:
        return clearance_price(p, cost)
    if p["id"] in PROMO:
        return price_of(p, PROMO_CFG.get("markup", PR["markup"]), cost)
    return price_of(p, cost=cost)


def pick_clearance(live_items):
    """Trending styles that are always on Clearance: the ids listed in config, or else
    the next `count` most-listed CJ items after the ones shown in Trending now."""
    if CLR.get("ids"):
        ids = set(CLR["ids"])
        return [p for p in PRODUCTS if p["id"] in ids]
    skip = CLR.get("skip_top", 12)
    return live_items[skip:skip + CLR.get("count", 24)]


# ---------- images ----------
def img(url, w, attrs=""):
    """Product photo, resized and served as WebP by the free wsrv.nl image CDN so pages stay light on
    mobile data. Falls back to the original CJ photo if the CDN is ever down. Help: https://wsrv.nl/docs/
    Turn off with "image_cdn": false in data/config.json."""
    if not url or not CFG.get("image_cdn", True):
        return f'<img src="{e(url)}" {attrs}>'
    from urllib.parse import quote
    src = lambda x: f"https://wsrv.nl/?url={quote(url, safe='')}&amp;w={x}&amp;output=webp&amp;q=75"
    return (f'<img src="{src(w)}" srcset="{src(w // 2)} {w // 2}w, {src(w)} {w}w" sizes="(max-width:760px) 50vw, {w // 2}px" '
            f'decoding="async" onerror="this.onerror=null;this.removeAttribute(\'srcset\');this.src=\'{e(url)}\'" {attrs}>')


# ---------- seasons ----------
def season_start(season, year):
    m, d = map(int, season["live_from"].split("-"))
    return dt.date(year, m, d)


def season_timeline(today):
    """All season starts around today, newest first."""
    starts = []
    for y in (today.year - 1, today.year):
        for s in CFG["seasons"]:
            starts.append((season_start(s, y), s))
    starts = [x for x in starts if x[0] <= today]
    starts.sort(key=lambda x: x[0], reverse=True)
    return starts


def pick_packets(today):
    has = {p["packet"] for p in PRODUCTS}
    timeline = season_timeline(today)
    scheduled = timeline[0][1]
    live = next((s for _, s in timeline if s["id"] in has), None)
    if live is None:  # nothing older has products: use any packet with products
        live = next(s for s in CFG["seasons"] if s["id"] in has)
    clearance = None
    # the packet before the live one is on clearance for a few weeks after the switch
    for i, (start, s) in enumerate(timeline):
        if s["id"] == live["id"] and i + 1 < len(timeline):
            prev = timeline[i + 1][1]
            if prev["id"] in has and (today - start).days <= CFG["clearance_weeks"] * 7:
                clearance = prev
            break
    return scheduled, live, clearance


# ---------- html helpers ----------
def signup(src, title, text):
    """Newsletter signup form (posts to functions/api/subscribe.js via assets/app.js)."""
    return f"""<form class="nl" data-nl="{src}" novalidate><b class="nl-t">{title}</b><span class="nl-x">{text}</span>
<div class="nl-row"><label class="sr" for="nl-{src}">Email address</label><input id="nl-{src}" type="email" name="email" placeholder="Your email" autocomplete="email" required>
<input type="text" name="website" tabindex="-1" autocomplete="off" class="hp" aria-hidden="true"><button class="btn" type="submit">Sign up</button></div>
<span class="hint nl-msg" role="status"></span></form>"""


def nl_offer():
    pct = CFG.get("newsletter", {}).get("welcome_percent", 0)
    return f"Get {pct}% off your first order" if pct else "Get our deals first"


def fit(text, n=160):
    """Trim a meta description to n characters at a word boundary."""
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[:n - 1].rsplit(" ", 1)[0].rstrip(",;:") + "…"


# ---------- ATLAS (app.getservices.ai) publishing ----------
# ATLAS's GitHub connection commits three kinds of files to this repo:
#   blog/<slug>.html   finished blog posts (served at shopdress.us/blog/...)
#   sitemap.xml        repo-root sitemap where ATLAS adds each new post's URL
#   <key>.txt          IndexNow key file (lets ATLAS ping Bing/Yandex about new posts)
# The site is generated into public/, so the build copies these in and merges the
# blog URLs into the real sitemap. Help: README.md > "ATLAS blog publishing".
HAS_BLOG = os.path.isdir(os.path.join(ROOT, "blog")) and any(n.endswith(".html") and n != "index.html" for n in os.listdir(os.path.join(ROOT, "blog")))
INDEXNOW_KEY = re.compile(r"^[A-Za-z0-9-]{8,128}\.txt$")


def post_meta(u):
    """Card and sitemap details read from a blog post's own <head>: description, photo, alt text, dates."""
    text = open(os.path.join(ROOT, u), encoding="utf-8", errors="ignore").read()
    metas = {}
    for tag in re.findall(r"<meta\b[^>]*>", text, re.I):
        a = {k.lower(): html.unescape(v) for k, v in re.findall(r'([\w:-]+)="([^"]*)"', tag)}
        metas.setdefault(a.get("property") or a.get("name") or "", a.get("content", "").strip())
    def day(key, ld):
        m = re.search(r'"%s":\s*"(\d{4}-\d\d-\d\d)' % ld, text)
        return metas.get(key, "")[:10] or (m.group(1) if m else "")
    published = day("article:published_time", "datePublished")
    return {"desc": metas.get("description", ""), "image": metas.get("og:image", ""), "alt": metas.get("og:image:alt", ""),
            "published": published, "modified": day("article:modified_time", "dateModified") or published}


def post_photo(url, w):
    """A post's hero photo cropped to a 3:2 card. Unsplash resizes by URL; other hosts are used as they are."""
    base, _, _ = url.partition("?")
    return f"{base}?auto=format&fit=crop&w={w}&h={w * 2 // 3}&q=75" if base.startswith("https://images.unsplash.com/") else url


def blog_index(posts):
    """Body of /blog/: one photo card per post, plus Blog and breadcrumb structured data.
    Help: https://developers.google.com/search/docs/appearance/structured-data/article"""
    cards, ld_posts = "", []
    for n, (u, t) in enumerate(posts):
        m = post_meta(u)
        pic = ""
        if m["image"]:
            src = lambda w: e(post_photo(m["image"], w))
            srcset = f' srcset="{src(400)} 400w, {src(800)} 800w" sizes="(max-width:760px) 100vw, 370px"' if src(400) != src(800) else ""
            load = 'fetchpriority="high"' if n == 0 else 'loading="lazy"' if n > 2 else ""
            pic = f'<div class="img"><img src="{src(800)}"{srcset} alt="{e(m["alt"] or t)}" width="800" height="533" decoding="async" {load}></div>'
        d = dt.date.fromisoformat(m["published"]) if m["published"] else None
        date = f'<time datetime="{d.isoformat()}">{d.strftime("%B")} {d.day}, {d.year}</time>' if d else ""
        cards += (f'<li><article class="post-card">{pic}<div class="tx">{date}<h2><a href="../{u}">{e(t)}</a></h2>'
                  f'<p>{e(m["desc"])}</p><span class="more" aria-hidden="true">Read the guide →</span></div></article></li>')
        url = f"{SITE['domain']}/{clean_url(u)}"
        ld_posts.append({k: v for k, v in {"@type": "BlogPosting", "headline": t, "url": url, "mainEntityOfPage": url, "description": m["desc"],
                         "image": m["image"], "datePublished": m["published"], "dateModified": m["modified"],
                         "author": {"@type": "Organization", "name": "ShopDress Style Team", "url": SITE["domain"] + "/"}}.items() if v})
    blog_ld = {"@context": "https://schema.org", "@type": "Blog", "@id": f"{SITE['domain']}/blog/#blog", "url": f"{SITE['domain']}/blog/",
               "name": "ShopDress Style Blog", "description": BLOG_DESC, "inLanguage": "en-US",
               "publisher": {"@type": "Organization", "@id": f"{SITE['domain']}/#org", "name": SITE["name"], "url": SITE["domain"] + "/"},
               "blogPost": ld_posts}
    lds = "".join('<script type="application/ld+json">' + json.dumps(x).replace("</", "<\\/") + "</script>"
                  for x in (blog_ld, crumbs_ld([("Home", ""), ("Style blog", "blog/")])))
    return (f'{lds}<div class="wrap">{navbar("../", [("Style blog", None)], ("Home", "index.html"))}'
            f'<h1>ShopDress Style Blog: Outfit Ideas, Sizing and Deals</h1>'
            f'<p class="hint">Outfit ideas, size help and deal guides for women, men and kids from the ShopDress team.</p>'
            f'<ul class="posts">{cards}</ul></div>')


BLOG_DESC = "Outfit ideas, sizing help and budget style guides for women, men and kids. See what to wear, how to find your size and where to save, from the ShopDress team."


def atlas_files():
    """Copy ATLAS blog posts and the IndexNow key into public/. Returns [(url_path, title)] of posts."""
    posts = []
    blog = os.path.join(ROOT, "blog")
    if os.path.isdir(blog):
        shutil.copytree(blog, os.path.join(OUT, "blog"), dirs_exist_ok=True)
        for name in sorted(os.listdir(blog)):
            if name.endswith(".html") and name != "index.html":
                text = open(os.path.join(blog, name), encoding="utf-8", errors="ignore").read()
                m = re.search(r"<title>(.*?)</title>", text, re.S | re.I)
                title = html.unescape(m.group(1)).split("|")[0].strip() if m else name[:-5].replace("-", " ").title()
                posts.append((f"blog/{name}", title, post_meta(f"blog/{name}")["published"]))
    for name in os.listdir(ROOT):
        if INDEXNOW_KEY.match(name) and name not in ("requirements.txt",):
            shutil.copy(os.path.join(ROOT, name), os.path.join(OUT, name))
    posts.sort(key=lambda x: x[2], reverse=True)  # newest first, by the post's own publish date
    return [(u, t) for u, t, _ in posts]


def atlas_sitemap_urls():
    """URLs ATLAS added to the repo-root sitemap.xml (merged into the generated sitemap)."""
    f = os.path.join(ROOT, "sitemap.xml")
    if not os.path.exists(f):
        return []
    locs = re.findall(r"<loc>\s*(.*?)\s*</loc>", open(f, encoding="utf-8").read())
    return [l.replace(SITE["domain"] + "/", "", 1) for l in locs if l.startswith(SITE["domain"] + "/") and l != SITE["domain"] + "/"]


PID_DEPT = {p["id"]: p["dept"] for p in PRODUCTS}


def amazon_strip(path):
    """Amazon picks carousel, placed just above the footer. Department pages and their product pages
    show that department's picks; every other page shows the 'home' mix (data/amazon.json -> depts).
    Links carry the Associates tag; images load straight from Amazon (never re-hosted).
    Help: https://affiliate-program.amazon.com/help/operating/agreement"""
    top = path.split("/")[0]
    dept = PID_DEPT.get(path[2:-5]) if path.startswith("p/") else top
    if dept not in AMZ["titles"] or dept == "home":
        dept = "home"
    items = [i for i in AMZ["items"] if dept in i["depts"]]
    if not items:
        return ""
    cards = "".join(
        f'<a class="amz-card" href="https://www.amazon.com/dp/{e(i["asin"])}?tag={e(AMZ["tag"])}" target="_blank" rel="nofollow sponsored noopener">'
        f'<div class="img"><img src="https://m.media-amazon.com/images/I/{e(i["img"])}._AC_SL400_.jpg" alt="{e(i["name"])}" loading="lazy" width="300" height="400"></div>'
        f'<div class="nm">{e(i["name"])}</div><span class="amz-btn">See price on Amazon</span></a>' for i in items)
    return (f'<section class="wrap amz" aria-label="Amazon picks"><h2>{e(AMZ["titles"][dept]).replace("Amazon", "<span>Amazon</span>")}</h2>'
            f'<div class="car" data-car><button class="ar l" type="button" aria-label="Previous Amazon picks" hidden>‹</button>'
            f'<div class="tiles">{cards}</div><button class="ar r" type="button" aria-label="Next Amazon picks">›</button></div>'
            f'<p class="amz-note">Sold and shipped by Amazon sellers, not ShopDress. As an Amazon Associate we earn from qualifying purchases. '
            f'<a href="https://affiliate-program.amazon.com/help/operating/agreement" target="_blank" rel="noopener">What this means</a></p></section>')


def duffield_page():
    """Classic Dresses, Bags & Pearls: 21 Duffield Lane picks on real models, on their own page /classic-style/, same edit as Curated4Her.
    Partner links via Rakuten (u1=shopdress-duffield-N). Edit data/duffield.json. Help: README.md > "Classic style page"."""
    d = DLN
    def lk(murl, tag):
        return f'https://click.linksynergy.com/deeplink?id={d["link_id"]}&amp;mid={d["mid"]}&amp;murl={murl}&amp;u1=shopdress-duffield-{tag}'
    def badge(i):
        return f'<span class="dl-badge">{e(i["badge"])}</span>' if i.get("badge") else ""
    cards = "".join(
        f'<a class="dl-card" href="{lk(i["murl"], i["n"])}" target="_blank" rel="sponsored nofollow noopener">'
        f'<div class="img"><img src="{e(i["img"])}" alt="{e(i["name"])}" loading="lazy" width="300" height="400">'
        f'{badge(i)}</div>'
        f'<small>{e(i["kind"])}</small><div class="nm">{e(i["name"])}</div><b>{e(i["price"])}</b><span class="dl-btn">Shop now ↗</span></a>'
        for i in d["items"])
    body = (f'<div class="wrap dl">{navbar("../", [("Classic Style", None)], ("Home", "index.html"))}<div class="dl-head"><div>'
            f'<p class="dl-eyebrow">{e(d["eyebrow"])}</p><h1>{e(d["title"])}</h1><p class="hint">{e(d["sub"])}</p><p class="dl-fit">{e(d["fit"])}</p></div>'
            f'<div class="dl-act"><a class="dl-shop" href="{lk(d["shop_all"], "all")}" target="_blank" rel="sponsored nofollow noopener">Shop the collection ↗</a></div></div>'
            f'<p class="amz-note">Sold and shipped by our partner boutique, not ShopDress. Tap a pick to check the live price, sizes and shipping on their site. '
            f'Prices checked {e(d["checked"])} and may change. We may earn a commission at no extra cost to you. <a href="../help/faq.html">How partner picks work</a></p>'
            f'<div class="dl-grid">{cards}</div></div>'
            f'<script type="application/ld+json">{json.dumps(crumbs_ld([("Home", ""), ("Classic Style", "classic-style/")]))}</script>')
    write("classic-style/index.html", page(f'{d["title"]}: Partner Picks | ShopDress', body,
          f'{len(d["items"])} classic dresses, matching sets, handbags and pearl and gold jewelry from our partner boutique, picked by ShopDress.', "classic-style/", 1))


def chambelli_strip(path):
    """Shop Chambelli picks: Chambelli's approved products for ShopDress (20-50 CJ items), drawn by assets/app.js
    in the same style as the Shop Amazon section, on the home page and blog. Products come from Chambelli's feed
    (chambelli.getservices.ai/v1/carousels/shopdress/article-footer) and loads, views and clicks are reported to
    Chambelli analytics, the same as its widget. The section stays hidden when no products are approved.
    Manage products: chambelli.getservices.ai/carousels"""
    if path not in ("", "index.html") and not path.startswith("blog"):
        return ""
    api = "https://chambelli.getservices.ai"
    return (f'<section class="wrap amz chm" aria-label="Shop Chambelli picks" data-chambelli data-api="{api}" data-site="shopdress" '
            f'data-placement="article-footer" hidden><h2>Shop <span>Chambelli</span> picks</h2>'
            f'<div class="car" data-car><button class="ar l" type="button" aria-label="Previous Chambelli picks" hidden>‹</button>'
            f'<div class="tiles"></div><button class="ar r" type="button" aria-label="Next Chambelli picks">›</button></div>'
            f'<p class="amz-note">Sold and shipped by <a href="https://chambelli.com/us/?utm_source=shopdress&amp;utm_medium=picks" target="_blank" rel="noopener"><b>chambelli.com</b></a>, our partner shop. Prices in US dollars. Each item opens on the Chambelli store page. '
            f'<a class="chm-more" href="https://chambelli.com/us/?utm_source=shopdress&amp;utm_medium=picks" target="_blank" rel="noopener">Shop more at chambelli.com →</a></p></section>')


def clean_url(path):
    """Public URL for a built file. The host serves x.html at /x (it 301s the .html form), so
    canonicals and the sitemap use the final URL; otherwise Google logs "Page with redirect".
    Help: https://developers.google.com/search/docs/crawling-indexing/consolidate-duplicate-urls"""
    return path[:-5] if path.endswith(".html") and not path.endswith("index.html") else path


SOCIAL_ICONS = {  # simple 24x24 outline icons for footer social links (data/config.json -> site -> social)
    "instagram": '<rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4"/><circle cx="17.5" cy="6.5" r="1" fill="currentColor"/>',
    "facebook": '<path d="M14 8h3V4h-3a4 4 0 0 0-4 4v3H7v4h3v6h4v-6h3l1-4h-4V8.5a.5.5 0 0 1 .5-.5z"/>',
    "linkedin": '<rect x="3" y="3" width="18" height="18" rx="3"/><path d="M8 10v7M8 7v.01M12 17v-7m0 3a3 3 0 0 1 6 0v4"/>',
    "youtube": '<rect x="2.5" y="5.5" width="19" height="13" rx="4"/><path d="M10 9.5v5l4.5-2.5z" fill="currentColor"/>',
    "x": '<path d="M4 4l16 16M20 4L4 20"/>',
    "tiktok": '<path d="M14 3v11.5a3.5 3.5 0 1 1-3.5-3.5M14 3c.5 2.5 2.5 4.5 5 4.5"/>',
    "pinterest": '<circle cx="12" cy="12" r="9"/><path d="M11 8.5c3-1 5 .8 4.5 3.3-.4 2-2.2 3-3.7 2.2M12 11l-2.5 9"/>',
}


def footer_contact():
    """Email always; phone and address only when set in data/config.json -> site."""
    rows = [f'<a href="mailto:{e(SITE["support_email"])}"><span aria-hidden="true">✉</span> {e(SITE["support_email"])}</a>']
    if SITE.get("phone"):
        tel = re.sub(r"[^0-9+]", "", SITE["phone"])
        rows.append(f'<a href="tel:{tel}"><span aria-hidden="true">☎</span> {e(SITE["phone"])}</a>')
    if SITE.get("address"):
        rows.append(f'<span class="addr"><span aria-hidden="true">⌂</span> {e(SITE["address"])}</span>')
    return '<div class="ftr-contact">' + "".join(rows) + "</div>"


def footer_social():
    links = []
    for sname in SITE.get("social", []):
        icon = SOCIAL_ICONS.get(sname["name"].lower())
        if icon and sname.get("url"):
            links.append(f'<a href="{e(sname["url"])}" target="_blank" rel="noopener" aria-label="{e(sname["name"])}" title="{e(sname["name"])}">'
                         f'<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{icon}</svg></a>')
    return f'<div class="social">{"".join(links)}</div>' if links else ""


def page(title, body, desc="", path="", depth=0, image="", noindex=False, og_type="website"):
    up = "../" * depth
    desc = fit(desc or SITE["tagline"])
    image = image or (SEASON_HERO + "?auto=format&fit=crop&w=1200&h=630&q=70" if SEASON_HERO else "")
    nav = "".join(f'<a href="{up}{d["id"]}/">{e(d["name"])}</a>' for d in DEPTS)
    canonical = SITE["domain"] + "/" + clean_url(path)
    return f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{canonical}">
{'<meta name="robots" content="noindex">' if noindex else ''}
<meta property="og:title" content="{e(title)}"><meta property="og:site_name" content="ShopDress"><meta property="og:type" content="{og_type}">
<meta property="og:description" content="{e(desc)}"><meta property="og:url" content="{canonical}">{f'<meta property="og:image" content="{e(image)}">' if image else ''}
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#111111">
<link rel="icon" href="/favicon.ico" sizes="48x48"><link rel="icon" href="{up}assets/favicon.svg" type="image/svg+xml"><link rel="icon" href="{up}assets/icon-192.png" sizes="192x192" type="image/png"><link rel="icon" href="{up}assets/favicon-32.png" sizes="32x32" type="image/png">
<link rel="apple-touch-icon" href="{up}assets/apple-touch-icon.png"><link rel="manifest" href="{up}site.webmanifest">
<link rel="preconnect" href="https://wsrv.nl" crossorigin>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap">
<link rel="stylesheet" href="{up}assets/style.css?v={ASSET_V}">
</head><body>
<a class="skip" href="#main">Skip to main content</a>
{sale_bar(up)}<div class="topbar">{FREE_SHIP}<span class="tb-x"> · Damaged or wrong? Free replacement</span> · <a href="{up}help/shipping.html">Shipping help</a></div>
<header class="hdr"><div class="wrap hdr-in">
<a class="logo" href="{up}index.html" aria-label="ShopDress home"><span class="mark" aria-hidden="true"><svg viewBox="8 4 48 56" width="20" height="22"><path fill="#fff" d="M25 7h3.6l2.2 8.4h2.4L35.4 7H39l-2 12.6c2.6 1.7 3.6 4.2 2.8 6.9L51 53.5c-12.2 4.6-25.8 4.6-38 0l11.2-27c-.8-2.7.2-5.2 2.8-6.9z"/><path fill="#e63946" d="M24.6 25.2h14.8l1.1 3.6H23.5z"/></svg></span><span>Shop<b>Dress</b></span></a>
<nav class="nav" aria-label="Departments">{nav}<a class="clr" href="{up}clearance/">Clearance</a></nav>
<form class="hsearch" action="{up}search/" role="search"><label class="sr" for="hq">Search styles</label><input id="hq" name="q" type="search" placeholder="Search styles" autocomplete="off"></form>
<a class="search-link" href="{up}search/" aria-label="Search">Search</a>
<a class="cart-link" href="{up}cart.html" aria-label="Cart">Cart <span id="cart-count">0</span></a>
</div></header>
<main id="main" tabindex="-1">{body}</main>
{"" if path.startswith(("cart", "checkout")) else amazon_strip(path)}
{chambelli_strip(path)}
<button class="totop" type="button" data-totop hidden aria-label="Back to top">↑ Top</button>
<footer class="ftr">{"" if 'data-nl="home"' in body else '<div class="wrap">' + signup("footer", nl_offer(), f'New arrivals, clearance drops and members-only deals. Unsubscribe anytime. <a href="{up}help/privacy.html">Privacy</a>') + '</div>'}<div class="wrap ftr-trust"><span>{FREE_SHIP}</span><span>Damaged or wrong? Free fix</span><span>Secure checkout</span><span>Brand-new styles only</span></div><div class="wrap ftr-in">
<div class="ftr-brand"><a class="logo" href="{up}index.html" aria-label="ShopDress home"><span class="mark" aria-hidden="true"><svg viewBox="8 4 48 56" width="20" height="22"><path fill="#fff" d="M25 7h3.6l2.2 8.4h2.4L35.4 7H39l-2 12.6c2.6 1.7 3.6 4.2 2.8 6.9L51 53.5c-12.2 4.6-25.8 4.6-38 0l11.2-27c-.8-2.7.2-5.2 2.8-6.9z"/><path fill="#e63946" d="M24.6 25.2h14.8l1.1 3.6H23.5z"/></svg></span><span>Shop<b>Dress</b></span></a><p>{e(SITE['tagline'])}.</p>{footer_contact()}{footer_social()}</div>
<div><h4>Help</h4><a href="{up}help/shipping.html">Shipping &amp; delivery</a><a href="{up}help/returns.html">Returns &amp; refunds</a><a href="{up}help/size-guide.html">Size guide</a><a href="{up}help/faq.html">FAQ</a><a href="{up}help/contact.html">Contact us</a></div>
<div><h4>Shop</h4>{''.join(f'<a href="{up}{d["id"]}/">{e(d["name"])}</a>' for d in DEPTS)}</div>
<div><h4>Deals</h4><a href="{up}clearance/">Clearance</a>{''.join(f'<a href="{up}under-{n}/">Under ${n}</a>' for n in BANDS)}<a href="{up}women/#party-dresses">Party dresses</a></div>
<div><h4>Company</h4><a href="{up}help/about.html">About ShopDress</a>{f'<a href="{up}blog/">Style blog</a>' if HAS_BLOG else ''}<a href="{up}help/privacy.html">Privacy</a><a href="{up}help/terms.html">Terms</a></div>
</div><div class="wrap ftr-bottom"><p class="copy">© {dt.date.today().year} ShopDress · shopdress.us</p><p class="pay" aria-label="Ways to pay"><span>Visa</span><span>Mastercard</span><span>Amex</span>{"<span>PayPal</span>" if PAYPAL else ""}<span>Apple Pay</span></p>{GS_BADGE if SITE.get("powered_by") else ''}</div></footer>
<script src="{up}assets/app.js?v={ASSET_V}"></script>
</body></html>"""


def card(p, up, clearance=False, hidden=False, tags_of=None):
    clearance = clearance or p["id"] in PICKS
    price = price_of(p)
    now = now_price(p, clearance)
    sale = now < price  # Clearance / sale tag only when it's really cheaper than the regular price
    old = was_price(p)
    was = f'<s>${old:.2f}</s> ' if old > now else ""
    label = "Clearance" if clearance else ('<span aria-hidden="true">🎄</span> Sale' if on_promo(p) else "")
    t = tags_of(p) if tags_of else p.get("for")
    tags = f' data-for="{" ".join(t)}"' if t else ""
    return f"""<a class="card{' on-sale' if sale and label else ''}{' more' if hidden else ''}"{tags} data-price="{now:.2f}" href="{up}p/{p['id']}.html">
<div class="img">{img(p['image'], 600, f'alt="{e(p["name"])}" loading="lazy" width="300" height="400"')}{f'<span class="tag{" tag-sale" if not clearance else ""}">{label}</span>' if sale and label else ''}</div>
<div class="nm">{e(p['name'])}</div><div class="pr">{was}{'From ' if has_range(p) else ''}<b>${now:.2f}</b></div></a>"""


# Department tabs (data/config.json -> departments -> tabs): filter buttons such as Women / Men / Active Women.
# Each product says who it is for in data/products.json -> "for". assets/app.js does the filtering;
# a link like /accessories/#men opens that tab directly. Empty tabs are hidden.
def tab_bar(d, items, tags_of=None):
    tags_of = tags_of or (lambda p: p.get("for", ()))
    tabs = [(t, sum(t["id"] in tags_of(p) for p in items)) for t in d.get("tabs", [])]
    tabs = [(t, n) for t, n in tabs if n]
    if not tabs:
        return ""
    btns = "".join(f'<button type="button" class="tab" data-tab="{t["id"]}" aria-pressed="false">{e(t["name"])} <small>{n}</small></button>' for t, n in tabs)
    return (f'<div class="tabs" data-tabs role="group" aria-label="Filter {e(d["name"].lower())}">'
            f'<button type="button" class="tab on" data-tab="" aria-pressed="true">All <small>{len(items)}</small></button>{btns}</div>'
            f'<p class="hint">{e(d.get("tab_hint") or "Pick a tab to see styles for women, men, active or kids. Unisex styles show in more than one tab.")} '
            f'<a href="../help/size-guide.html">Size guide</a></p>')


# Department sections (data/config.json -> departments -> sections), e.g. Men: Jackets / Blazers / Coats / Shorts.
# Each product lands in the first section (in section_order) whose match words are in its name, or in
# products.json -> "section" if set. Jump buttons at the top link to each section; each section has its own grid.
def section_of(d, p):
    if p.get("section"):
        return p["section"]
    secs = {s_["id"]: s_ for s_ in d["sections"]}
    for sid in d.get("section_order") or list(secs):
        if re.search(r"\b(" + secs[sid]["match"] + r")", p["name"], re.I):
            return sid
    return "more"


def sectioned_grid(d, items, up):
    groups = {}
    for p in items:
        groups.setdefault(section_of(d, p), []).append(p)
    secs = [(s_["id"], s_["name"]) for s_ in d["sections"]] + [("more", "More styles")]
    secs = [(sid, name, groups[sid]) for sid, name in secs if groups.get(sid)]
    nav = ('<nav class="tabs" aria-label="Jump to a section">'
           + "".join(f'<a class="tab" href="#{sid}">{e(name)} <small>{len(g)}</small></a>' for sid, name, g in secs) + "</nav>"
           + '<p class="hint">Tap a button to jump to that section. <a href="../help/size-guide.html">Size guide</a></p>')
    body = "".join(f'<section class="dept-sec" id="{sid}"><h2>{e(d["name"])}\'s {e(name.lower())} <small class="hint">{len(g)} styles</small></h2>{grid(g, up)}</section>'
                   for sid, name, g in secs)
    return nav + body


# "Also shop" links on clothing pages that open the matching Accessories / Shoes tab
SHOP_MORE = {
    "women": [("Women's accessories", "accessories/#women"), ("Women's shoes", "shoes/#women")],
    "men": [("Men's accessories", "accessories/#men"), ("Men's shoes", "shoes/#men")],
    "kids": [("Boys' accessories", "accessories/#boys"), ("Girls' accessories", "accessories/#girls"),
             ("Boys' shoes", "shoes/#boys"), ("Girls' shoes", "shoes/#girls")],
    "active": [("Active accessories for women", "accessories/#active-women"), ("Active accessories for men", "accessories/#active-men")],
}


def shop_more(dept):
    links = SHOP_MORE.get(dept)
    return ('<p class="also">Also shop: ' + " · ".join(f'<a href="../{u}">{e(n)}</a>' for n, u in links) + "</p>") if links else ""


def navbar(up, crumbs, back=None):
    """Back link + breadcrumbs shown at the top of inner pages.
    crumbs = [(name, href or None)], href relative to the site root. The Back link goes to the page the
    shopper came from (assets/app.js uses the browser history when they came from ShopDress); if they
    arrived from Google or a link, it goes to `back` = (label, href), or else to the last linked crumb."""
    trail = [("Home", "index.html")] + crumbs
    links = [c for c in trail if c[1]]
    label, href = back or (links[-1][0], links[-1][1])
    parts = [f'<a href="{up}{h}">{e(n)}</a>' if h else f'<span aria-current="page">{e(n)}</span>' for n, h in trail]
    return (f'<div class="navbar"><a class="back" href="{up}{href}" data-back>← Back to {e(label)}</a>'
            f'<nav class="crumbs" aria-label="Breadcrumb">{" › ".join(parts)}</nav></div>')


def tools(n):
    """Sort menu above a product grid (assets/app.js does the sorting in the browser)."""
    if n < 2:
        return ""
    return ('<div class="tools"><label class="sort">Sort by <select data-sort aria-describedby="sort-help">'
            '<option value="">Most popular</option><option value="price-asc">Price: low to high</option>'
            '<option value="price-desc">Price: high to low</option></select></label>'
            '<span class="hint" id="sort-help">Most popular shows the best sellers first.</span></div>')


PAGE_SIZE = 48  # cards shown per page on department and Clearance pages; "Show more" reveals the next batch


def grid(items, up, clearance=False, tags_of=None):
    cards = "".join(card(p, up, clearance, i >= PAGE_SIZE, tags_of) for i, p in enumerate(items))
    if len(items) <= PAGE_SIZE:
        return '<div class="grid">' + cards + "</div>"
    return (f'<div class="grid paged" data-step="{PAGE_SIZE}">' + cards + "</div>"
            f'<p class="more-row"><button class="btn ghost-dark" data-more>Show more styles</button> '
            f'<span class="hint" data-shown>Showing {PAGE_SIZE} of {len(items)}</span></p>')


HOME_CAROUSEL = 20  # products in each home page carousel (Trending now, Deals under $N, Clearance)


def carousel(items, up, label, clearance=False):
    """Swipeable product row with left/right arrows (assets/app.js -> [data-car]). Phones swipe; arrows hide at the ends."""
    cards = "".join(card(p, up, clearance) for p in items)
    return (f'<div class="car pcar" data-car><button class="ar l" type="button" aria-label="Previous {e(label)}" hidden>‹</button>'
            f'<div class="tiles">{cards}</div><button class="ar r" type="button" aria-label="Next {e(label)}">›</button></div>')


SIZES = {
    "shoes": ["US 6", "US 7", "US 8", "US 9", "US 10", "US 11"],
    "kids": ["2T", "3T", "4T", "5", "6", "7", "8"],
}


def sizes_for(p):
    if p["dept"] == "accessories":
        return ["One size"]
    if p["weight"] == "l" and p["dept"] not in ("active", "intimates"):
        return ["One size"]
    return SIZES.get(p["dept"], ["S", "M", "L", "XL", "2XL", "3XL"])


def cdn_url(url, w):
    if not url or not CFG.get("image_cdn", True):
        return url
    from urllib.parse import quote
    return f"https://wsrv.nl/?url={quote(url, safe='')}&w={w}&output=webp&q=75"


def variant_picker(p, vopts):
    """Color swatches (CJ's own photo of each color) + the sizes that really exist for the picked color.
    assets/app.js swaps the photo, sizes and exact price when the shopper picks. Returns (html, first variant)."""
    first = vopts[0]
    colors = list(dict.fromkeys(o["color"] for o in vopts if o["color"]))
    sizes = [o["size"] for o in vopts if o["color"] == first["color"] and o["size"]] or ["One size"]
    html_ = ""
    if colors:
        img_of = {}
        for o in vopts:
            img_of.setdefault(o["color"], o["image"])
        sw = "".join(
            f'<button type="button" class="sw{" on" if c == first["color"] else ""}" data-c="{e(c)}" aria-pressed="{"true" if c == first["color"] else "false"}" title="{e(c)}">'
            + (img(img_of[c], 120, f'alt="{e(c)}" loading="lazy" width="52" height="52"') if img_of[c] else f'<span>{e(c)}</span>')
            + "</button>" for c in colors)
        html_ += (f'<fieldset class="swatches" data-colors><legend>Color: <b data-color-name>{e(first["color"])}</b> '
                  f'<span class="hint">({len(colors)} {"colors" if len(colors) > 1 else "color"})</span></legend>{sw}</fieldset>')
    data = [{"v": o["vid"], "c": o["color"], "s": o["size"], "p": o["price"], "w": o["was"], "i": o["image"],
             "d": cdn_url(o["image"], 1000)} for o in vopts]
    blob = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    html_ += f'<script type="application/json" id="sd-variants">{blob}</script>'
    return html_, "".join(f"<option>{e(z)}</option>" for z in sizes), first


def product_page(p, clearance=False, related=()):
    clearance = clearance or p["id"] in PICKS
    price = price_of(p)
    now = now_price(p, clearance)
    promo = on_promo(p, clearance) and now < price
    opts = "".join(f"<option>{e(s)}</option>" for s in sizes_for(p))
    vopts = variant_options(p, clearance)
    picker, first = "", None
    if vopts:
        picker, opts, first = variant_picker(p, vopts)
    dept = next(d for d in DEPTS if d["id"] == p["dept"])
    dname = dept["name"]
    # if this department has tabs (Accessories, Shoes), breadcrumbs point at the product's own tab, e.g. Accessories › Women
    tab = next((t for t in dept.get("tabs", []) if t["id"] in p.get("for", ())), None)
    crumbs = [(dname, p["dept"] + "/")] + ([(tab["name"], f'{p["dept"]}/#{tab["id"]}')] if tab else [])
    ld = {
        "@context": "https://schema.org", "@type": "Product", "name": p["name"], "image": [p["image"]],
        "description": p["desc"], "brand": {"@type": "Brand", "name": "ShopDress"}, "sku": p["id"],
        "offers": {"@type": "Offer", "priceCurrency": "USD", "price": f"{now:.2f}", "itemCondition": "https://schema.org/NewCondition",
                   "availability": "https://schema.org/InStock", "url": f"{SITE['domain']}/p/{p['id']}",
                   "seller": {"@type": "Organization", "name": SITE["name"]},
                   "shippingDetails": dict(SHIP, shippingRate={"@type": "MonetaryAmount", "currency": "USD",
                                           "value": 0 if now >= PR["free_shipping_over"] else CFG["checkout"].get("shipping_flat", 0)}),
                   "hasMerchantReturnPolicy": RETURNS},
    }
    if promo:  # sale price is valid until the day before the sale ends (Google shows the date)
        ld["offers"]["priceValidUntil"] = (dt.date.fromisoformat(PROMO_CFG["ends"]) - dt.timedelta(days=1)).isoformat()
        # Google Merchant listings asks for validFrom alongside a dated sale price (Search Console: Missing field 'validFrom')
        # Help: https://developers.google.com/search/docs/appearance/structured-data/merchant-listing
        ld["offers"]["validFrom"] = PROMO_CFG["starts"]
    if p.get("cat"):
        ld["category"] = p["cat"]
    bc = crumbs_ld([("Home", ""), (dname, p["dept"] + "/"), (p["name"], f"p/{p['id']}.html")])
    more = "".join(card(r, "../") for r in related)
    body = f"""<div class="wrap pd">
{navbar("../", crumbs, (dname, p["dept"] + "/"))}<a class="skip" href="#buy">Skip to Add to cart</a>
<div class="pd-grid">
<div class="pd-img">{img(p['image'], 1000, f'alt="{e(p["name"])}" fetchpriority="high" width="500" height="667"')}</div>
<div class="pd-info">
<h1>{e(p['name'])}</h1>
{(f'<div class="pd-price{" on-sale" if now < price else ""}" data-pd-price>' + (f'<s>${first["was"]:.2f}</s> ' if first["was"] else '') + f'<b>${first["price"]:.2f}</b></div>') if first else
 (f'<div class="pd-price{" on-sale" if now < price else ""}">' + (f'<s>${was_price(p):.2f}</s> ' if now < was_price(p) else '') + ('From ' if has_range(p) else '') + f'<b>${now:.2f}</b></div>'
  + ('<p class="hint">Price depends on the size and color you pick. You&#39;ll see the exact price at checkout before you pay.</p>' if has_range(p) else ''))}
{f'<p class="sale-note"><a href="../{e(PROMO_CFG.get("slug", "christmas-sale"))}/">{e(PROMO_CFG.get("emoji", ""))} {e(PROMO_CFG.get("name", "Sale"))}</a> price until {sale_end_label()}. Welcome codes don&#39;t apply to sale items.</p>' if promo else ''}
<p>{e(p['desc'])}</p>
{picker}
<label>Size <a class="help" href="../help/size-guide.html">Size guide</a>
<select id="size">{opts}</select></label>
<p class="hint">These styles often run 1–2 sizes small. If you're between sizes, pick the larger one. See the <a href="../help/size-guide.html">size guide</a> for measurements.</p>
{'' if first else """<label>Color
<input id="color" placeholder="As pictured (or type the color you want)"></label>
<p class="hint">Want a color you see in the photo? Type it here and we'll confirm it before shipping.</p>"""}
<button class="btn" id="buy" data-add='{e(json.dumps({"id": p["id"], "name": p["name"], "price": now, "image": p["image"]}))}'{(f' data-vid="{e(first["vid"])}" data-color="{e(first["color"] or "As pictured")}" data-size="{e(first["size"] or "One size")}" data-price="{first["price"]:.2f}" data-img="{e(first["image"])}"') if first else ''}>Add to cart</button>
<ul class="perks"><li>🚚 Ships from a US warehouse. Usually arrives in 5–10 business days. <a href="../help/shipping.html">Shipping help</a></li>
<li>🛡️ Damaged or wrong item? Free replacement or refund. <a href="../help/returns.html">How it works</a></li>
<li>💬 Questions? <a href="../help/contact.html">Contact us</a></li></ul>
</div></div>
<div class="buybar" data-buybar><div><b>${(first["price"] if first else now):.2f}</b><span class="hint" data-buybar-size>{'One size' if opts.count('<option>') == 1 else 'Pick a size'}</span></div>
<button class="btn" data-buy>Add to cart</button></div>
{f'<section><h2>More {e(dname.lower())} styles you may like</h2><div class="grid">{more}</div></section>' if more else ''}</div>
<script type="application/ld+json">{json.dumps(ld)}</script>
<script type="application/ld+json">{json.dumps(bc)}</script>"""
    desc = (f"{p['desc'].rstrip('.')}. {'On clearance now' if clearance else 'On sale now' if promo else 'Now'}{'from ' if has_range(p) else ''}${now:.2f} at ShopDress. "
            f"{FREE_SHIP}.")
    title = f"{p['name']}{' – $%.2f' % now if len(p['name']) <= 32 else ''} | ShopDress"
    return page(title, body, desc, f"p/{p['id']}.html", depth=1, image=p["image"], og_type="product")


# Contact form (Contact page). Topics must match TOPICS in functions/api/contact.js. A link such as
# contact.html?topic=return opens the page with that topic already picked. Setup help: README.md > "Contact form".
CONTACT_TOPICS = [("order", "Where is my order?"), ("return", "Return or refund request"), ("wrong", "Damaged or wrong item"),
                  ("size", "Size or product question"), ("payment", "Payment question"), ("other", "Something else")]
CONTACT_FORM = f"""<form class="cform" id="contact-form" data-contact data-email="{SITE['support_email']}" novalidate>
<label for="cf-topic">What do you need help with?</label>
<select id="cf-topic" name="topic">{"".join(f'<option value="{k}">{html.escape(v)}</option>' for k, v in CONTACT_TOPICS)}</select>
<p class="cf-note" data-return-note hidden>We replace or refund damaged, faulty or wrong items for free if you tell us within 7 days of delivery. All other sales are final. <a href="returns.html">Returns policy</a></p>
<label for="cf-name">Your name</label><input id="cf-name" name="name" autocomplete="name" maxlength="120" required>
<label for="cf-email">Email</label><input id="cf-email" name="email" type="email" autocomplete="email" maxlength="254" required>
<label for="cf-order">Order number (optional)</label><input id="cf-order" name="order" maxlength="60" aria-describedby="cf-order-help">
<p class="hint" id="cf-order-help">No order number? Use the same email you ordered with and we'll find it.</p>
<label for="cf-message">Message</label><textarea id="cf-message" name="message" rows="6" minlength="10" maxlength="5000" required aria-describedby="cf-message-help"></textarea>
<p class="hint" id="cf-message-help">For a damaged or wrong item, tell us what's wrong. You can send photos by replying to our confirmation email.</p>
<div class="hp" aria-hidden="true"><label for="cf-website">Website</label><input id="cf-website" name="website" tabindex="-1" autocomplete="off"></div>
<button class="btn" type="submit">Send message</button>
<p class="cf-msg" role="status" aria-live="polite"></p>
</form>"""
HELP_DESC = {  # meta descriptions for help pages (what Google shows under the link)
    "shipping": "How ShopDress shipping works: orders ship from a US warehouse in 1–3 business days and arrive in 5–10. " + FREE_SHIP + ".",
    "returns": "ShopDress returns policy: damaged or wrong item? Send a photo within 7 days and we replace or refund it free, nothing to send back. All other sales are final.",
    "size-guide": "ShopDress size guide for women, men, kids and shoes, with measurements in inches. Our styles often run small, so check before you order.",
    "faq": "Answers to common ShopDress questions: why prices are low, delivery times, returns, sales tax, new season collections and discount codes.",
    "contact": "Contact ShopDress customer service with our form or by email. We answer every message within 1 business day, including order, size and return questions.",
}
HELP = {
    "shipping": ("Shipping & delivery", f"""
<p>Every order ships from our partner's <b>US warehouse</b>. Most orders are processed in 1–3 business days and arrive in <b>5–10 business days</b>.</p>
<ul><li>{SHIP_RULE}</li>
<li>When your order ships, we email you a tracking number. Track it at the carrier link in that email.</li>
<li>If items in one order ship separately, you'll get a tracking number for each one.</li>
<li>We currently ship to the 50 US states only.</li></ul>
<p>Has it been more than 10 business days? <a href="contact.html">Contact us</a> and we'll check on your order."""),
    "returns": ("Returns & refunds", """
<p><b>Item arrived damaged, faulty or not what you ordered?</b> We'll replace it or refund it for free, and you won't need to send anything back.</p>
<ol><li>Within <b>7 days of delivery</b>, send us a <a href="contact.html?topic=wrong">return request</a> with your order number. Then reply to our confirmation email with a photo of the item (and the label, if it's the wrong item).</li>
<li>We reply within 1 business day and send a replacement, or refund you if you prefer.</li>
<li>Refunds go back to your original payment method (card or PayPal) within 5–7 business days.</li></ol>
<p><a class="btn" href="contact.html?topic=wrong">Start a return request</a></p>
<p><b>All other sales are final.</b> Our styles ship straight from the supplier's US warehouse at off-price prices, so we can't take back items that fit poorly or that you've changed your mind about. Please check the <a href="size-guide.html">size guide</a> before you order. Many styles run 1–2 sizes small.</p>
<p>Didn't get your order? If tracking hasn't moved for 10 business days, <a href="contact.html">contact us</a> and we'll sort it out.</p>"""),
    "size-guide": ("Size guide", """
<p><b>Important:</b> many of our styles use international sizing that runs <b>1–2 sizes smaller</b> than typical US sizes. If you're between sizes, choose the larger one.</p>
<table class="tbl"><tr><th>Size</th><th>US women</th><th>US men</th><th>Bust/chest (in)</th><th>Waist (in)</th></tr>
<tr><td>S</td><td>2–4</td><td>34–36</td><td>32–34</td><td>25–27</td></tr>
<tr><td>M</td><td>6–8</td><td>38–40</td><td>35–37</td><td>28–30</td></tr>
<tr><td>L</td><td>10–12</td><td>42–44</td><td>38–40</td><td>31–33</td></tr>
<tr><td>XL</td><td>14</td><td>46</td><td>41–43</td><td>34–36</td></tr>
<tr><td>2XL</td><td>16</td><td>48</td><td>44–46</td><td>37–39</td></tr>
<tr><td>3XL</td><td>18</td><td>50</td><td>47–49</td><td>40–42</td></tr></table>
<p><b>How to measure:</b> bust/chest at the fullest part, waist at the narrowest part, with the tape level and snug.</p>
<p><b>Kids:</b> sizes 2T–8 go by age, so pick the size for your child's age or one size up for growing room. <b>Shoes:</b> US sizes. If you're between sizes, go half a size up.</p>
<p>Still unsure? <a href="contact.html">Ask us</a> before you order and we'll check the exact measurements for that item.</p>"""),
    "faq": ("Frequently asked questions", f"""
<h3>Why are prices so low?</h3><p>We sell brand-new, unbranded fashion straight from the supplier's US warehouse, the same off-price idea as big discount stores, with no store rent to pay for.</p>
<h3>How long does delivery take?</h3><p>Usually 5–10 business days. See <a href="shipping.html">Shipping &amp; delivery</a>.</p>
<h3>Do you change your styles?</h3><p>Yes. We bring in a new season collection four times a year (Winter, Spring, Summer and Fall). Last season's styles move to <a href="../clearance/">Clearance</a> for a few weeks.</p>
<h3>Can I return something?</h3><p>If your item arrives damaged or wrong, we replace or refund it free (send a photo within 7 days). Other sales are final, so please check the size guide first. See <a href="returns.html">Returns &amp; refunds</a>.</p>
<h3>Is sales tax included?</h3><p>Any sales tax that applies is shown at checkout before you pay.</p>
<h3 id="codes">How do I get a discount code?</h3><p>Sign up for our newsletter at the bottom of any page. We email you a one-use code for {CFG.get("newsletter", {}).get("welcome_percent", 10)}% off your first order. Type it in the <b>Discount code</b> box in your <a href="../cart.html">cart</a>. It works on regular-price items, not on Clearance or sale items, which are already at our lowest prices.</p>"""),
    "contact": ("Contact us", f"""
<p>Send us a message and we'll reply within 1 business day. For sizing questions, include the product name and your usual US size.</p>
{CONTACT_FORM}
<p>Prefer email? Write to <a href="mailto:{SITE['support_email']}">{SITE['support_email']}</a>.</p>"""),
    "about": ("About ShopDress", f"""
<p>ShopDress is an online off-price store for the whole family: Women, Men, Kids, Shoes and Active. We hand-pick trending styles each season, ship them from a US warehouse and keep prices low.</p>
<p>ShopDress is run by {e(SITE['operator'])}.</p>"""),
    "privacy": ("Privacy policy", """
<p>We only collect what we need to fill your order: your name, shipping address, email and the items you buy. Payments are handled by our payment provider. We never see or store your card number.</p>
<p>We don't sell your information. We share your shipping details only with the warehouse and carrier that deliver your order.</p>
<p><b>Newsletter:</b> if you sign up, we keep your email with our email provider (Brevo) to send you deals and new arrivals. Every email has a one-click unsubscribe link.</p>
<p><b>Contact form:</b> we use your name, email and message only to answer you. They are sent through our email provider (Brevo).</p>
<p>To see or delete your data, <a href="contact.html">contact us</a>.</p>"""),
    "terms": ("Terms of sale", """
<p>Prices are in US dollars. Product colors may look slightly different on different screens. We may cancel and fully refund an order if an item goes out of stock. Returns follow our <a href="returns.html">returns policy</a>.</p>"""),
}


def write(rel, text):
    path = os.path.join(OUT, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


# Cloudflare Pages answers /page.html with a redirect to /page. Links to *.html made Search
# Console list every product and help page as "Page with redirect", so after the build every
# internal link, og:url and JSON-LD address in public/ is rewritten to the clean form.
_LINK_ATTR = re.compile(r'((?:href|content)=")([^"]*)(")|("(?:url|@id|item|mainEntityOfPage)":\s*")([^"]*)(")')


def _clean_link(url):
    if url.startswith(("http://", "https://")) and not url.startswith(SITE["domain"]):
        return url
    m = re.match(r"^((?:https://[^/]+)?/?(?:[\w.-]+/)*)([\w-]+)\.html([#?].*)?$", url)
    if not m:
        return url
    prefix, name, tail = m.group(1), m.group(2), m.group(3) or ""
    if name == "index":
        return (prefix or "./") + tail
    return prefix + name + tail


def clean_internal_links():
    for folder, _, files in os.walk(OUT):
        for fn in files:
            if not fn.endswith(".html") or fn.startswith("google"):
                continue
            path = os.path.join(folder, fn)
            with open(path, encoding="utf-8") as f:
                text = f.read()
            new = _LINK_ATTR.sub(lambda m: (m.group(1) + _clean_link(m.group(2)) + m.group(3)) if m.group(1)
                                 else (m.group(4) + _clean_link(m.group(5)) + m.group(6)), text)
            if new != text:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(new)


def build(today):
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    shutil.copytree(os.path.join(ROOT, "assets"), os.path.join(OUT, "assets"))
    shutil.copytree(os.path.join(ROOT, "embed"), os.path.join(OUT, "embed"))
    # static/ = files served as-is at the site root (e.g. Google Search Console verification)
    shutil.copytree(os.path.join(ROOT, "static"), OUT, dirs_exist_ok=True)
    if HIDDEN:  # 302 = temporary: the product may be back in US stock later
        with open(os.path.join(OUT, "_redirects"), "a", encoding="utf-8") as f:
            f.write("\n# No US warehouse stock right now (added by scripts/build.py)\n"
                    + "".join(f"/p/{p['id']}{x} /{p['dept']}/ 302\n" for p in HIDDEN for x in (".html", "")))
        print(f"US warehouse only: {len(HIDDEN)} products hidden (no US stock)")
    # Shop Chambelli picks feed saved hourly by scripts/chambelli_snapshot.py, served as /data/chambelli/*.json
    if os.path.isdir(os.path.join(ROOT, "data", "chambelli")):
        shutil.copytree(os.path.join(ROOT, "data", "chambelli"), os.path.join(OUT, "data", "chambelli"), dirs_exist_ok=True)
    posts = atlas_files()
    scheduled, live, clearance = pick_packets(today)
    live_items = sorted([p for p in PRODUCTS if p["packet"] in (live["id"], "core")], key=lambda p: -p["cj_lists"])
    picks = pick_clearance(live_items)
    PICKS.clear()
    PICKS.update(p["id"] for p in picks)
    PROMO.clear()
    if promo_live(today):  # holiday sale: listed live styles that aren't Clearance picks
        live_ids = {p["id"] for p in live_items}
        PROMO.update(i for i in PROMO_CFG["ids"] if i in live_ids and i not in PICKS)
    promo_items = [p for p in live_items if p["id"] in PROMO]
    clr_items = picks + [p for p in PRODUCTS if clearance and p["packet"] == clearance["id"] and p["id"] not in PICKS]
    # shop by price: every live style selling below each band (Clearance price counts). Empty bands stay hidden.
    sell = lambda p: now_price(p)
    band_items = {n: [p for p in live_items if sell(p) < n] for n in CFG.get("price_bands", [])}
    BANDS[:] = [n for n, items in band_items.items() if items]

    global SEASON_HERO
    SEASON_HERO = (live.get("hero") or {}).get("image", "")
    # home: every product and photo appears only once on the page, and each row mixes departments
    # (no run of look-alike slippers). Order: Trending, Deals, Clearance, then department tiles.
    seen_ids, seen_imgs = set(), set()
    HOME_PARTY = CFG.get("home_party_count", 10)
    HOME_HIDE = set(CFG.get("home_hide", []))  # products kept off the home page (their own pages stay live)

    def mixed(pool, n):
        """Up to n items from pool not shown yet on the home page, taking turns between departments."""
        queues = {}
        for p in pool:
            if p["id"] in HOME_HIDE:
                continue
            if p["id"] not in seen_ids and p["image"] not in seen_imgs:
                queues.setdefault(p["dept"], []).append(p)
        out, kinds = [], set()  # kind = last word of the name (Slippers, Beanie, Shorts): one of each per row when possible
        kind = lambda p: p["name"].split()[-1].lower().rstrip("s")
        while len(out) < n and any(queues.values()):
            for q in list(queues.values()):
                while q and (q[0]["image"] in seen_imgs or q[0]["id"] in seen_ids):
                    q.pop(0)
                if q and len(out) < n:
                    p = next((x for x in q if kind(x) not in kinds and x["image"] not in seen_imgs and x["id"] not in seen_ids), q[0])
                    q.remove(p)
                    kinds.add(kind(p))
                    out.append(p)
                    seen_ids.add(p["id"])
                    seen_imgs.add(p["image"])
        return out
    # "Winter Party Dresses" row under the hero: women's styles in the Party Dresses section (data/config.json -> women -> sections)
    women = next((d for d in DEPTS if d["id"] == "women" and d.get("sections")), None)
    party_all = [p for p in live_items if women and p["dept"] == "women" and section_of(women, p) == "party-dresses"]
    # hand-picked winter styles lead the row (data/config.json -> home_party_ids), then the rest of the section
    by_id = {p["id"]: p for p in live_items}
    party_picks = [by_id[i] for i in CFG.get("home_party_ids", []) if i in by_id]
    party = [p for p in party_picks if p["id"] not in HOME_HIDE][:HOME_PARTY]
    seen_ids.update(p["id"] for p in party)
    seen_imgs.update(p["image"] for p in party)
    party += mixed([p for p in party_all if p not in party_picks], max(0, HOME_PARTY - len(party)))
    xmas = mixed(promo_items, HOME_CAROUSEL)
    trend = mixed([p for p in live_items if p["id"] not in PICKS], HOME_CAROUSEL)
    deals = mixed(band_items[BANDS[0]], HOME_CAROUSEL) if BANDS else []
    clr_home = mixed(clr_items, HOME_CAROUSEL)

    def tile_img(dept):
        words = CFG.get("home_tile_words", {}).get(dept, [])
        p = next((p for w in words for p in live_items if p["dept"] == dept and w in p["name"].lower()
                  and p["id"] not in HOME_HIDE), None) \
            or next((p for p in live_items if p["dept"] == dept and p["image"] not in seen_imgs and p["id"] not in HOME_HIDE), None) \
            or next((p for p in live_items if p["dept"] == dept), None)
        if p:
            seen_imgs.add(p["image"])
        return p["image"] if p else ""
    tiles = "".join(f'<a class="tile" href="{d["id"]}/">{img(tile_img(d["id"]), 500, f'alt="{e(d["name"])}" loading="lazy" width="250" height="333"')}<span>{e(d["name"])}</span></a>' for d in DEPTS)
    h1 = live.get("h1") or live["headline"]
    answer = live.get("answer") or "Brand-new styles at off-price prices for the whole family."
    # AEO: the H1 question and its answer as FAQ structured data (matches the visible hero text)
    faq = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [{
        "@type": "Question", "name": live.get("question") or f"Where can I buy {h1}?",
        "acceptedAnswer": {"@type": "Answer", "text": answer}}]}
    # hero photo: a real model photo per season (data/config.json -> seasons -> hero); Unsplash resizes it for each screen
    hero = live.get("hero") or {}
    hero_img = ""
    if hero.get("image"):
        hs = lambda w: f'{hero["image"]}?auto=format&amp;fit=crop&amp;w={w}&amp;q=82'
        hero_img = (f'<img class="hero-img" src="{hs(900)}" srcset="{hs(480)} 480w, {hs(900)} 900w, {hs(1400)} 1400w, {hs(2000)} 2000w" '
                    f'sizes="100vw" alt="{e(hero.get("alt", ""))}" fetchpriority="high" decoding="async" width="900" height="1200">')
    # Organization + WebSite structured data: brand name, logo and contact for Google's knowledge panel
    org = {"@context": "https://schema.org", "@graph": [
        {"@type": "Organization", "@id": SITE["domain"] + "/#org", "name": SITE["name"], "url": SITE["domain"] + "/",
         "logo": SITE["domain"] + "/assets/icon-512.png", "email": SITE["support_email"],
         "contactPoint": {"@type": "ContactPoint", "contactType": "customer service", "email": SITE["support_email"], "areaServed": "US"}},
        {"@type": "WebSite", "name": SITE["name"], "url": SITE["domain"] + "/", "publisher": {"@id": SITE["domain"] + "/#org"}}]}
    body = f"""<section class="hero{' has-img' if hero_img else ''}">{hero_img}<div class="wrap hero-txt">
<p class="kicker">New {e(live['name'])} collection</p>
<h1>{e(live.get("display") or live['name'] + " style. Off\u2011price.")}</h1><p class="hero-seo"><b>{e(h1)}.</b> {e(answer if live.get("answer") else live['sub'] + " " + answer)}</p>
<a class="btn" href="women/">Shop Women</a> <a class="btn ghost" href="men/">Shop Men</a> <a class="btn ghost btn-dino" href="kids/"><svg viewBox="0 0 32 24" width="30" height="22" aria-hidden="true"><path fill="#e63946" d="M9.6 11.4l1.4-2.6 1.2 2.2zM13 10.2l1.6-2.5 1 2.4zM16.4 10.1l1.6-2.2.7 2.6z"/><path fill="currentColor" d="M1 17.5C5 16.5 6 11 13 10c4-.5 6 .5 7 1.5L22.5 5c.5-2 2-3 4-3h2c1.5 0 2.3 1 2.3 2s-.8 2-2.3 2h-2L24 14c-.4 2-1.5 3.3-3 3.8V22h-2.4v-3.8h-7V22H9.2v-4.4c-2.7-.2-5.2.2-8 1-.8.2-1-.8-.2-1.1z"/><circle cx="28.4" cy="3.6" r=".7" fill="#14213d"/></svg>Shop Kids</a></div></section>
{f'<section class="wrap band-sec sec-xmas" id="{e(PROMO_CFG["slug"])}"><h2>{e(PROMO_CFG.get("emoji", ""))} {e(PROMO_CFG["name"])}: {len(promo_items)} gift picks</h2><p class="hint">Cozy gifts at lower prices until {sale_end_label()}. Sale prices are already shown, no code needed. {f'<span data-late-from="{(dt.date.fromisoformat(PROMO_CFG["ship_by"]) + dt.timedelta(days=1)).isoformat()}">Order by <b>{nice_date(PROMO_CFG["ship_by"], True)}</b> for the best chance of delivery before Christmas. </span>' if PROMO_CFG.get("ship_by") else ''}<a href="help/shipping.html">Shipping help</a></p>{carousel(xmas, "", "Christmas sale picks")}<p><a href="{e(PROMO_CFG["slug"])}/">See all {len(promo_items)} sale picks →</a></p></section>' if xmas else ''}
{f'<section class="wrap band-sec sec-party"><h2>{e(live["name"])} Party Dresses</h2><p class="hint">Sequin, satin and velvet dresses for holiday parties and nights out. <a href="help/size-guide.html">Size guide</a></p>{grid(party, "")}<p><a href="women/#party-dresses">See all {len(party_all)} party dresses →</a></p></section>' if party else ''}
<section class="wrap"><h2>Shop by department</h2><div class="car" data-car><button class="ar l" type="button" aria-label="Previous departments" hidden>‹</button><div class="tiles">{tiles}</div><button class="ar r" type="button" aria-label="Next departments">›</button></div></section>
{('<section class="wrap"><h2>Shop by price</h2><div class="bands">' + "".join(f'<a class="band" href="under-{n}/"><small>Under</small><b>${n}</b><span>{len(band_items[n])} styles</span></a>' for n in BANDS) + '</div></section>') if BANDS else ''}
<section class="wrap band-sec sec-trend"><h2>Trending now</h2>{carousel(trend, '', 'trending styles')}</section>
{f'<section class="wrap band-sec sec-deals"><h2>Deals under ${BANDS[0]}</h2>{carousel(deals, "", f"deals under ${BANDS[0]}")}<p><a href="under-{BANDS[0]}/">See all {len(band_items[BANDS[0]])} styles under ${BANDS[0]} →</a></p></section>' if BANDS else ''}
{f'<section class="wrap band-sec sec-clr"><h2>{"Clearance: last chance on " + e(clearance["name"]) if clearance else "Clearance: trending styles for less"}</h2>{carousel(clr_home, "", "clearance styles", True)}<p><a href="clearance/">See all clearance →</a></p></section>' if clr_items else ''}
<p class="wrap dl-link">Looking for something dressier? <a href="classic-style/">See our partner's Classic Dresses, Bags &amp; Pearls →</a></p>
<section class="wrap nl-hero">{signup("home", nl_offer() + " ✉️", 'Join the ShopDress list for new season collections, clearance drops and members-only deals. One email a week at most. <a href="help/privacy.html">Privacy</a>')}</section>
<section class="wrap why"><div><b>🚚 US warehouse</b><p>Ships fast from inside the US. <a href="help/shipping.html">Shipping help</a></p></div>
<div><b>🛡️ Damaged or wrong? Free fix</b><p>Send a photo and we replace or refund it. <a href="help/returns.html">How it works</a></p></div>
<div><b>🔄 New every season</b><p>Fresh styles four times a year. <a href="help/faq.html">FAQ</a></p></div></section>
<script type="application/ld+json">{json.dumps(faq)}</script>
<script type="application/ld+json">{json.dumps(org)}</script>"""
    write("index.html", page(f"{live.get('title') or h1} | ShopDress", body, answer))

    # departments
    for d in DEPTS:
        items = [p for p in live_items if p["dept"] == d["id"] or d["id"] in p.get("also", ())]
        note = "" if items else '<p class="hint">New styles for this department are on their way. Check back soon or see <a href="../clearance/">Clearance</a>.</p>'
        b = f'<div class="wrap">{navbar("../", [(d["name"], None)], ("Home", "index.html"))}<h1>{e(d["name"])} · {e(live["name"])}</h1><p class="hint">{len(items)} styles · <a href="../help/size-guide.html">Size guide</a> · <a href="../help/shipping.html">Shipping</a></p>{shop_more(d["id"])}{tab_bar(d, items)}{tools(len(items))}{note}{grid(items, "../")}</div>'
        b = f'<div class="wrap"><h1>{e(d["name"])} · {e(live["name"])}</h1><p class="hint">{len(items)} styles · <a href="../help/size-guide.html">Size guide</a> · <a href="../help/shipping.html">Shipping</a></p>{shop_more(d["id"])}{tab_bar(d, items)}{note}{sectioned_grid(d, items, "../") if d.get("sections") and items else grid(items, "../")}</div>'
        low = min((price_of(p) for p in items), default=0)
        dt_ = dept_title(d, live["name"])
        ddesc = (f"Shop {len(items)} brand-new {dt_.replace(' on Sale', '').lower()}"
                 + (f" from ${low:.2f}" if items else "") + f" at ShopDress. Off-price deals and {FREE_SHIP[0].lower() + FREE_SHIP[1:]}.")
        b = b.replace("<h1>", '<script type="application/ld+json">' + json.dumps(crumbs_ld([("Home", ""), (d["name"], d["id"] + "/")])) + "</script><h1>", 1)
        write(f"{d['id']}/index.html", page(f"{dt_} | ShopDress", b, ddesc, f"{d['id']}/", 1, image=items[0]["image"] if items else ""))
    duffield_page()
    # Clearance tabs (data/config.json -> clearance -> tabs): each style goes in its department's tab
    clr_tab = lambda p: [CLR.get("tab_of", {}).get(p["dept"], p["dept"])]
    clr_bar = tab_bar({"name": "Clearance", "tabs": CLR.get("tabs", []), "tab_hint": "Pick a tab to see clearance styles for women, men, kids, shoes, accessories or active."}, clr_items, clr_tab)
    cb = f'<div class="wrap">{navbar("../", [("Clearance", None)], ("Home", "index.html"))}<h1>Clearance</h1><p class="hint">Trending, designer-look styles at our lowest prices{", plus last season&#39;s " + e(clearance["name"]) + " styles at 25% off" if clearance else ""}. {len(clr_items)} styles · <a href="../help/size-guide.html">Size guide</a> · <a href="../help/faq.html">How Clearance works</a></p>' + clr_bar + tools(len(clr_items)) + (grid(clr_items, "../", True, clr_tab) if clr_items else '<p class="hint">No clearance right now. When a new season starts, last season\'s styles land here at 25% off for 4 weeks. <a href="../help/faq.html">How seasons work</a></p>') + "</div>"
    write("clearance/index.html", page("Clearance Sale: Family Clothing Deals | ShopDress", cb, f"Shop {len(clr_items)} trending, designer-look clothing styles at ShopDress's lowest prices. Clearance deals for women, men and kids with {FREE_SHIP[0].lower() + FREE_SHIP[1:]}.", "clearance/", 1, image=clr_items[0]["image"] if clr_items else ""))

    # holiday sale page: /christmas-sale/ (only while the sale runs; data/config.json -> promo)
    if PROMO:
        slug, sname = PROMO_CFG["slug"], PROMO_CFG["name"]
        ship = (f' Order by <b>{nice_date(PROMO_CFG["ship_by"], True)}</b> for the best chance of delivery before Christmas.' if PROMO_CFG.get("ship_by") else "")
        sb_ = (f'<script type="application/ld+json">{json.dumps(crumbs_ld([("Home", ""), (sname, slug + "/")]))}</script>'
               f'<div class="wrap">{navbar("../", [(sname, None)], ("Home", "index.html"))}<h1>{e(PROMO_CFG.get("emoji", ""))} {e(sname)}: Gift Picks for the Whole Family</h1>'
               f'<p class="hint">{len(promo_items)} cozy gift styles marked down until {sale_end_label()}. Sale prices are already shown, no code needed.'
               f'<span data-late-from="{(dt.date.fromisoformat(PROMO_CFG["ship_by"]) + dt.timedelta(days=1)).isoformat() if PROMO_CFG.get("ship_by") else ""}">{ship}</span> '
               f'<a href="../help/shipping.html">Shipping help</a> · <a href="../help/size-guide.html">Size guide</a></p>{tools(len(promo_items))}{grid(promo_items, "../")}</div>')
        low = min(now_price(p) for p in promo_items)
        write(f"{slug}/index.html", page(f"{sname}: Gift Picks from ${low:.2f} | ShopDress", sb_,
              f"Shop the ShopDress {sname}: {len(promo_items)} cozy gift styles for women, men and kids from ${low:.2f}, until {sale_end_label()}. {FREE_SHIP}.",
              f"{slug}/", 1, image=promo_items[0]["image"]))

    # shop-by-price pages: /under-10/ etc. Bands come from data/config.json -> price_bands
    for n in BANDS:
        items = band_items[n]
        others = " · ".join(f'<a href="../under-{m}/">Under ${m}</a>' for m in BANDS if m != n)
        b = (f'<script type="application/ld+json">{json.dumps(crumbs_ld([("Home", ""), (f"Under ${n}", f"under-{n}/")]))}</script>'
             f'<div class="wrap">{navbar("../", [(f"Under ${n}", None)], ("Home", "index.html"))}<h1>Clothing Under ${n}</h1>'
             f'<p class="hint">{len(items)} brand-new styles for women, men and kids, all under ${n}, Clearance included. Also shop: {others} · '
             f'<a href="../help/size-guide.html">Size guide</a> · <a href="../help/shipping.html">Shipping</a></p>{tools(len(items))}{grid(items, "../")}</div>')
        bdesc = (f"Shop {len(items)} brand-new clothing styles under ${n} for women, men and kids at ShopDress, from ${min(sell(p) for p in items):.2f}. "
                 f"{FREE_SHIP}.")
        write(f"under-{n}/index.html", page(f"Clothing Under ${n}: Off-Price Deals | ShopDress", b, bdesc, f"under-{n}/", 1, image=items[0]["image"]))

    # products
    def related(p):  # 4 more styles, same tab first (e.g. other women's accessories), then same department
        same = [r for r in live_items if r["dept"] == p["dept"] and r["id"] != p["id"]]
        mine = set(p.get("for", ()))
        return ([r for r in same if mine & set(r.get("for", ()))] + [r for r in same if not mine & set(r.get("for", ()))])[:4]
    for p in live_items:
        write(f"p/{p['id']}.html", product_page(p, related=related(p)))
    for p in clr_items:
        if p["id"] in PICKS:
            continue  # already written above with its clearance price
        write(f"p/{p['id']}.html", product_page(p, True, related(p)))

    # cart + help
    # Cart: items on the left, a sticky order summary on the right (on top on phones), the main
    # Checkout button with the total, PayPal under it. Drawn by renderCart() in assets/app.js.
    cart = f"""<div class="wrap">{navbar("", [("Cart", None)], ("shopping", "index.html")).replace("Back to shopping", "Continue shopping")}<h1>Your cart</h1>
<ol class="steps co-steps" aria-label="Checkout steps"><li class="on" aria-current="step"><b>1</b> Cart</li><li><b>2</b> Pay securely by card{" or PayPal" if PAYPAL else ""}</li><li><b>3</b> Tracking by email</li></ol>
<div class="cart-grid"><div class="cart-main"><div id="cart"></div></div>
<aside class="cart-side" aria-label="Order summary"><div class="sum-card" id="cart-summary" hidden>
<h2>Order summary</h2><dl class="sum-rows" id="sum-rows"></dl>
<div class="ship-meter" id="ship-meter"><div class="ship-bar"><span id="ship-fill"></span></div><p id="ship-msg"></p></div>
<div class="code-box"><label for="sd-code">Discount code <a class="help" href="help/faq.html#codes">How to get one</a></label><input id="sd-code" placeholder="WELCOME-XXXXXX" autocomplete="off" autocapitalize="characters"><span class="hint">It comes off on the payment page. Not valid on Clearance{" or sale" if PROMO else ""} items.</span></div>
<div class="co-bar"><button class="btn" id="checkout" type="button">Checkout securely</button></div>
<div id="co-msg" class="hint" role="status"></div>
<div class="paypal-box" id="paypal-box" hidden><p class="or"><span>or pay with</span></p><div id="paypal-buttons"></div><p class="hint" id="pp-msg" role="status"></p></div>
<ul class="trust"><li>Secure payment on Stripe{" or PayPal" if PAYPAL else ""}. We never see your card number.</li><li>{FREE_SHIP}.</li><li>Damaged or wrong item? Free replacement or refund. <a href="help/returns.html">How it works</a> · <a href="help/contact.html">Contact us</a></li></ul>
</div></aside></div></div>
<script>window.SD_CHECKOUT={json.dumps(CFG['checkout']['endpoint'])};window.SD_EMAIL={json.dumps(SITE['support_email'])};window.SD_FREE={PR['free_shipping_over']};window.SD_SHIP={json.dumps(CFG['checkout'].get('shipping_flat', 0))};window.SD_TAX={json.dumps(bool(CFG['checkout'].get('stripe_tax')))};</script>"""
    write("cart.html", page("Your cart | ShopDress", cart, "", "cart.html", noindex=True))
    for slug, (title, content) in HELP.items():
        write(f"help/{slug}.html", page(f"{title} | ShopDress", f'<div class="wrap help">{navbar("../", [("Help", "help/faq.html"), (title, None)] if slug != "faq" else [(title, None)])}<h1>{e(title)}</h1>{content}<p class="hint"><a href="faq.html">More answers in the FAQ</a> · <a href="contact.html">Contact us</a></p></div>', HELP_DESC.get(slug) or f"{title} for ShopDress, the US off-price clothing store for women, men and kids. {FREE_SHIP}.", f"help/{slug}.html", 1))

    # search: /search/ page + data/search.json (every live style), searched in the browser by assets/app.js
    def cdn(url):
        from urllib.parse import quote
        return f"https://wsrv.nl/?url={quote(url, safe='')}&w=300&output=webp&q=70" if CFG.get("image_cdn", True) else url
    dn = {d["id"]: d["name"] for d in DEPTS}
    idx, seen = [], set()
    for clr, group in ((False, live_items), (True, clr_items)):
        for p in group:
            if p["id"] in seen:
                continue
            seen.add(p["id"])
            c = clr or p["id"] in PICKS
            now = now_price(p, c)
            idx.append({"i": p["id"], "n": p["name"], "d": dn[p["dept"]], "k": " ".join(p.get("for", ())) + (" sale christmas gift" if on_promo(p, c) else ""),
                        "p": now, "w": was_price(p) if now < was_price(p) else 0, "f": has_range(p), "m": cdn(p["image"])})
    write("data/search.json", json.dumps(idx, separators=(",", ":")))
    sb = f"""<div class="wrap">{navbar("../", [("Search", None)], ("Home", "index.html"))}<h1>Search</h1>
<form class="bigsearch" role="search" data-search><label for="sq">What are you looking for?</label>
<div class="nl-row"><input id="sq" name="q" type="search" placeholder="e.g. lace dress, men's hoodie, kids boots" autocomplete="off" aria-describedby="sq-help"><button class="btn" type="submit">Search</button></div>
<span class="hint" id="sq-help">Type a style, color or department. Try: sweater, red, boots, scarf, Clearance.</span></form>
<p class="hint" data-search-count role="status"></p>
<div class="grid" data-search-results></div>
<div class="hint" data-search-empty hidden>No styles match that yet. Try a shorter word, or browse: {" · ".join(f'<a href="../{d["id"]}/">{e(d["name"])}</a>' for d in DEPTS)} · <a href="../clearance/">Clearance</a>. Still stuck? <a href="../help/contact.html">Ask us</a>.</div></div>"""
    write("search/index.html", page("Search | ShopDress", sb, "Search every ShopDress style for women, men and kids.", "search/", 1, noindex=True))

    # checkout price list: functions/api/checkout.js charges these, never the browser's numbers
    def sold_at(p, clr):
        return now_price(p, clr)
    co = CFG["checkout"]
    prices = {"updated": today.isoformat(),
              "checkout": {"free_shipping_over": PR["free_shipping_over"], "shipping_flat": co.get("shipping_flat", 0),
                           "stripe_tax": bool(co.get("stripe_tax")),
                           "welcome_percent": CFG.get("newsletter", {}).get("welcome_percent", 0),
                           "sale_ends": PROMO_CFG["ends"] if PROMO else ""},
              "items": {}}
    for clr, group in ((False, live_items), (True, clr_items)):
        for p in group:
            prices["items"][p["id"]] = {"name": p["name"], "price": sold_at(p, clr), "image": p["image"],
                                        "cj_id": p.get("cj_id", ""), "from": has_range(p), "clearance": clr or p["id"] in PICKS}
            sale = on_promo(p, clr)
            if sale:  # holiday sale: lib/pricing.js charges "regular" again from checkout.sale_ends, rebuilt or not
                prices["items"][p["id"]].update(sale=True, regular=price_of(p))
            vopts = variant_options(p, clr or p["id"] in PICKS)
            if vopts:  # exact CJ variant prices: lib/pricing.js charges these when the cart has a vid
                prices["items"][p["id"]]["variants"] = {o["vid"]: dict({"price": o["price"], "color": o["color"], "size": o["size"], "image": o["image"]},
                                                                      **({"regular": o["regular"]} if sale else {})) for o in vopts}
    write("data/prices.json", json.dumps(prices, indent=1))

    # order confirmation (Stripe sends buyers here after they pay)
    done = f"""<div class="wrap help" id="order-done"><h1>Thank you! Your order is in 🎉</h1>
<p>We've emailed your receipt. Your order ships from our US warehouse, usually in 1–3 business days, and you'll get a tracking number by email when it does.</p>
<ul><li>Delivery usually takes 5–10 business days. <a href="../help/shipping.html">Shipping help</a></li>
<li>Need to change your size or address? <a href="../help/contact.html">Contact us</a> right away and include the email you used at checkout.</li>
<li>Item damaged or wrong? <a href="../help/returns.html">Free replacement or refund</a></li></ul>
<p><a class="btn" href="../index.html">Keep shopping</a></p></div>"""
    write("order/success.html", page("Order confirmed | ShopDress", done, "", "order/success.html", 1, noindex=True))

    # embed feed (used by embed/carousel.js on blogs and other sites)
    feed = {"season": live["name"], "headline": live["headline"], "updated": today.isoformat(),
            "shop_url": SITE["domain"] + "/",
            "items": [{"id": p["id"], "name": p["name"], "dept": p["dept"], "price": now_price(p), "from": has_range(p), "image": p["image"],
                       "url": f"{SITE['domain']}/p/{p['id']}.html"} for p in live_items[:30]]}
    write("embed/feed.json", json.dumps(feed, indent=1))

    # seo
    # blog index (only once ATLAS has published a post)
    if posts and not os.path.exists(os.path.join(ROOT, "blog", "index.html")):
        write("blog/index.html", page("Style Blog: Outfit Ideas, Sizing Tips & Deals | ShopDress", blog_index(posts), BLOG_DESC, "blog/", 1,
              image=post_meta(posts[0][0])["image"]))
    urls = ["", "clearance/", "classic-style/"] + ([PROMO_CFG["slug"] + "/"] if PROMO else []) + [d["id"] + "/" for d in DEPTS] + [f"under-{n}/" for n in BANDS] + list(dict.fromkeys(f"p/{p['id']}.html" for p in live_items + clr_items)) + [f"help/{s}.html" for s in HELP]
    # clean_url first, so a post listed by both the build and ATLAS appears once
    urls = list(dict.fromkeys(clean_url(u) for u in urls + (["blog/"] if posts else []) + [u for u, _ in posts] + atlas_sitemap_urls()))
    # sitemap: lastmod = build date, so Google and Bing re-crawl after each season change; blog pages use the post's own date
    mods = {clean_url(u): post_meta(u)["modified"] for u, _ in posts}
    mods["blog/"] = max(mods.values(), default="")
    write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + "".join(f"<url><loc>{SITE['domain']}/{u}</loc><lastmod>{mods.get(u) or today.isoformat()}</lastmod></url>" for u in urls) + "</urlset>")
    # robots: search engines and AI assistants may crawl the shop; cart and order pages stay out
    write("robots.txt", "# ShopDress robots.txt. Help: https://developers.google.com/search/docs/crawling-indexing/robots/intro\n"
                        "User-agent: *\nAllow: /\nDisallow: /cart.html\nDisallow: /cart\nDisallow: /order/\n\n"
                        f"# Store summary for AI assistants: {SITE['domain']}/llms.txt (format: https://llmstxt.org)\n"
                        f"Sitemap: {SITE['domain']}/sitemap.xml\n")
    # llms.txt: plain-language store summary for AI assistants (AEO). Format: https://llmstxt.org
    def line(p, clr=False):
        price = now_price(p, clr)
        return f"- [{p['name']}]({SITE['domain']}/p/{p['id']}): {'from ' if has_range(p) else ''}${price:.2f}" + (" (clearance)" if clr else "")
    llms = [f"# {SITE['name']}", "", f"> {answer}", "",
            f"ShopDress ({SITE['domain']}) is a US online off-price clothing store for women, men and kids. "
            f"Current collection: {live['name']}. Orders ship from a US warehouse and usually arrive in 5–10 business days. "
            f"{FREE_SHIP}. Damaged or wrong items are replaced or refunded free; other sales are final. "
            f"Contact: {SITE['support_email']}.", "",
            "## Shop", f"- [Home]({SITE['domain']}/): new {live['name'].lower()} collection",
            *[f"- [{d['name']}]({SITE['domain']}/{d['id']}/)" for d in DEPTS],
            f"- [Clearance]({SITE['domain']}/clearance/): trending styles at our lowest prices",
            *[f"- [Under ${n}]({SITE['domain']}/under-{n}/): {len(band_items[n])} styles under ${n}" for n in BANDS], "",
            "## Trending now", *[line(p) for p in trend], "",
            "## On clearance", *[line(p, True) for p in clr_items[:12]], "",
*(["## Style blog", *[f"- [{t}]({SITE['domain']}/{u})" for u, t in posts[:20]], ""] if posts else []),
            "## Help", *[f"- [{t}]({SITE['domain']}/help/{slug})" for slug, (t, _) in HELP.items()], "",
            "## Optional", f"- [Sitemap]({SITE['domain']}/sitemap.xml): every page on the site"]
    write("llms.txt", "\n".join(llms) + "\n")
    write("_headers", "/embed/*\n  Access-Control-Allow-Origin: *\n  Cache-Control: public, max-age=3600\n"
                      "/data/*\n  Cache-Control: no-cache\n")
    write("CNAME", "shopdress.us\n")
    # web app manifest: name, colors and home-screen icons for phones. Help: https://developer.mozilla.org/docs/Web/Manifest
    write("site.webmanifest", json.dumps({"name": SITE["name"], "short_name": SITE["name"], "start_url": "/", "display": "standalone",
                                           "background_color": "#ffffff", "theme_color": "#14213d",
                                           "icons": [{"src": "/assets/icon-192.png", "sizes": "192x192", "type": "image/png"},
                                                     {"src": "/assets/icon-512.png", "sizes": "512x512", "type": "image/png"}]}, indent=1))
    clean_internal_links()
    print(f"Built for {today}: scheduled={scheduled['id']} live={live['id']} clearance={clearance['id'] if clearance else None} "
          f"products={len(live_items)} clearance_items={len(clr_items)}")


if __name__ == "__main__":
    today = dt.date.today()
    if "--today" in sys.argv:
        today = dt.date.fromisoformat(sys.argv[sys.argv.index("--today") + 1])
    build(today)
