# ShopDress · [shopdress.us](https://shopdress.us)

US off-price family clothing store (**Women | Intimates | Men | Kids | Shoes | Active | Accessories**), dropshipped from CJ's US warehouse.
Run by **Chambelli**, the operations agent on [agent.getservices.ai](https://agent.getservices.ai) that also runs the affiliate engine and the Amazon store.

## How it works
| Piece | File | What it does |
|---|---|---|
| Products | [`data/products.json`](data/products.json) | Every product: department, season packet, CJ cost, weight class, CJ link, real CJ photo |
| Settings | [`data/config.json`](data/config.json) | Pricing formula, delivery estimates, season dates, departments, checkout URL |
| Builder | [`scripts/build.py`](scripts/build.py) | Turns the data into the static site in `public/` |
| Carousel | [`embed/carousel.js`](embed/carousel.js) | One-line product slider for blogs and websites ([demo](embed/demo.html)) |

### Pricing
`price = (CJ cost + US delivery + 6.25% tax) × 1.20` (20% profit), rounded up to the next `.99`.
- Delivery comes from the weight class (light $7 · medium $10 · heavy $11, or $0 when CJ ships free). Chambelli swaps these for real CJ freight quotes once the CJ API key is set.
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

- **Clearance** always shows 300 hand-picked trending, designer-look styles (listed in `data/config.json` → `clearance.ids`) priced at (CJ cost + delivery + tax) × **1.15** (15% profit). Change the count or hand-pick styles in `data/config.json` → `clearance`.
- The outgoing packet also moves to **Clearance** (25% off) for 4 weeks.
- If a packet has no products yet, the newest packet that has products stays live.
- Products with `"packet": "core"` stay live all year.
- Winter is ready now (57 products). Spring, Summer and Fall get filled before their dates.

## Shopping and navigation
- **Search:** the header search box (a Search button on phones) opens `/search/`, which searches every live style by name, department and tab. Data: `public/data/search.json`, made by the build.
- **Back links and breadcrumbs:** every inner page has a "← Back" link and a Home › Department › Tab trail. If the shopper came from another ShopDress page, Back returns to the exact spot; otherwise it goes to the department.
- **Sort:** department, Clearance and Under $N pages have Sort by: Most popular / Price low to high / high to low. It works together with the tabs and "Show more".
- **Skip links:** "Skip to main content" (all pages) and "Skip to Add to cart" (product pages) appear when you press Tab. There is also a "↑ Top" button on long pages.
- **Cart:** checkout steps, "Continue shopping", and department links when the cart is empty.

## Color buttons
Product pages show a button for each real CJ color, with that color's real CJ photo. Tapping one swaps the big photo, and the pick goes to the cart, Stripe and the CJ order. Shoppers must pick a color before Add to cart. Products with no color list keep the "type the color you want" box. Shopper help: [FAQ › How do I pick a color?](https://shopdress.us/help/faq.html#colors)

Colors live in [`data/colors.json`](data/colors.json) (`{cj_id: [{name, image}]}`). To add or refresh them (no CJ API key needed):
1. `python3 scripts/merge_colors.py --ids` and copy the list it prints.
2. Open any product on [cjdropshipping.com](https://cjdropshipping.com) in Chrome, open the Console (F12), paste [`scripts/cj_colors.js`](scripts/cj_colors.js), then run `sdColors(<the list>)`. Chrome downloads `cj-colors.json`.
3. `python3 scripts/merge_colors.py cj-colors.json`, then commit `data/colors.json`.

Run it again whenever new CJ products are added.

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
4. Nothing to set up for season switches: [the daily rebuild](.github/workflows/daily-rebuild.yml) commits the date to `data/last_rebuild.txt` once a day, and Cloudflare Pages rebuilds on that commit. Run it now: Actions → **Daily product sync** → Run workflow.

Help: [Cloudflare Pages Git integration](https://developers.cloudflare.com/pages/configuration/git-integration/) · [Custom domains](https://developers.cloudflare.com/pages/configuration/custom-domains/) · [Deploy hooks](https://developers.cloudflare.com/pages/configuration/deploy-hooks/)

## Add the carousel to a blog or site
```html
<div data-shopdress-carousel></div>
<script src="https://shopdress.us/embed/carousel.js" async></script>
```
Options: `data-dept="women|intimates|men|kids|shoes|active|accessories"`, `data-count="12"`, `data-title="..."`.
Every click is tagged `utm_source=<site>&utm_medium=carousel`, so traffic from each site shows up in analytics.

## Newsletter (Brevo)

Signup forms sit on the home page and in the footer of every page. New subscribers are added to your Brevo list and get a welcome email with a **one-use `WELCOME-XXXXXX` code for 10% off** their first order (regular-price items only; Clearance is never discounted). The code is entered in the cart and switched off in Stripe after it's used.

| Piece | File |
|---|---|
| Signup API | `functions/api/subscribe.js` (Brevo contact + Stripe one-use code + welcome email) |
| Discount at checkout | `functions/api/checkout.js` (checks the code, takes 10% off non-clearance items) |
| Code switched off after use | `functions/api/stripe-webhook.js` |
| Discount % | `data/config.json` → `newsletter.welcome_percent` (0 = no welcome code) |

One-time setup:
1. Create a free account at [Brevo](https://www.brevo.com/) (300 emails/day free).
2. Brevo → Senders, domains & dedicated IPs → **Domains**: add `shopdress.us` and add the DNS records it shows in Cloudflare DNS, then add the sender `info@shopdress.us`. Help: [Authenticate your domain](https://help.brevo.com/hc/en-us/articles/12163873383186)
3. Brevo → Contacts → **Lists**: create a list called "ShopDress newsletter" and note its ID number.
4. Brevo → Contacts → Settings → **Contact attributes**: add a text attribute `SOURCE` (shows whether people signed up on the home page or footer).
5. Brevo → SMTP & API → **API keys**: create a key.
6. Cloudflare → Workers & Pages → shopdress → Settings → Variables and Secrets: add `BREVO_API_KEY` (Secret) and `BREVO_LIST_ID` (the list number) for Production and Preview, then redeploy.

Sending newsletters: Brevo → **Campaigns** → create an email to the "ShopDress newsletter" list. Brevo adds the unsubscribe link automatically. Help: [Create an email campaign](https://help.brevo.com/hc/en-us/articles/360019787120)

## Contact form

The [Contact page](https://shopdress.us/help/contact.html) has a help and return request form. The Returns page has a **Start a return request** button that opens it with the topic already picked (`contact.html?topic=wrong`).

| Piece | File |
|---|---|
| Form and topics | `CONTACT_FORM`, `CONTACT_TOPICS` in `scripts/build.py` (keep the topics the same as `TOPICS` in the API file) |
| Sending | `functions/api/contact.js`: emails the store, then sends the shopper a short confirmation |
| Checks and messages on the page | `assets/app.js` (search for `data-contact`) |

It uses the newsletter's `BREVO_API_KEY`, so there is nothing new to set up. Messages go to `info@shopdress.us`. To send them somewhere else, add `SUPPORT_EMAIL` in Cloudflare → Workers & Pages → shopdress → Settings → **Variables and Secrets** and redeploy. If Brevo can't send, the shopper is offered a ready-filled email instead.

Check that `info@shopdress.us` reaches your inbox: Cloudflare → shopdress.us → **Email → Email Routing**. Help: [Email Routing](https://developers.cloudflare.com/email-routing/) · [Brevo emails](https://developers.brevo.com/reference/sendtransacemail)

## ATLAS blog publishing (app.getservices.ai)

ShopDress is connected to ATLAS like any customer site (**Website connection → GitHub Pages / Cloudflare Pages**, repo `shaheenarifch-arch/shopdress`, branch `main`, blog folder **`blog`**). ATLAS commits:

| ATLAS writes | What the build does with it |
|---|---|
| `blog/<slug>.html` (each published post) | Served at `shopdress.us/blog/<slug>.html`, added to the sitemap and llms.txt, shown on `/blog/` as a photo card (title, `description`, `og:image`, `og:image:alt` and publish date come from the post's own `<head>`) with a "Style blog" footer link |
| `sitemap.xml` (repo root) | ATLAS adds each new post here. The build merges these URLs into the live sitemap. **Keep this file.** |
| `<key>.txt` (IndexNow key) | Copied to the site root so ATLAS can ping Bing about new posts |

Store pages are generated by `scripts/build.py`, so ATLAS can't edit them as files. Page-level fixes it finds show up in ATLAS as developer tasks instead. Help: [ATLAS](https://app.getservices.ai) · [IndexNow](https://www.indexnow.org/)

## SEO & AI files (built automatically)

| File | What it does |
|---|---|
| [`/robots.txt`](https://shopdress.us/robots.txt) | Lets search engines and AI assistants crawl the shop, keeps the cart and order pages out, and points to the sitemap and llms.txt |
| [`/sitemap.xml`](https://shopdress.us/sitemap.xml) | Every page once. Store pages carry today's build date, so Google and Bing re-crawl after each season change; blog pages carry the post's own update date |
| [`/llms.txt`](https://shopdress.us/llms.txt) | Plain-language store summary for AI assistants (ChatGPT, Claude, Perplexity): departments, trending and clearance products with prices, shipping and returns |

After the first deploy, submit the sitemap in [Google Search Console](https://search.google.com/search-console) and [Bing Webmaster Tools](https://www.bing.com/webmasters). Help: [robots.txt](https://developers.google.com/search/docs/crawling-indexing/robots/intro) · [sitemaps](https://developers.google.com/search/docs/crawling-indexing/sitemaps/overview) · [llms.txt](https://llmstxt.org)

## Payments (Stripe)
Card checkout runs on this site as Cloudflare Pages Functions (no server to manage):

| Piece | File | What it does |
|---|---|---|
| Checkout | [`functions/api/checkout.js`](functions/api/checkout.js) | Cart → Stripe Checkout page. Prices come from `public/data/prices.json` (written by the build), never from the browser |
| Webhook | [`functions/api/stripe-webhook.js`](functions/api/stripe-webhook.js) | Checks Stripe's signature, then sends each paid order (items, size, color, CJ id, address) to Chambelli |
| Thank-you page | `order/success.html` (built by `scripts/build.py`) | Where buyers land after paying; empties the cart |

**Settings** in `data/config.json` → `checkout`: `shipping_flat` (charged under the free-shipping amount; 0 = always free) and `stripe_tax` (true = Stripe works out sales tax; [turn on Stripe Tax](https://dashboard.stripe.com/tax) first).

**One-time setup** (test mode first, then repeat with live keys):
1. Copy the secret key from [Stripe → API keys](https://dashboard.stripe.com/test/apikeys).
2. In [Cloudflare](https://dash.cloudflare.com/) → Workers & Pages → **shopdress** → Settings → **Variables and Secrets**, add `STRIPE_SECRET_KEY` (type: Secret) for Production and Preview.
3. In [Stripe → Webhooks](https://dashboard.stripe.com/test/webhooks), add the endpoint `https://shopdress.us/api/stripe-webhook` with the event `checkout.session.completed`. Copy its signing secret (`whsec_…`) into Cloudflare as `STRIPE_WEBHOOK_SECRET`.
4. Optional: `CHAMBELLI_ORDER_URL` (and `CHAMBELLI_TOKEN`) so paid orders go straight to Chambelli. Without it, orders are still in [Stripe → Payments](https://dashboard.stripe.com/payments).
5. Redeploy, then pay with the test card `4242 4242 4242 4242` (any future date, any CVC). [Stripe test cards](https://docs.stripe.com/testing)

Help: [Pages Functions](https://developers.cloudflare.com/pages/functions/) · [Pages secrets](https://developers.cloudflare.com/pages/functions/bindings/#environment-variables) · [Stripe Checkout](https://docs.stripe.com/payments/checkout) · [Stripe webhooks](https://docs.stripe.com/webhooks)

## PayPal
Stripe can't take PayPal for US businesses, so the cart has its own **PayPal** button under "Checkout securely". It uses the same prices, welcome code and shipping as the card checkout (`lib/pricing.js`), and paid PayPal orders go to Chambelli in the same format as Stripe orders (with `"payment": "paypal"`).

| Piece | File | What it does |
|---|---|---|
| Shared pricing | [`lib/pricing.js`](lib/pricing.js) | Prices a cart from `prices.json` (exact CJ variant when the cart has one), welcome code, shipping. Used by Stripe and PayPal |
| Button setup | [`functions/api/paypal-config.js`](functions/api/paypal-config.js) | Gives the cart the public Client ID. No Client ID = no PayPal button |
| Create order | [`functions/api/paypal-order.js`](functions/api/paypal-order.js) | Cart → PayPal order (brand name ShopDress, buyer's saved address) |
| Take payment | [`functions/api/paypal-capture.js`](functions/api/paypal-capture.js) | Checks the address is in the US (otherwise no charge), takes the money, switches the welcome code off, sends the order to Chambelli |

**One-time setup** (sandbox first, then live):
1. [PayPal Developer → Apps & Credentials](https://developer.paypal.com/dashboard/applications/sandbox) → **Create App** (Merchant). Copy the **Client ID** and **Secret**.
2. Cloudflare → Workers & Pages → **shopdress** → Settings → **Variables and Secrets**: add `PAYPAL_CLIENT_ID`, `PAYPAL_SECRET` (type: Secret) and `PAYPAL_ENV` = `sandbox`. Redeploy.
3. Test with a [sandbox buyer account](https://developer.paypal.com/dashboard/accounts). When it works, switch to the **Live** tab in PayPal Developer, copy the live Client ID and Secret into Cloudflare and set `PAYPAL_ENV` = `live`.
4. In `data/config.json` → `checkout`, set `"paypal": true`. Until then the cart, trust lines and footer don't mention PayPal, so shoppers aren't promised a button that isn't there.

If a PayPal order can't reach Chambelli, the Cloudflare log says "PAYPAL ORDER NOT SENT TO CHAMBELLI" and the order is still in [PayPal → Activity](https://www.paypal.com/myaccount/activities/). Help: [PayPal Checkout](https://developer.paypal.com/docs/checkout/standard/integrate/) · [Orders API](https://developer.paypal.com/docs/api/orders/v2/)

## Stripe page branding
The Stripe payment page shows **ShopDress**, the ShopDress logo and a red Pay button, and card statements end in **SHOPDRESS**, set per checkout in `functions/api/checkout.js` (`branding_settings` + `statement_descriptor_suffix`). Stripe still shows the Stripe account's business name in its receipts and terms; only a separate ShopDress Stripe account changes those. If Stripe ever refuses the branding fields, checkout opens the plain Stripe page instead of failing. Help: [Checkout branding](https://docs.stripe.com/payments/checkout/customization/appearance)

## Colors and sizes (CJ variants)
Product pages show **real color swatches** (CJ's photo of each color), only the **sizes that exist** for the picked color, and the **exact price** of the pick. The cart and both checkouts carry CJ's variant id (`vid`), so Chambelli orders the exact item.

| Piece | File |
|---|---|
| Puller (CJ API) | [`scripts/cj_variants.py`](scripts/cj_variants.py) → `data/variants.json` |
| Nightly run + commit | [`.github/workflows/cj-variants.yml`](.github/workflows/cj-variants.yml) (400 products a night, each re-checked every 14 days) |
| Swatches, sizes, prices | `scripts/build.py` (`variant_options`, `variant_picker`) + `assets/app.js` (picker) |

Setup: copy your API key from CJ → My CJ → Authorization → API, add it to this repo as the secret **`CJ_API_KEY`** (Settings → Secrets and variables → Actions), then Actions → **CJ colors and sizes** → Run workflow with **all** ticked (about 16 minutes). Products without variant data yet keep the plain Size list and "As pictured" color, and their orders are flagged `needs_variant_check`. Help: [CJ product API](https://developers.cjdropshipping.com/en/api/api2/api/product.html)

## Discontinued products
When CJ says a product was "removed from shelves", the nightly **CJ colors and sizes** run takes it off ShopDress: out of `data/products.json`, `data/variants.json` and the lists in `data/config.json`. Its old link goes to its department page (`static/_redirects`), so shoppers and Google don't hit a dead page.
- Each product is re-checked every 14 days, so a discontinued one can stay up for as long as that. To check all now: Actions → [CJ colors and sizes](https://github.com/shaheenarifch-arch/shopdress/actions/workflows/cj-variants.yml) → Run workflow with **all** ticked.
- Safety stop: if CJ reports more than 40 in one run (`CJ_MAX_REMOVE`), nothing is removed and the run fails, so a CJ fault can't empty the store.
- To bring one back, restore its entry in `data/products.json` and delete its two lines in `static/_redirects`.

## US warehouse only
ShopDress sells only what CJ has in its **US warehouses**. Colors and sizes without US stock aren't shown, and a product with none is hidden: its link goes to its department page until CJ restocks it.
- Stock list: `data/us_stock.json`, refreshed every night by [`scripts/cj_us_stock.py`](scripts/cj_us_stock.py) (each product about every 2 nights). It uses the same `CJ_API_KEY` secret.
- **New products** stay hidden until their first stock check. To check now: Actions → [CJ colors and sizes](https://github.com/shaheenarifch-arch/shopdress/actions/workflows/cj-variants.yml) → Run workflow.
- Safety stop: if more than 100 products lose all US stock in one run (`CJ_MAX_HIDE`), nothing is saved and the run fails.
- To turn it off: `us_warehouse_only` → `false` in `data/config.json`.
- Help: [CJ stock API](https://developers.cjdropshipping.com/en/api/api2/api/product.html)

## US sizes
CJ suppliers list Chinese/EU sizes. The build (`us_size()` in [`scripts/build.py`](scripts/build.py)) shows US sizes only, on the product page, cart, checkout and order emails:
- **Kids:** height in cm → US (90 → 2T, 100 → 3T, 110 → 4T, 120 → 5-6, 130 → 7-8, 140 → 10 …); "6to12M" → 6-12M; EU kids' shoes → US Toddler.
- **Bras:** "36to80BC" → 36B/C; "L Size 75" → 34.
- **Shoes:** EU → US Women / US Men (picked from the product name; unisex EU 44+ uses the men's scale).
- **Letters:** cleaned up (Xl → XL, XXXXL → 4XL).

The CJ order still uses the exact CJ variant (vid), so the right item ships. Sizes the builder can't read stay as CJ wrote them. To change a conversion, edit the tables above `us_size()`. Help: [CJ size charts](https://cjdropshipping.com)

## Holiday sale (Christmas Sale)
`data/config.json` → `promo` puts hand-picked styles on sale between `starts` and `ends` (`ends` is the first day it's off):
- Sale price = (CJ cost + delivery + tax) × (1 + `markup`), with the regular price crossed out and a green **🎄 Sale** tag. Clearance picks keep their own price.
- While it runs: a red sale bar on every page, a home page row under the hero, and [/christmas-sale/](https://shopdress.us/christmas-sale/) (in the sitemap). Product pages show the sale note and `priceValidUntil` for Google.
- `ship_by`: the last order day for the best chance of delivery before Christmas (the 10-business-day estimate). The note hides itself the day after.
- Welcome codes don't apply to sale items (same as Clearance).
- **Ends on time without a rebuild:** on `ends` the sale bar and home row hide in the browser, and checkout (`lib/pricing.js`) charges regular prices. A rebuild then removes the sale from every page; set up the `CF_PAGES_DEPLOY_HOOK` secret (see Deploy) so the daily rebuild does it.
- Change picks: edit `promo.ids`. End early: move `ends` or empty `ids`.

## Footer, contact and returns
- **Footer** (`page()` in `scripts/build.py`): brand + contact + social icons, Help, Shop, Deals, Company, then ways to pay and "Powered by GetServices.ai". Settings in `data/config.json` → `site`: `phone`, `address` (hidden while empty), `social` (icons in order), `powered_by`.
- **Returns policy:** damaged, faulty or wrong items are replaced or refunded free (photo within 7 days, nothing sent back); all other sales are final, because CJ doesn't take items back. Wording lives in `HELP["returns"]` and the `RETURNS` structured data in `scripts/build.py`.
- **Home page carousels:** Trending now, Deals under $N and Clearance are swipeable rows of `HOME_CAROUSEL` (20) products with ← → arrows.

## Shop Chambelli picks (cached feed)

The Shop Chambelli picks section (home page and blog, above the footer) loads its products from a saved copy on shopdress.us, not from Chambelli on every visit. Chambelli's feed can take ~3 seconds on its first call after a quiet spell; the saved copy comes from Cloudflare's cache in a few milliseconds.

| Part | File | What it does |
|---|---|---|
| Saver | [`scripts/chambelli_snapshot.py`](scripts/chambelli_snapshot.py) | Reads `chambelli.getservices.ai/v1/carousels/shopdress/article-footer` and writes `data/chambelli/article-footer.json` (only the fields the page draws) |
| Schedule | [`.github/workflows/chambelli-snapshot.yml`](.github/workflows/chambelli-snapshot.yml) | Runs the saver every hour and commits only when the products changed, so Cloudflare Pages rebuilds only then |
| Page | `assets/app.js` (Shop Chambelli picks) | Loads `/data/chambelli/<placement>.json` first; if it's missing, calls the live Chambelli feed as before |

- **Products can be up to about an hour old.** To refresh now: Actions tab → "Chambelli picks snapshot" → Run workflow.
- **If Chambelli is down,** the last good copy stays live. Clicks and analytics still go to Chambelli as before.
- **Adding a new placement:** add its name to `PLACEMENTS` in `scripts/chambelli_snapshot.py`.

Help: [GitHub Actions: run a workflow manually](https://docs.github.com/actions/managing-workflow-runs/manually-running-a-workflow) · [Cloudflare Pages headers](https://developers.cloudflare.com/pages/configuration/headers/)

## Still to connect
- **CJ API key** (`CJ_API_KEY` repo secret): real colors, sizes and per-variant prices (see Colors and sizes). Real freight quotes and live stock are still to come; until then delivery uses the weight-class estimates.
- **PayPal** (`PAYPAL_CLIENT_ID`, `PAYPAL_SECRET`, `PAYPAL_ENV` in Cloudflare): see PayPal.

## Classic style page
[shopdress.us/classic-style/](https://shopdress.us/classic-style/) shows **Classic Dresses, Bags & Pearls**: 21 partner picks from Duffield Lane on real models (the same edit as Curated4Her and WomenStyle). The home page has one small link to it above the newsletter box.
- Edit products, copy or the "prices checked" date in [`data/duffield.json`](data/duffield.json); `scripts/build.py` → `duffield_page()` renders it.
- Links go through Rakuten (link ID `Lg3HrbhoGSk`, mid `53411`) with `u1=shopdress-duffield-N`, so ShopDress clicks show separately in reports.
- Duffield Lane moved its programme to impact.com on Dec 9, 2026. The Rakuten links redirect for now; swap them for impact links once the terms are approved.
