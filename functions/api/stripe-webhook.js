// POST /api/stripe-webhook  <-  Stripe calls this when a customer pays.
// Verifies Stripe's signature, then sends the paid order to Chambelli so it can
// place the CJ order (paid by hand for the first orders).
// Secrets (Cloudflare Pages > Settings > Variables and Secrets):
//   STRIPE_SECRET_KEY      - same key the checkout uses
//   STRIPE_WEBHOOK_SECRET  - "Signing secret" (whsec_...) of this endpoint in Stripe > Webhooks
//   CHAMBELLI_ORDER_URL    - optional: Chambelli endpoint that receives new orders (POST JSON)
//   CHAMBELLI_TOKEN        - optional: sent as "Authorization: Bearer <token>" to Chambelli
// Help: README.md > "Payments (Stripe)" · https://docs.stripe.com/webhooks#verify-official-libraries

const TOLERANCE_SEC = 300;

function hex(buf) {
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

function safeEqual(a, b) {
  if (a.length !== b.length) return false;
  let r = 0;
  for (let i = 0; i < a.length; i++) r |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return r === 0;
}

async function verify(payload, header, secret) {
  if (!header || !secret) return false;
  const sigs = [];
  let t = null;
  for (const kv of header.split(",")) {
    const [k, v] = kv.split("=");
    if (k === "t") t = v;
    if (k === "v1") sigs.push(v);
  }
  if (!t || !sigs.length) return false;
  if (Math.abs(Date.now() / 1000 - Number(t)) > TOLERANCE_SEC) return false;
  const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const mac = hex(await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(`${t}.${payload}`)));
  return sigs.some((s) => safeEqual(s, mac));
}

async function lineItems(sessionId, env) {
  const url = `https://api.stripe.com/v1/checkout/sessions/${sessionId}/line_items?limit=100&expand[]=data.price.product`;
  const res = await fetch(url, { headers: { Authorization: `Bearer ${env.STRIPE_SECRET_KEY}` } });
  if (!res.ok) throw new Error("line_items " + res.status);
  const d = await res.json();
  return d.data.map((li) => {
    const m = (li.price && li.price.product && li.price.product.metadata) || {};
    return {
      sd_id: m.sd_id, cj_id: m.cj_id, vid: m.vid || "", size: m.size, color: m.color,
      variant_check: m.variant_check === "yes",
      name: li.description, qty: li.quantity,
      unit_usd: li.price ? li.price.unit_amount / 100 : null,
      total_usd: li.amount_total / 100,
    };
  });
}

export async function onRequestPost({ request, env }) {
  const payload = await request.text();
  const ok = await verify(payload, request.headers.get("Stripe-Signature"), env.STRIPE_WEBHOOK_SECRET);
  if (!ok) return new Response("Bad signature", { status: 400 });

  const event = JSON.parse(payload);
  if (event.type !== "checkout.session.completed") return new Response("Ignored", { status: 200 });
  const s = event.data.object;
  if (s.payment_status !== "paid") return new Response("Not paid yet", { status: 200 });

  const ship = (s.collected_information && s.collected_information.shipping_details) || s.shipping_details || {};
  const order = {
    store: "shopdress",
    stripe_session: s.id,
    stripe_payment_intent: s.payment_intent,
    created: new Date(event.created * 1000).toISOString(),
    total_usd: s.amount_total / 100,
    shipping_usd: s.shipping_cost ? s.shipping_cost.amount_total / 100 : 0,
    tax_usd: s.total_details ? s.total_details.amount_tax / 100 : 0,
    customer: {
      name: ship.name || (s.customer_details && s.customer_details.name),
      email: s.customer_details && s.customer_details.email,
      phone: s.customer_details && s.customer_details.phone,
      address: ship.address || (s.customer_details && s.customer_details.address),
    },
    items: await lineItems(s.id, env),
    cj_payment: "manual",
  };
  order.needs_variant_check = order.items.some((i) => i.variant_check);

  // Newsletter welcome code used: switch it off so it works only once (made by functions/api/subscribe.js)
  if (s.metadata && s.metadata.promo_id) {
    order.welcome_code = s.metadata.promo_code;
    await fetch(`https://api.stripe.com/v1/promotion_codes/${encodeURIComponent(s.metadata.promo_id)}`, {
      method: "POST",
      headers: { Authorization: `Bearer ${env.STRIPE_SECRET_KEY}`, "Content-Type": "application/x-www-form-urlencoded" },
      body: "active=false",
    }).catch((e) => console.log("Could not switch off welcome code", s.metadata.promo_id, e.message));
  }

  if (!env.CHAMBELLI_ORDER_URL) {
    // Order is still safe in Stripe (Payments list). Chambelli can pull it later.
    console.log("ShopDress order (CHAMBELLI_ORDER_URL not set)", s.id);
    return new Response("OK", { status: 200 });
  }
  const res = await fetch(env.CHAMBELLI_ORDER_URL, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(env.CHAMBELLI_TOKEN ? { Authorization: `Bearer ${env.CHAMBELLI_TOKEN}` } : {}),
    },
    body: JSON.stringify(order),
  });
  // A non-2xx here makes Stripe retry the webhook later (for up to 3 days).
  if (!res.ok) return new Response("Chambelli unavailable", { status: 502 });
  return new Response("OK", { status: 200 });
}

export function onRequest() {
  return new Response("Use POST", { status: 405 });
}
