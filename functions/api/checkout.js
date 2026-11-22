// POST /api/checkout  ->  creates a Stripe Checkout Session and returns {url}
// Body: {items:[{id, vid, qty, size, color}], code}  (sent by assets/app.js from the cart page)
// code = optional one-use newsletter welcome code (WELCOME-XXXXXX, made by functions/api/subscribe.js).
//        It takes welcome_percent off every item except Clearance items.
// Prices are NEVER taken from the browser: lib/pricing.js looks them up in /data/prices.json
// (written by scripts/build.py). PayPal (functions/api/paypal-order.js) uses the same pricing.
// The Stripe page shows the name "ShopDress" and the ShopDress logo (branding_settings below), and card
// statements end in "SHOPDRESS", even if the Stripe account's business name is different.
// Needs the Cloudflare Pages secret STRIPE_SECRET_KEY. Setup help: README.md > "Payments (Stripe)".
// Stripe help: https://docs.stripe.com/api/checkout/sessions/create
//              https://docs.stripe.com/payments/checkout/customization/appearance

import { json, priceCart } from "../../lib/pricing.js";

const BRAND = { name: "ShopDress", button: "#e63946", statement: "SHOPDRESS" };
// branding_settings needs this Stripe API version or newer. Help: https://docs.stripe.com/upgrades
const BRANDING_API_VERSION = "2025-09-30.clover";

// Stripe's API takes form-encoded nested fields: a[b][0][c]=x
function form(obj, prefix, out) {
  out = out || new URLSearchParams();
  for (const [k, v] of Object.entries(obj)) {
    if (v === undefined || v === null) continue;
    const key = prefix ? `${prefix}[${k}]` : k;
    if (typeof v === "object") form(v, key, out);
    else out.append(key, String(v));
  }
  return out;
}

async function createSession(env, params, version) {
  const headers = {
    Authorization: `Bearer ${env.STRIPE_SECRET_KEY}`,
    "Content-Type": "application/x-www-form-urlencoded",
  };
  if (version) headers["Stripe-Version"] = version;
  const res = await fetch("https://api.stripe.com/v1/checkout/sessions", { method: "POST", headers, body: form(params) });
  return { res, data: await res.json() };
}

export async function onRequestPost({ request, env }) {
  if (!env.STRIPE_SECRET_KEY) {
    return json({ error: "Checkout is not set up yet (STRIPE_SECRET_KEY missing)." }, 503);
  }

  let body;
  try { body = await request.json(); } catch (e) { return json({ error: "Bad request" }, 400); }
  const origin = new URL(request.url).origin;
  const cart = await priceCart(env, origin, body);
  if (cart.error) return json({ error: cart.error }, cart.status);
  const { lines, shipCents, promo, co } = cart;

  const line_items = lines.map((l) => ({
    quantity: l.qty,
    price_data: {
      currency: "usd",
      unit_amount: l.cents,
      product_data: {
        name: l.name,
        description: `Size: ${l.size} · Color: ${l.color}`,
        images: l.image ? [l.image] : undefined,
        // Chambelli reads these from the webhook to place the CJ order (vid = exact CJ variant)
        metadata: { sd_id: l.id, cj_id: l.cj_id, vid: l.vid, size: l.size, color: l.color, variant_check: l.variant_check ? "yes" : "no" },
      },
    },
  }));

  const params = {
    mode: "payment",
    line_items,
    success_url: `${origin}/order/success.html?session_id={CHECKOUT_SESSION_ID}`,
    cancel_url: `${origin}/cart.html`,
    shipping_address_collection: { allowed_countries: ["US"] },
    phone_number_collection: { enabled: true },
    billing_address_collection: "auto",
    shipping_options: [{
      shipping_rate_data: {
        type: "fixed_amount",
        display_name: shipCents ? "Standard US shipping" : "Free US shipping",
        fixed_amount: { amount: shipCents, currency: "usd" },
        delivery_estimate: { minimum: { unit: "business_day", value: 5 }, maximum: { unit: "business_day", value: 10 } },
      },
    }],
    metadata: promo ? { store: "shopdress", promo_id: promo.id, promo_code: promo.code } : { store: "shopdress" },
  };
  if (co.stripe_tax) params.automatic_tax = { enabled: true };

  // ShopDress name, logo and button color on the Stripe page + "SHOPDRESS" on card statements.
  const branded = Object.assign({}, params, {
    branding_settings: {
      display_name: BRAND.name,
      button_color: BRAND.button,
      logo: { type: "url", url: `${origin}/assets/icon-512.png` },
    },
    payment_intent_data: { statement_descriptor_suffix: BRAND.statement },
  });

  let { res, data } = await createSession(env, branded, BRANDING_API_VERSION);
  if (!res.ok || !data.url) {
    // Never lose a sale over branding: if Stripe refuses the branding fields, open the plain page instead.
    console.log("Stripe branded checkout refused, retrying plain:", res.status, data && data.error && data.error.message);
    ({ res, data } = await createSession(env, params));
  }
  if (!res.ok || !data.url) {
    console.log("Stripe error", res.status, data && data.error && data.error.message);
    return json({ error: "Checkout is busy. Please try again." }, 502);
  }
  return json({ url: data.url });
}

export function onRequest() {
  return json({ error: "Use POST" }, 405);
}
