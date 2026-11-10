# ShopDress · [shopdress.us](https://shopdress.us)

US off-price family clothing store (**Women | Men | Kids | Shoes | Active**), dropshipped from CJ's US warehouse.
Run by **Chambelli**, the operations agent on [agent.getservices.ai](https://agent.getservices.ai) that also runs the affiliate engine and the Amazon store.

## How it works
| Piece | File | What it does |
|---|---|---|
| Products | [`data/products.json`](data/products.json) | Every product: department, season packet, CJ cost, weight class, CJ link, real CJ photo |
| Settings | [`data/config.json`](data/config.json) | Pricing formula, delivery estimates, season dates, departments, checkout URL |
| Builder | [`scripts/build.py`](scripts/build.py) | Turns the data into the static site in `public/` |
| Carousel | [`embed/carousel.js`](embed/carousel.js) | One-line product slider for blogs and websites ([demo](embed/demo.html)) |

### Pricing
`price = (CJ cost + US delivery + 6.25% tax) × 1.40`, rounded up to the next `.99`.
- Delivery comes from the weight class (light $4.50 · medium $5.95 · heavy $7.95, or $0 when CJ ships free). Chambelli swaps these for real CJ freight quotes once the CJ API key is set.
- Items whose CJ variants cost different amounts show **"From $X"**. The checkout API must re-price the exact variant.
- All numbers can be changed in `data/config.json`.

### Season packets
Four packets rotate on their own schedule:

| Packet | Goes live |
|---|---|
| ❄️ Winter | Nov 15 |
| 🌸 Spring | Feb 15 |
| ☀️ Summer | May 15 |
| 🍂 Fall | Aug 15 |

- The outgoing packet moves to **Clearance** (25% off) for 4 weeks.
- If a packet has no products yet, the newest packet that has products stays live.
- Products with `"packet": "core"` stay live all year.
- Winter is ready now (57 products). Spring, Summer and Fall get filled before their dates.

## Build locally
```bash
python3 scripts/build.py                     # build for today
python3 scripts/build.py --today 2027-02-20  # preview a future date
python3 -m http.server -d public 8080        # open http://localhost:8080
```

## Deploy (Cloudflare Pages)
1. ✅ Done: Pages project **shopdress** ([shopdress.pages.dev](https://shopdress.pages.dev)) is connected to this repo, with `main` as the production branch.
2. Build command: `python3 scripts/build.py`. Output directory: `public`.
3. **Custom domains** → add `shopdress.us` and `www.shopdress.us`.
4. Pages project → **Settings → Builds → Deploy hooks**: create one. Add it to this repo as the secret `CF_PAGES_DEPLOY_HOOK` (Settings → Secrets → Actions), so [the daily rebuild](.github/workflows/daily-rebuild.yml) switches seasons automatically.

Help: [Cloudflare Pages Git integration](https://developers.cloudflare.com/pages/configuration/git-integration/) · [Custom domains](https://developers.cloudflare.com/pages/configuration/custom-domains/) · [Deploy hooks](https://developers.cloudflare.com/pages/configuration/deploy-hooks/)

## Add the carousel to a blog or site
```html
<div data-shopdress-carousel></div>
<script src="https://shopdress.us/embed/carousel.js" async></script>
```
Options: `data-dept="women|men|kids|shoes|active"`, `data-count="12"`, `data-title="..."`.
Every click is tagged `utm_source=<site>&utm_medium=carousel`, so traffic from each site shows up in analytics.

## Still to connect
- **Checkout:** set `checkout.endpoint` in `data/config.json` to Chambelli's Stripe checkout API. Until then, the cart collects orders by email.
- **CJ API key:** live stock, per-variant prices and real freight quotes.
