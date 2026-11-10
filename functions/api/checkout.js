// POST /api/checkout  ->  creates a Stripe Checkout Session and returns {url}
// Body: {items:[{id, qty, size, color}], code}  (sent by assets/app.js from the cart page)
// code = optional one-use newsletter welcome code (WELCOME-XXXXXX, made by functions/api/subscribe.js).
//        It takes welcome_percent off every item except Clearance items.
// Prices are NEVER taken from the browser: they are looked up in /data/prices.json,
// which scripts/build.py writes from data/products.json + data/config.json.
// Needs the Cloudflare Pages secret STRIPE_SECRET_KEY. Setup help: README.md > "Payments (Stripe)".
// Stripe help: https://docs.stripe.com/api/checkout/sessions/create

const MAX_LINES = 25;
const MAX_QTY = 10;

function json(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", "Cache-Control": "no-store" },
  });
}

function clean(s, max) {
  return String(s == null ? "" : s).replace(/[\u0000-\u001f]/g, "").trim().slice(0, max);
}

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

// Looks up a newsletter welcome code in Stripe. Returns {id, percent} or null if unknown or already used.
async function welcomeCode(env, raw) {
  const code = clean(raw, 40).toUpperCase();
  if (!/^WELCOME-[A-Z0-9]{4,12}$/.test(code)) return null;
  const res = await fetch(`https://api.stripe.com/v1/promotion_codes?code=${encodeURIComponent(code)}&active=true&limit=1`, {
    headers: { Authorization: `Bearer ${env.STRIPE_SECRET_KEY}` },
  });
  if (!res.ok) return null;
  const pc = ((await res.json()).data || [])[0];
  if (!pc || !(pc.metadata && pc.metadata.sd_welcome)) return null;
  if (pc.max_redemptions && pc.times_redeemed >= pc.max_redemptions) return null;
  return { id: pc.id, code, percent: parseFloat(pc.metadata.sd_welcome) || 0 };
}

export async function onRequestPost({ request, env }) {
  if (!env.STRIPE_SECRET_KEY) {
    return json({ error: "Checkout is not set up yet (STRIPE_SECRET_KEY missing)." }, 503);
  }

  let body;
  try { body = await request.json(); } catch (e) { return json({ error: "Bad request" }, 400); }
  const items = Array.isArray(body && body.items) ? body.items : [];
  if (!items.length || items.length > MAX_LINES) return json({ error: "Your cart is empty or too large." }, 400);

  const origin = new URL(request.url).origin;
  const catRes = await env.ASSETS.fetch(new Request(origin + "/data/prices.json"));
  if (!catRes.ok) return json({ error: "Price list unavailable" }, 500);
  const cat = await catRes.json();
  const prices = cat.items || {};
  const co = cat.checkout || {};

  let promo = null;
  if (body.code) {
    promo = await welcomeCode(env, body.code);
    if (!promo) return json({ error: "That discount code isn't valid or has already been used." }, 400);
  }

  const line_items = [];
  let discounted = 0;
  let subtotalCents = 0;
  for (const it of items) {
    const p = prices[clean(it.id, 40)];
    if (!p) return json({ error: "An item in your cart is no longer available. Please remove it and try again." }, 409);
    const qty = Math.min(MAX_QTY, Math.max(1, parseInt(it.qty, 10) || 1));
    const size = clean(it.size, 20) || "One size";
    const color = clean(it.color, 40) || "As pictured";
    let cents = Math.round(p.price * 100);
    const off = promo && !p.clearance; // Clearance items are already at cost + 20%: never discounted
    if (off) { cents = Math.round(cents * (1 - promo.percent / 100)); discounted++; }
    subtotalCents += cents * qty;
    line_items.push({
      quantity: qty,
      price_data: {
        currency: "usd",
        unit_amount: cents,
        product_data: {
          name: off ? `${p.name} (${promo.percent}% welcome discount)` : p.name,
          description: `Size: ${size} · Color: ${color}`,
          images: p.image ? [p.image] : undefined,
          // Chambelli reads these from the webhook to place the CJ order
          metadata: { sd_id: it.id, cj_id: p.cj_id || "", size, color, variant_check: p.from ? "yes" : "no" },
        },
      },
    });
  }

  if (promo && !discounted) {
    return json({ error: "Your welcome code works on regular-price items. Clearance items are already at our lowest price." }, 400);
  }

  const freeOver = Math.round((co.free_shipping_over || 0) * 100);
  const flat = Math.round((co.shipping_flat || 0) * 100);
  const shipCents = freeOver && subtotalCents >= freeOver ? 0 : flat;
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

  const res = await fetch("https://api.stripe.com/v1/checkout/sessions", {
    method: "POST",
    headers: {
      Authorization: `Bearer ${env.STRIPE_SECRET_KEY}`,
      "Content-Type": "application/x-www-form-urlencoded",
    },
    body: form(params),
  });
  const data = await res.json();
  if (!res.ok || !data.url) {
    console.log("Stripe error", res.status, data && data.error && data.error.message);
    return json({ error: "Checkout is busy. Please try again." }, 502);
  }
  return json({ url: data.url });
}

export function onRequest() {
  return json({ error: "Use POST" }, 405);
}
