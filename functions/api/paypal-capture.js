// POST /api/paypal-capture  {orderID}  ->  takes the money for an approved PayPal order, then sends the
// paid order to Chambelli in the same shape as functions/api/stripe-webhook.js, so CJ orders work the same way.
// US addresses only: an order with a non-US PayPal address is NOT charged and the buyer is told why.
// Help: README.md > "PayPal" · https://developer.paypal.com/docs/api/orders/v2/#orders_capture
import { json, clean, priceList, useUpWelcomeCode } from "../../lib/pricing.js";
import { paypalReady, paypalToken, paypalApi } from "../../lib/paypal.js";

function parseDesc(d) {
  const m = /Size:\s*(.*?)\s*·\s*Color:\s*(.*)$/.exec(d || "");
  return m ? { size: m[1], color: m[2] } : { size: "", color: "" };
}

export async function onRequestPost({ request, env }) {
  if (!paypalReady(env)) return json({ error: "PayPal is not set up yet." }, 503);
  let body;
  try { body = await request.json(); } catch (e) { return json({ error: "Bad request" }, 400); }
  const id = clean(body && body.orderID, 40);
  if (!/^[A-Z0-9]{8,40}$/.test(id)) return json({ error: "Bad request" }, 400);

  let token;
  try { token = await paypalToken(env); } catch (e) { return json({ error: "PayPal is busy. Please try again." }, 502); }

  const got = await paypalApi(env, token, `/v2/checkout/orders/${id}`);
  if (!got.ok) return json({ error: "We couldn't find that PayPal payment. Please try again." }, 404);
  const pu0 = (got.data.purchase_units || [])[0] || {};
  if (pu0.reference_id !== "shopdress") return json({ error: "Bad request" }, 400);
  const country = pu0.shipping && pu0.shipping.address && pu0.shipping.address.country_code;
  if (country && country !== "US") {
    return json({ error: "ShopDress ships to US addresses only. Please pick a US address in PayPal. You have not been charged." }, 400);
  }

  const cap = await paypalApi(env, token, `/v2/checkout/orders/${id}/capture`, "POST", {});
  if (!cap.ok || cap.data.status !== "COMPLETED") {
    const issue = cap.data && cap.data.details && cap.data.details[0] && cap.data.details[0].issue;
    console.log("PayPal capture error", cap.status, issue);
    if (issue === "INSTRUMENT_DECLINED") return json({ error: "PayPal declined that payment method. Please try another one.", retry: true }, 422);
    return json({ error: "PayPal couldn't take the payment. You have not been charged. Please try again." }, 502);
  }

  const o = cap.data;
  const pu = (o.purchase_units || [])[0] || {};
  const capture = (pu.payments && pu.payments.captures && pu.payments.captures[0]) || {};
  const ship = pu.shipping || {};
  const a = ship.address || {};
  let prices = {};
  try { prices = (await priceList(env, new URL(request.url).origin)).items || {}; } catch (e) {}
  const items = (pu.items || pu0.items || []).map((li) => {
    const [sd_id, vid = ""] = String(li.sku || "").split("|");
    const { size, color } = parseDesc(li.description);
    const p = prices[sd_id] || {};
    const unit = parseFloat(li.unit_amount && li.unit_amount.value) || 0;
    const qty = parseInt(li.quantity, 10) || 1;
    return { sd_id, cj_id: p.cj_id || "", vid, size, color, variant_check: !vid && !!p.from,
             name: li.name, qty, unit_usd: unit, total_usd: Math.round(unit * qty * 100) / 100 };
  });
  const bd = (pu0.amount && pu0.amount.breakdown) || {};
  const order = {
    store: "shopdress",
    payment: "paypal",
    paypal_order: o.id,
    paypal_capture: capture.id,
    created: capture.create_time || new Date().toISOString(),
    total_usd: parseFloat(capture.amount && capture.amount.value) || 0,
    shipping_usd: parseFloat(bd.shipping && bd.shipping.value) || 0,
    tax_usd: 0,
    customer: {
      name: (ship.name && ship.name.full_name) || [o.payer && o.payer.name && o.payer.name.given_name, o.payer && o.payer.name && o.payer.name.surname].filter(Boolean).join(" "),
      email: o.payer && o.payer.email_address,
      phone: o.payer && o.payer.phone && o.payer.phone.phone_number && o.payer.phone.phone_number.national_number,
      address: { line1: a.address_line_1, line2: a.address_line_2, city: a.admin_area_2, state: a.admin_area_1, postal_code: a.postal_code, country: a.country_code },
    },
    items,
    cj_payment: "manual",
  };
  order.needs_variant_check = items.some((i) => i.variant_check);

  // Welcome code used: switch it off so it works only once
  const promo = String(pu0.custom_id || "");
  if (promo) {
    const [promoId, promoCode] = promo.split("|");
    order.welcome_code = promoCode;
    await useUpWelcomeCode(env, promoId);
  }

  if (env.CHAMBELLI_ORDER_URL) {
    const res = await fetch(env.CHAMBELLI_ORDER_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...(env.CHAMBELLI_TOKEN ? { Authorization: `Bearer ${env.CHAMBELLI_TOKEN}` } : {}) },
      body: JSON.stringify(order),
    }).catch((e) => ({ ok: false, status: e.message }));
    // The buyer has paid either way; the order is also listed in PayPal > Activity.
    if (!res.ok) console.log("PAYPAL ORDER NOT SENT TO CHAMBELLI - place it by hand:", o.id, res.status);
  } else {
    console.log("ShopDress PayPal order (CHAMBELLI_ORDER_URL not set)", o.id);
  }
  return json({ ok: true, url: "/order/success.html?paypal=" + encodeURIComponent(o.id) });
}

export function onRequest() {
  return json({ error: "Use POST" }, 405);
}
