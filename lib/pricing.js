// Shared cart pricing for every checkout (Stripe: functions/api/checkout.js, PayPal: functions/api/paypal-order.js).
// Prices are NEVER taken from the browser. They come from /data/prices.json, which scripts/build.py writes
// from data/products.json + data/variants.json + data/config.json, so Stripe and PayPal always charge the same.
// Help: README.md > "Payments"

const MAX_LINES = 25;
const MAX_QTY = 10;

export function json(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", "Cache-Control": "no-store" },
  });
}

export function clean(s, max) {
  return String(s == null ? "" : s).replace(/[\u0000-\u001f]/g, "").trim().slice(0, max);
}

// Looks up a newsletter welcome code (WELCOME-XXXXXX, made by functions/api/subscribe.js) in Stripe.
// Returns {id, code, percent} or null if unknown or already used.
export async function welcomeCode(env, raw) {
  const code = clean(raw, 40).toUpperCase();
  if (!/^WELCOME-[A-Z0-9]{4,12}$/.test(code) || !env.STRIPE_SECRET_KEY) return null;
  const res = await fetch(`https://api.stripe.com/v1/promotion_codes?code=${encodeURIComponent(code)}&active=true&limit=1`, {
    headers: { Authorization: `Bearer ${env.STRIPE_SECRET_KEY}` },
  });
  if (!res.ok) return null;
  const pc = ((await res.json()).data || [])[0];
  if (!pc || !(pc.metadata && pc.metadata.sd_welcome)) return null;
  if (pc.max_redemptions && pc.times_redeemed >= pc.max_redemptions) return null;
  return { id: pc.id, code, percent: parseFloat(pc.metadata.sd_welcome) || 0 };
}

// Switches a used welcome code off so it works only once.
export async function useUpWelcomeCode(env, promoId) {
  if (!promoId || !env.STRIPE_SECRET_KEY) return;
  await fetch(`https://api.stripe.com/v1/promotion_codes/${encodeURIComponent(promoId)}`, {
    method: "POST",
    headers: { Authorization: `Bearer ${env.STRIPE_SECRET_KEY}`, "Content-Type": "application/x-www-form-urlencoded" },
    body: "active=false",
  }).catch((e) => console.log("Could not switch off welcome code", promoId, e.message));
}

// The price list written by the build.
export async function priceList(env, origin) {
  const res = await env.ASSETS.fetch(new Request(origin + "/data/prices.json"));
  if (!res.ok) throw new Error("prices.json " + res.status);
  return res.json();
}

// Prices a cart. body = {items:[{id, vid, qty, size, color}], code}
// Returns {lines, subtotalCents, shipCents, promo, co, prices} or {error, status}.
// A line with a CJ variant id (vid) is charged that exact variant's price, and its size and color come from
// the variant, not from the browser. Items without variant data yet keep the old "From" price and are
// flagged variant_check so Chambelli confirms the variant before ordering from CJ.
export async function priceCart(env, origin, body) {
  const items = Array.isArray(body && body.items) ? body.items : [];
  if (!items.length || items.length > MAX_LINES) return { error: "Your cart is empty or too large.", status: 400 };

  let cat;
  try { cat = await priceList(env, origin); } catch (e) { return { error: "Price list unavailable", status: 500 }; }
  const prices = cat.items || {};
  const co = cat.checkout || {};

  let promo = null;
  if (body.code) {
    promo = await welcomeCode(env, body.code);
    if (!promo) return { error: "That discount code isn't valid or has already been used.", status: 400 };
  }

  // Holiday sale (data/config.json -> promo): sale prices stop on checkout.sale_ends (midnight US Eastern),
  // even if the site hasn't been rebuilt yet; from then on items are charged their regular price.
  const saleOn = !!co.sale_ends && Date.now() < Date.parse(co.sale_ends + "T00:00:00-05:00");

  const lines = [];
  let discounted = 0;
  let subtotalCents = 0;
  for (const it of items) {
    const id = clean(it.id, 40);
    const p = prices[id];
    if (!p) return { error: "An item in your cart is no longer available. Please remove it and try again.", status: 409 };
    const qty = Math.min(MAX_QTY, Math.max(1, parseInt(it.qty, 10) || 1));
    const sale = !!p.sale && saleOn;
    let unit = p.sale && !saleOn && p.regular ? p.regular : p.price;
    let size = clean(it.size, 20) || "One size";
    let color = clean(it.color, 40) || "As pictured";
    let vid = "";
    let image = p.image;
    let variantCheck = !!p.from;
    const vids = p.variants || null;
    if (vids && it.vid) {
      const v = vids[clean(it.vid, 80)];
      if (!v) return { error: `"${p.name}" in that color or size is no longer available. Please remove it and pick again.`, status: 409 };
      vid = clean(it.vid, 80);
      unit = p.sale && !saleOn && v.regular ? v.regular : v.price;
      if (v.size) size = v.size;
      if (v.color) color = v.color;
      if (v.image) image = v.image;
      variantCheck = false;
    }
    let cents = Math.round(unit * 100);
    const off = promo && !p.clearance && !sale; // Clearance and sale items are already at our lowest margin: never discounted
    if (off) { cents = Math.round(cents * (1 - promo.percent / 100)); discounted++; }
    subtotalCents += cents * qty;
    lines.push({
      id, vid, qty, size, color, image, cents,
      name: off ? `${p.name} (${promo.percent}% welcome discount)` : p.name,
      cj_id: p.cj_id || "", clearance: !!p.clearance, variant_check: variantCheck,
    });
  }

  if (promo && !discounted) {
    return { error: "Your welcome code works on regular-price items. Clearance and sale items are already at our lowest price.", status: 400 };
  }

  const freeOver = Math.round((co.free_shipping_over || 0) * 100);
  const flat = Math.round((co.shipping_flat || 0) * 100);
  const shipCents = freeOver && subtotalCents >= freeOver ? 0 : flat;
  return { lines, subtotalCents, shipCents, promo, co, prices };
}
